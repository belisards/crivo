"""Loopback HTTP adapter. Auth providers can guard every request."""
import json
import mimetypes
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

STATIC = Path(__file__).parent / 'static'

def handler(store, auth=None):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, code, data, content_type='application/json'):
            body = json.dumps(data, ensure_ascii=False).encode() if content_type == 'application/json' else data
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def dispatch(self):
            # Reject DNS rebinding and cross-origin mutations; no permissive CORS.
            allowed = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            if self.headers.get('Host') not in allowed:
                return self.reply(403, {'error': 'Invalid host'})
            if auth and not auth(dict(self.headers)):
                return self.reply(401, {'error': 'Authentication required'})
            path = urlparse(self.path).path
            parts = path.strip('/').split('/')
            try:
                if self.command == 'GET':
                    if path == '/api/methods':
                        return self.reply(200, list(store.registry.methods.values()))
                    if path == '/api/runs':
                        return self.reply(200, store.runs())
                    if len(parts) == 4 and parts[:2] == ['api', 'runs']:
                        rid, operation = parts[2:]
                        if operation == 'records':
                            return self.reply(200, store.records(rid))
                        if operation == 'export':
                            return self.reply(200, store.export(rid))
                        if operation == 'dedupe':
                            return self.reply(200, store.deduplicate(rid))
                    files = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css'}
                    if path in files:
                        file = STATIC / files[path]
                        return self.reply(200, file.read_bytes(), mimetypes.guess_type(file.name)[0] + '; charset=utf-8')
                elif self.command == 'POST':
                    origin = self.headers.get('Origin')
                    if origin and origin not in {f'http://{host}' for host in allowed}:
                        return self.reply(403, {'error': 'Cross-origin request rejected'})
                    if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                        return self.reply(415, {'error': 'Use application/json'})
                    size = int(self.headers.get('Content-Length', 0))
                    if not 0 < size <= 10_000_000:
                        return self.reply(413, {'error': 'JSON body required; maximum 10 MB'})
                    data = json.loads(self.rfile.read(size))
                    if not isinstance(data, dict):
                        raise ValueError('Body must be an object')
                    if path == '/api/runs':
                        return self.reply(201, store.create_run(data['name'], data['config']))
                    if len(parts) == 4 and parts[:2] == ['api', 'runs']:
                        rid, operation = parts[2:]
                        if operation == 'import':
                            return self.reply(201, store.import_records(rid, data['source'], data.get('query', ''), data['records']))
                        if operation == 'dedupe':
                            return self.reply(200, store.deduplicate(rid, apply=True))
                        if operation == 'restore':
                            return self.reply(200, store.restore(rid, data['record_id']))
                        if operation == 'annotate':
                            return self.reply(201, store.annotate(rid, data['record_id'], data['annotation']))
                        if operation == 'search':
                            return self.reply(201, store.search(rid, data['provider'], data['query_name']))
                return self.reply(404, {'error': 'Not found'})
            except (ValueError, KeyError, TypeError, sqlite3.IntegrityError) as exc:
                return self.reply(400, {'error': str(exc)})

        do_GET = dispatch
        do_POST = dispatch
    return Handler

def serve(store, port=8765, auth_provider=None):
    auth = None
    if auth_provider:
        if auth_provider not in store.registry.auth:
            raise ValueError('Unknown authentication provider')
        auth = store.registry.auth[auth_provider]
    server = ThreadingHTTPServer(('127.0.0.1', port), handler(store, auth))
    print(f'Review Loom ready at http://127.0.0.1:{server.server_port}', flush=True)
    server.serve_forever()
