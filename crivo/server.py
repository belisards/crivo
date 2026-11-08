"""Local HTTP adapter. Subclasses can extend transport without changing the domain."""
import json
import mimetypes
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

STATIC = Path(__file__).parent / 'static'

def handler(store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def reply(self, code, data, content_type='application/json', headers=None):
            body = json.dumps(data, ensure_ascii=False).encode() if content_type == 'application/json' else data
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def allowed_hosts(self):
            return {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}

        def allowed_origins(self):
            return {f'http://{host}' for host in self.allowed_hosts()}

        def before_request(self, path):
            return True

        def get_extra(self, path):
            return False

        def post_extra(self, path, data):
            return False

        def annotation_data(self, data):
            return data

        def static(self, filename):
            file = STATIC / filename
            return self.reply(200, file.read_bytes(), mimetypes.guess_type(file.name)[0] + '; charset=utf-8')

        def dispatch(self):
            if self.headers.get('Host') not in self.allowed_hosts():
                return self.reply(403, {'error': 'Invalid host'})
            path = urlparse(self.path).path
            parts = path.strip('/').split('/')
            try:
                if not self.before_request(path):
                    return
                if self.command == 'GET':
                    if self.get_extra(path):
                        return
                    files = {'/': 'index.html', '/app': 'index.html', '/app/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css', '/i18n.js': 'i18n.js', '/logo.svg': 'logo.svg'}
                    if path in files:
                        return self.static(files[path])
                    if path == '/health':
                        return self.reply(200, {'status': 'ok'})
                    if path == '/api/methods':
                        return self.reply(200, list(store.registry.methods.values()))
                    if path == '/api/providers':
                        return self.reply(200, sorted(store.registry.search))
                    if path == '/api/runs':
                        return self.reply(200, store.runs())
                    if len(parts) == 5 and parts[:2] == ['api', 'runs'] and parts[3] == 'documents':
                        meta, content = store.document(parts[2], parts[4])
                        kind = 'application/pdf' if meta['media_type'] == 'application/pdf' else 'text/plain; charset=utf-8'
                        safe_name = ''.join(c if c.isalnum() or c in '._-' else '_' for c in meta['filename'])
                        return self.reply(200, content, kind, {'Content-Disposition': f'inline; filename="{safe_name}"'})
                    if len(parts) == 4 and parts[:2] == ['api', 'runs']:
                        rid, operation = parts[2:]
                        if operation == 'records': return self.reply(200, store.records(rid))
                        if operation == 'export': return self.reply(200, store.export(rid))
                        if operation == 'dedupe': return self.reply(200, store.deduplicate(rid))
                elif self.command == 'POST':
                    origin = self.headers.get('Origin')
                    if origin and origin not in self.allowed_origins():
                        return self.reply(403, {'error': 'Cross-origin request rejected'})
                    if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                        return self.reply(415, {'error': 'Use application/json'})
                    size = int(self.headers.get('Content-Length', 0))
                    if not 0 < size <= 10_000_000:
                        return self.reply(413, {'error': 'JSON body required; maximum 10 MB'})
                    data = json.loads(self.rfile.read(size))
                    if not isinstance(data, dict):
                        raise ValueError('Body must be an object')
                    if self.post_extra(path, data):
                        return
                    if path == '/api/runs':
                        return self.reply(201, store.create_run(data['name'], data['config']))
                    if len(parts) == 4 and parts[:2] == ['api', 'runs']:
                        rid, operation = parts[2:]
                        if operation == 'import': return self.reply(201, store.import_records(rid, data['source'], data.get('query', ''), data['records']))
                        if operation == 'dedupe': return self.reply(200, store.deduplicate(rid, True))
                        if operation == 'restore': return self.reply(200, store.restore(rid, data['record_id']))
                        if operation == 'annotate': return self.reply(201, store.annotate(rid, data['record_id'], self.annotation_data(data['annotation'])))
                        if operation == 'search': return self.reply(201, store.search(rid, data['provider'], data['query_name']))
                return self.reply(404, {'error': 'Not found'})
            except (ValueError, KeyError, TypeError, sqlite3.IntegrityError) as exc:
                return self.reply(400, {'error': str(exc)})
        do_GET = dispatch
        do_POST = dispatch
    return Handler

def serve(store, port=8765):
    server = ThreadingHTTPServer(('127.0.0.1', port), handler(store))
    print(f'Crivo core ready at http://127.0.0.1:{server.server_port}', flush=True)
    server.serve_forever()
