"""Local HTTP adapter. Downstream applications subclass the handler without touching the domain."""

import json
import logging
import mimetypes
import re
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__
from .errors import Conflict, NotFound
from .pdf_text import PDFText

STATIC = Path(__file__).parent / 'static'
STATIC_TYPES = {'.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml'}
MAX_JSON = 10_000_000
CSP = "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
STATIC_FILES = {
    '/': 'index.html',
    '/app': 'index.html',
    '/app/': 'index.html',
    '/app.js': 'app.js',
    '/style.css': 'style.css',
    '/protocol.js': 'protocol.js',
    '/protocol.css': 'protocol.css',
    '/search.js': 'search.js',
    '/search.css': 'search.css',
    '/import.js': 'import.js',
    '/import.css': 'import.css',
    '/explorer.js': 'explorer.js',
    '/explorer.css': 'explorer.css',
    '/results.js': 'results.js',
    '/results.css': 'results.css',
    '/suggestions.js': 'suggestions.js',
    '/suggestions.css': 'suggestions.css',
    '/i18n.js': 'i18n.js',
    '/logo.svg': 'logo.svg',
}
# Interface paths that load the single-page app, which then restores the section from the URL.
SPA_ROUTE = re.compile(
    r'/(search|runs/[0-9A-Za-z_-]+(/(screen|eligibility|coding)(/[0-9A-Za-z_-]+)?|/(overview|explorer|results|suggestions|search|protocol|duplicates|filters|import))?)/?'
)
log = logging.getLogger('crivo.server')


class HTTPError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def safe_filename(name):
    return ''.join(c if c.isalnum() or c in '._-' else '_' for c in name) or 'document'


def handler(store):
    text_reader = PDFText()

    class Handler(BaseHTTPRequestHandler):
        server_version = f'Crivo/{__version__}'
        sys_version = ''

        def log_message(self, fmt, *args):
            log.debug('%s %s', self.address_string(), fmt % args)

        def reply(self, code, data, content_type='application/json', headers=None):
            body = json.dumps(data, ensure_ascii=False).encode() if content_type == 'application/json' else data
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header(
                'Content-Security-Policy',
                CSP.replace("frame-ancestors 'none'", "frame-ancestors 'self'") if content_type == 'application/pdf' else CSP,
            )
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        # Extension hooks for downstream applications.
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

        def suggestion_data(self, data):
            return data

        def search_credentials(self):
            """Per-request search credentials, e.g. {'openalex': key}. Core stores none; hosting applications override."""
            return {}

        def static(self, filename):
            file = STATIC / filename
            content_type = STATIC_TYPES.get(file.suffix) or mimetypes.guess_type(file.name)[0]
            return self.reply(200, file.read_bytes(), content_type + '; charset=utf-8')

        def read_json(self):
            origin = self.headers.get('Origin')
            if origin and origin not in self.allowed_origins():
                raise HTTPError(403, 'Cross-origin request rejected')
            if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
                raise HTTPError(415, 'Use application/json')
            try:
                size = int(self.headers.get('Content-Length', 0))
            except ValueError:
                raise HTTPError(400, 'Invalid Content-Length') from None
            if not 0 < size <= MAX_JSON:
                raise HTTPError(413, 'JSON body required; maximum 10 MB')
            try:
                data = json.loads(self.rfile.read(size))
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise HTTPError(400, 'Body is not valid JSON') from None
            if not isinstance(data, dict):
                raise HTTPError(400, 'Body must be an object')
            return data

        def import_data(self, rid, data):
            linked = ('query_name', 'format', 'content', 'reported_count', 'executed_at', 'interface')
            if not any(key in data for key in linked):
                return store.import_records(rid, data['source'], data.get('query', ''), data['records'])
            content = data.get('content')
            if content is not None and not isinstance(content, str):
                raise HTTPError(400, 'content must be the text of the export file')
            if content is None and 'records' not in data:
                raise HTTPError(400, 'Missing field: content or records')
            return store.import_export(
                rid,
                content=None if content is None else content.encode('utf-8'),
                records=data.get('records') if content is None else None,
                filename=data.get('filename'),
                fmt=data.get('format', 'auto'),
                query_name=data.get('query_name'),
                source=data.get('source'),
                query=data.get('query'),
                reported_count=data.get('reported_count'),
                executed_at=data.get('executed_at'),
                interface=data.get('interface'),
            )

        def handle_get(self, path, parts):
            if self.get_extra(path):
                return
            if path in STATIC_FILES:
                return self.static(STATIC_FILES[path])
            if SPA_ROUTE.fullmatch(path):
                return self.static('index.html')
            if path == '/health':
                return self.reply(200, {'status': 'ok', 'version': __version__})
            if path == '/api/methods':
                return self.reply(200, list(store.registry.methods.values()))
            if path == '/api/providers':
                return self.reply(200, sorted(store.registry.search))
            if path == '/api/projects':
                return self.reply(200, store.projects())
            if len(parts) == 3 and parts[:2] == ['api', 'projects']:
                return self.reply(200, store.project(parts[2]))
            if path == '/api/runs':
                return self.reply(200, store.runs())
            if len(parts) == 6 and parts[:2] == ['api', 'runs'] and parts[3] == 'documents' and parts[5] == 'text':
                meta, content = store.document(parts[2], parts[4])
                if meta['media_type'] != 'application/pdf':
                    raise HTTPError(400, 'The text reader requires a PDF')
                return self.reply(200, text_reader.extract(content))
            if len(parts) == 5 and parts[:2] == ['api', 'runs'] and parts[3] == 'documents':
                meta, content = store.document(parts[2], parts[4])
                kind = 'application/pdf' if meta['media_type'] == 'application/pdf' else 'text/plain; charset=utf-8'
                disposition = f'inline; filename="{safe_filename(meta["filename"])}"'
                return self.reply(200, content, kind, {'Content-Disposition': disposition})
            if len(parts) == 4 and parts[:2] == ['api', 'runs']:
                rid, operation = parts[2:]
                if operation == 'compare':
                    other = parse_qs(urlparse(self.path).query).get('other', [''])[0]
                    if not other:
                        raise HTTPError(400, 'Missing query parameter: other')
                    return self.reply(200, store.compare_runs(rid, other))
                routes = {
                    'search-report': store.search_report,
                    'records': store.records,
                    'imports': store.collection_imports,
                    'export': store.export,
                    'dedupe': store.deduplicate,
                    'filters': store.filters,
                    'taxonomies': store.taxonomies,
                }
                if operation in routes:
                    return self.reply(200, routes[operation](rid))
            raise HTTPError(404, 'Not found')

        def handle_post(self, path, parts):
            data = self.read_json()
            if self.post_extra(path, data):
                return
            if len(parts) == 4 and parts[:2] == ['api', 'projects'] and parts[3] == 'rename':
                return self.reply(200, store.rename_project(parts[2], data['name'], data['expected_previous']))
            if len(parts) == 4 and parts[:2] == ['api', 'projects'] and parts[3] == 'consolidate':
                return self.reply(200, store.consolidate_projects(parts[2], data['expected_previous']))
            if path == '/api/runs':
                return self.reply(
                    201,
                    store.create_run(
                        data['name'],
                        data['config'],
                        project_id=data.get('project_id'),
                        parent_run_id=data.get('parent_run_id'),
                        expected_previous=data.get('expected_previous'),
                    ),
                )
            if len(parts) == 5 and parts[:2] == ['api', 'runs'] and parts[3] == 'filters':
                rid, action = parts[2], parts[4]
                if action == 'preview':
                    return self.reply(200, store.preview_filter(rid, data['filter']))
                if action == 'toggle':
                    return self.reply(200, store.set_filter_active(rid, data['filter_id'], data['active']))
            if len(parts) == 4 and parts[:2] == ['api', 'runs']:
                rid, operation = parts[2:]
                if operation == 'filters':
                    return self.reply(201, store.add_filter(rid, data['filter']))
                if operation == 'related-records':
                    return self.reply(200, store.related_records(rid, data['record_id'], data['other_run_id']))
                if operation == 'import':
                    return self.reply(201, self.import_data(rid, data))
                if operation == 'search-log':
                    return self.reply(
                        201,
                        store.search_log(
                            rid,
                            data['query_name'],
                            data['status'],
                            reported_count=data.get('count'),
                            executed_at=data.get('executed_at'),
                            interface=data.get('interface'),
                            reason=data.get('reason'),
                        ),
                    )
                if operation == 'dedupe':
                    return self.reply(200, store.deduplicate(rid, True))
                if operation == 'restore':
                    return self.reply(200, store.restore(rid, data['record_id']))
                if operation == 'eligibility':
                    review = self.annotation_data(data['review'])
                    return self.reply(201, store.review_eligibility(rid, data['record_id'], review))
                if operation == 'suggest':
                    return self.reply(201, store.suggest(rid, data['record_id'], self.suggestion_data(data['suggestion'])))
                if operation == 'taxonomies':
                    return self.reply(201, store.add_taxonomy(rid, data['taxonomy']))
                if operation == 'code':
                    return self.reply(201, store.code(rid, data['record_id'], self.annotation_data(data['coding'])))
                if operation == 'resolve':
                    resolution = self.annotation_data(data['resolution'])
                    return self.reply(201, store.resolve_suggestion(rid, data['suggestion_id'], resolution))
                if operation == 'annotate':
                    annotation = self.annotation_data(data['annotation'])
                    return self.reply(201, store.annotate(rid, data['record_id'], annotation))
                if operation == 'search':
                    if data.get('count_only', False) not in (True, False):
                        raise HTTPError(400, 'count_only must be true or false')
                    credentials = self.search_credentials() or None
                    if data.get('count_only'):
                        return self.reply(
                            200, store.search(rid, data['provider'], data['query_name'], count_only=True, credentials=credentials)
                        )
                    return self.reply(201, store.search(rid, data['provider'], data['query_name'], credentials=credentials))
            raise HTTPError(404, 'Not found')

        def dispatch(self):
            if self.headers.get('Host') not in self.allowed_hosts():
                return self.reply(403, {'error': 'Invalid host'})
            path = urlparse(self.path).path
            parts = path.strip('/').split('/')
            try:
                if not self.before_request(path):
                    return
                if self.command == 'GET':
                    return self.handle_get(path, parts)
                return self.handle_post(path, parts)
            except HTTPError as exc:
                return self.reply(exc.status, {'error': str(exc)})
            except NotFound as exc:
                return self.reply(404, {'error': str(exc)})
            except Conflict as exc:
                return self.reply(409, {'error': str(exc)})
            except KeyError as exc:
                return self.reply(400, {'error': f'Missing field: {exc.args[0]}'})
            except (ValueError, TypeError, sqlite3.IntegrityError) as exc:
                return self.reply(400, {'error': str(exc)})
            except Exception:
                log.exception('Unhandled error for %s %s', self.command, path)
                return self.reply(500, {'error': 'Internal error; see the server log'})

        do_GET = dispatch
        do_POST = dispatch

    return Handler


def serve(store, port=8765):
    server = ThreadingHTTPServer(('127.0.0.1', port), handler(store))
    server.daemon_threads = True
    print(f'Crivo {__version__} ready at http://127.0.0.1:{server.server_port}  (Ctrl+C to stop)', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopping Crivo.', flush=True)
    finally:
        server.server_close()
