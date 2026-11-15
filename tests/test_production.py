import contextlib
import io
import json
import sqlite3
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crivo import __version__
from crivo.cli import main
from crivo.core import MIGRATIONS, SCHEMA_VERSION, Store
from crivo.errors import Conflict, NotFound
from crivo.plugins import Registry
from crivo.server import handler

ROOT = Path(__file__).resolve().parents[1]


class Storage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'db.sqlite'

    def tearDown(self):
        self.tmp.cleanup()

    def test_legacy_database_is_migrated_without_rewriting_data(self):
        db = sqlite3.connect(self.path)
        db.executescript(MIGRATIONS[0])
        db.execute("INSERT INTO runs VALUES('r','legacy','2026-01-01','{}','h')")
        db.commit()
        db.close()
        store = Store(self.path, Registry())
        with store.connect() as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(db.execute('SELECT name FROM runs').fetchone()[0], 'legacy')
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn('documents', tables)
        Store(self.path, Registry())

    def test_newer_schema_is_refused(self):
        Store(self.path, Registry())
        db = sqlite3.connect(self.path)
        db.execute(f'PRAGMA user_version={SCHEMA_VERSION + 1}')
        db.close()
        with self.assertRaisesRegex(ValueError, 'newer than this Crivo'):
            Store(self.path, Registry())

    def test_prior_deduplication_is_documented_without_touching_records(self):
        store = Store(self.path, Registry())
        run = store.create_run('pilot', json.loads((ROOT / 'examples/protocol.json').read_text()))['id']
        iid = store.import_records(run, 'upstream', '', [{'title': 'A study'}, {'title': 'Another'}])['import_id']
        before = store.records(run)
        for bad in (
            {'before': 5, 'after': 6},
            {'before': '5', 'after': 2},
            {'before': True, 'after': 0},
            {'before': 5, 'after': 2, 'method': 3},
        ):
            with self.assertRaises(ValueError):
                store.record_prior_deduplication(run, iid, bad)
        with self.assertRaises(NotFound):
            store.record_prior_deduplication(run, 'missing', {'before': 5, 'after': 2})
        entry = store.record_prior_deduplication(run, iid, {'before': 672, 'after': 462, 'method': ' DOI or title + year '})
        self.assertEqual(entry['removed'], 210)
        listed = store.collection_imports(run)[0]['prior_deduplication']
        self.assertEqual(listed, {'before': 672, 'after': 462, 'removed': 210, 'method': 'DOI or title + year'})
        self.assertEqual(store.records(run), before)

    def test_backup_copies_database_and_documents(self):
        store = Store(self.path, Registry())
        run = store.create_run('pilot', json.loads((ROOT / 'examples/protocol.json').read_text()))['id']
        store.import_records(run, 'fixture', '', [{'title': 'A study'}])
        record = store.records(run)[0]['id']
        store.attach_document(run, record, 'a.pdf', b'%PDF-1.7 body', 'test')
        result = store.backup(Path(self.tmp.name) / 'backup' / 'copy.sqlite')
        self.assertEqual(result['documents'], 1)
        copy = Store(result['database'], Registry())
        self.assertEqual(copy.records(run)[0]['data']['title'], 'A study')
        self.assertEqual(copy.document(run, copy.records(run)[0]['documents'][0]['id'])[1], b'%PDF-1.7 body')
        with self.assertRaises(ValueError):
            store.backup(result['database'])

    def test_domain_errors_are_typed(self):
        store = Store(self.path, Registry())
        with self.assertRaises(NotFound):
            store.run('missing')
        run = store.create_run('pilot', json.loads((ROOT / 'examples/protocol.json').read_text()))['id']
        store.import_records(run, 'fixture', '', [{'title': 'A study'}])
        record = store.records(run)[0]['id']
        note = {'stage': 'title_abstract', 'decision': 'incerto', 'reviewer': 'A', 'rationale': 'Check', 'expected_previous': None}
        store.annotate(run, record, note)
        with self.assertRaises(Conflict):
            store.annotate(run, record, note)


class HTTPStatus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / 'db.sqlite', Registry())
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.tmp.cleanup()

    def status(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        request = Request(self.base + path, data=data, headers={'Content-Type': 'application/json'})
        try:
            with urlopen(request) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code, json.load(exc)

    def test_status_codes(self):
        self.assertEqual(self.status('/health'), (200, {'status': 'ok', 'version': __version__}))
        self.assertEqual(self.status('/api/runs/missing/records')[0], 404)
        self.assertEqual(self.status('/api/runs/missing/documents/x')[0], 404)
        self.assertEqual(self.status('/api/runs', {'name': 'x'}), (400, {'error': 'Missing field: config'}))
        config = json.loads((ROOT / 'examples/protocol.json').read_text())
        run = self.status('/api/runs', {'name': 'pilot', 'config': config})[1]['id']
        self.status(f'/api/runs/{run}/import', {'source': 's', 'records': [{'title': 'A study'}]})
        record = self.store.records(run)[0]['id']
        note = {'stage': 'title_abstract', 'decision': 'incerto', 'reviewer': 'A', 'rationale': 'Check', 'expected_previous': None}
        self.assertEqual(self.status(f'/api/runs/{run}/annotate', {'record_id': record, 'annotation': note})[0], 201)
        self.assertEqual(self.status(f'/api/runs/{run}/annotate', {'record_id': record, 'annotation': note})[0], 409)

    def raw(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        request = Request(self.base + path, data=data, headers={'Content-Type': 'application/json'})
        try:
            with urlopen(request) as response:
                return response.status, response.headers['Content-Type'], response.read()
        except HTTPError as exc:
            with exc:
                return exc.code, exc.headers['Content-Type'], exc.read()

    def test_interface_paths_serve_the_app(self):
        for path in (
            '/',
            '/app',
            '/search',
            '/runs/abc123',
            '/runs/abc123/',
            '/runs/abc123/screen',
            '/runs/abc123/screen/0f9e',
            '/runs/abc123/eligibility/0f9e',
            '/runs/abc123/coding',
            '/runs/abc123/overview',
            '/runs/abc123/explorer',
            '/runs/abc123/protocol',
            '/runs/abc123/duplicates',
            '/runs/abc123/filters',
            '/runs/abc123/import',
            '/runs/abc123/search?x=1',
        ):
            status, kind, body = self.raw(path)
            self.assertEqual((status, kind), (200, 'text/html; charset=utf-8'), path)
            self.assertIn(b'<script src="/app.js">', body)
        for path in (
            '/runs',
            '/runs/abc123/unknown',
            '/runs/abc123/protocol/extra',
            '/runs/abc123/screen/a/b',
            '/runs/../etc/screen',
            '/api/runs/abc123/screen',
            '/searches',
            '/app.jsx',
        ):
            self.assertEqual(self.raw(path)[:2], (404, 'application/json'), path)
        self.assertEqual(self.raw('/runs/abc123/screen', {})[0], 404)
        self.assertEqual(self.raw('/api/runs')[:2], (200, 'application/json'))
        self.assertEqual(self.raw('/health')[:2], (200, 'application/json'))
        self.assertTrue(self.raw('/app.js')[1].startswith('text/javascript'))
        self.assertTrue(self.raw('/explorer.js')[1].startswith('text/javascript'))
        self.assertTrue(self.raw('/explorer.css')[1].startswith('text/css'))


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / 'cli.sqlite')

    def tearDown(self):
        self.tmp.cleanup()

    def crivo(self, *args):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                main(['--db', self.db, *args])
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_end_to_end_commands(self):
        code, out, _ = self.crivo('create', 'pilot', str(ROOT / 'examples/protocol.json'))
        self.assertEqual(code, 0)
        run = json.loads(out)['id']
        self.assertEqual(json.loads(self.crivo('import', run, str(ROOT / 'examples/records.json'), '--source', 'demo')[1])['added'], 6)
        self.assertEqual(len(json.loads(self.crivo('dedupe', run)[1])['matches']), 0)
        self.assertEqual(sum(bool(r['duplicate_of']) for r in json.loads(self.crivo('records', run)[1])), 1)
        record = json.loads(self.crivo('records', run)[1])[0]['id']
        pdf = Path(self.tmp.name) / 'paper.pdf'
        pdf.write_bytes(b'%PDF-1.4 x')
        self.assertEqual(json.loads(self.crivo('attach', run, record, str(pdf), '--source', 'publisher')[1])['filename'], 'paper.pdf')
        self.assertEqual(json.loads(self.crivo('backup', str(Path(self.tmp.name) / 'b.sqlite'))[1])['documents'], 1)
        self.assertEqual(json.loads(self.crivo('export', run)[1])['run']['name'], 'pilot')

    def test_errors_are_json_with_nonzero_status(self):
        code, out, err = self.crivo('records', 'missing')
        self.assertEqual((code, out), (1, ''))
        self.assertEqual(json.loads(err), {'error': 'Run not found'})

    def test_version(self):
        code, out, _ = self.crivo('--version')
        self.assertEqual((code, out.strip()), (0, f'crivo {__version__}'))


if __name__ == '__main__':
    unittest.main()
