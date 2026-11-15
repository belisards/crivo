import copy
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crivo.core import Store, digest
from crivo.plugins import SCOPING, Registry
from crivo.server import handler

ROOT = Path(__file__).resolve().parents[1]


class Workflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / 'db.sqlite', Registry())
        self.config = json.loads((ROOT / 'examples/protocol.json').read_text())
        self.run = self.store.create_run('pilot', self.config)['id']
        self.sample = json.loads((ROOT / 'examples/records.json').read_text())

    def tearDown(self):
        self.tmp.cleanup()

    def load(self):
        return self.store.import_records(self.run, 'fixture', 'exact query', self.sample)

    def test_snapshot_is_immutable_and_named(self):
        self.config['criteria']['period'] = 'changed'
        frozen = self.store.run(self.run)
        self.assertNotEqual(frozen['snapshot']['criteria']['period'], 'changed')
        self.assertEqual(frozen['hash'], digest(frozen['snapshot']))
        import sqlite3

        with self.assertRaises(sqlite3.IntegrityError):
            self.store.create_run('pilot', self.config)
        self.assertNotEqual(self.store.create_run('revised', self.config)['hash'], frozen['hash'])

    def test_published_method_is_structured_and_legacy_methods_cannot_start_new_runs(self):
        snapshot = self.store.run(self.run)['snapshot']
        self.assertEqual(snapshot['method'], 'jbi_scoping')
        framework = snapshot['method_snapshot']['framework']
        self.assertEqual(framework['authority'], 'JBI')
        self.assertEqual({x['name'] for x in framework['reporting_guidelines']}, {'PRISMA-ScR', 'PRISMA-S'})
        self.assertIn('selection', {x['id'] for x in framework['components']})
        for legacy in ('scoping', 'scoping_video', 'scoping_ugc'):
            with self.assertRaisesRegex(ValueError, 'supported published'):
                self.store.create_run('legacy-' + legacy, {**self.config, 'method': legacy})

    def test_ai_assistance_defaults_to_copilot_and_peer_review_is_unavailable(self):
        self.assertEqual(self.store.run(self.run)['snapshot']['ai_assistance'], 'copilot')
        with self.assertRaisesRegex(ValueError, 'peer review'):
            self.store.create_run('unsupported', {**self.config, 'ai_assistance': 'peer_review'})
        with self.assertRaises(ValueError):
            self.store.create_run('invalid', {**self.config, 'ai_assistance': 'other'})

    def test_copilot_shares_history_and_preserves_authors(self):
        self.load()
        record = self.store.records(self.run)[0]['id']
        base = {'stage': 'title_abstract', 'decision': 'incerto', 'rationale': 'Needs review'}
        agent = self.store.annotate(
            self.run, record, {**base, 'reviewer': 'agent/model-v1', 'actor_type': 'agent', 'expected_previous': None}
        )
        with self.assertRaisesRegex(ValueError, 'reload'):
            self.store.annotate(self.run, record, {**base, 'reviewer': 'Alice', 'expected_previous': None})
        self.store.annotate(self.run, record, {**base, 'reviewer': 'Alice', 'expected_previous': agent['id']})
        history = self.store.records(self.run)[0]['annotations']
        self.assertEqual(
            [(a['data']['reviewer'], a['data']['actor_type']) for a in history], [('agent/model-v1', 'agent'), ('Alice', 'human')]
        )

    def test_dedupe_preserves_raw_and_provenance(self):
        self.load()
        self.store.import_records(self.run, 'another source', 'query 2', self.sample)
        rows = self.store.records(self.run)
        self.assertEqual(len(rows), 6)
        self.assertEqual(len(rows[0]['sources']), 2)
        linked = [r for r in rows if r['duplicate_of']]
        self.assertEqual(len(linked), 1)
        self.assertEqual(linked[0]['duplicate_reason'], 'exact_doi')
        self.assertEqual(sum(bool(r['duplicate_of']) for r in self.store.records(self.run)), 1)
        export = self.store.export(self.run)
        self.assertEqual(export['imports'][0]['raw'], self.sample)
        self.assertEqual(len(export['records']), 6)
        self.store.restore(self.run, linked[0]['id'])
        self.assertFalse(any(r['duplicate_of'] for r in self.store.records(self.run)))

    def test_conflicting_dois_only_candidates(self):
        data = [
            {'title': 'An identical long research title with conflict', 'year': 2024, 'doi': '10.1/a'},
            {'title': 'An identical long research title with conflict', 'year': 2024, 'doi': '10.1/b'},
        ]
        self.store.import_records(self.run, 'fixture', '', data)
        result = self.store.deduplicate(self.run, True)
        self.assertEqual(len(result['matches']), 0)
        self.assertEqual(len(result['candidates']), 1)

    def test_related_records_keep_histories_separate(self):
        first = {'title': 'A sufficiently long title for comparison', 'year': 2024, 'doi': '10.1234/example'}
        second = {**first, 'abstract': 'Additional metadata'}
        self.store.import_records(self.run, 'first', '', [first])
        other_run = self.store.create_run('other run', self.config)['id']
        self.store.import_records(other_run, 'second', '', [second])
        source_id = self.store.records(self.run)[0]['id']
        other_id = self.store.records(other_run)[0]['id']
        self.store.annotate(
            other_run,
            other_id,
            {'stage': 'title_abstract', 'decision': 'incerto', 'reviewer': 'A', 'rationale': 'Review', 'expected_previous': None},
        )
        result = self.store.related_records(self.run, source_id, other_run)
        self.assertEqual(result['matches'][0]['reason'], 'exact_doi')
        self.assertEqual(result['matches'][0]['record']['annotations'][0]['data']['reviewer'], 'A')
        self.assertEqual(self.store.records(self.run)[0]['annotations'], [])
        self.assertEqual(len(self.store.records(other_run)[0]['annotations']), 1)
        with self.assertRaisesRegex(ValueError, 'different run'):
            self.store.related_records(self.run, source_id, self.run)

    def test_annotations_history_conflicts_and_run_isolation(self):
        self.load()
        rid = self.store.records(self.run)[0]['id']
        annotation = {'stage': 'title_abstract', 'decision': 'excluir', 'reviewer': 'A', 'rationale': 'Not eligible'}
        with self.assertRaises(ValueError):
            self.store.annotate(self.run, rid, annotation)
        annotation.update(exclusion_code='E04', quote='Evidence text', expected_previous=None)
        first = self.store.annotate(self.run, rid, annotation)
        with self.assertRaisesRegex(ValueError, 'reload'):
            self.store.annotate(self.run, rid, annotation)
        annotation.update(decision='incerto', expected_previous=first['id'], reviewer='B')
        self.store.annotate(self.run, rid, annotation)
        self.assertEqual([a['data']['decision'] for a in self.store.records(self.run)[0]['annotations']], ['excluir', 'incerto'])
        other = self.store.create_run('other', self.config)['id']
        with self.assertRaises(ValueError):
            self.store.annotate(other, rid, annotation)
        self.assertEqual(len(Store(self.store.path, Registry()).records(self.run)[0]['annotations']), 2)

    def test_invalid_import_is_atomic(self):
        with self.assertRaises(ValueError):
            self.store.import_records(self.run, 'test', '', [self.sample[0], {'abstract': 'no title'}])
        self.assertEqual(self.store.export(self.run)['imports'], [])
        self.assertEqual(self.store.records(self.run), [])

    def test_method_and_search_extensions(self):
        custom = copy.deepcopy(SCOPING)
        custom.update(id='custom', name='Custom method', decisions=['keep', 'defer'])
        self.store.registry.methods['custom'] = custom
        self.config['method'] = 'custom'
        with self.assertRaisesRegex(ValueError, 'supported published'):
            self.store.create_run('custom', self.config)
        r = self.store.run(self.run)
        self.store.registry.search['fixture'] = lambda query, config: self.sample
        self.store.search(r['id'], 'fixture', 'illustrative-en')
        record = self.store.records(r['id'])[0]
        self.store.annotate(
            r['id'],
            record['id'],
            {'decision': 'incerto', 'stage': 'title_abstract', 'reviewer': 'agent', 'actor_type': 'agent', 'rationale': 'Example'},
        )
        custom['decisions'].append('mutated')
        self.assertNotIn('mutated', self.store.run(r['id'])['snapshot']['method_snapshot']['decisions'])

    def test_http_workflow_security_and_errors(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with urlopen(base + '/') as response:
                self.assertIn(b'Crivo', response.read())
                self.assertIn("frame-ancestors 'none'", response.headers['Content-Security-Policy'])
            req = Request(
                base + f'/api/runs/{self.run}/import',
                data=json.dumps({'source': 'http', 'records': self.sample}).encode(),
                headers={'Content-Type': 'application/json'},
            )
            with urlopen(req) as response:
                self.assertEqual(json.load(response)['added'], 6)
            with urlopen(base + f'/api/runs/{self.run}/export') as response:
                self.assertEqual(len(json.load(response)['records']), 6)
            for headers, code in [
                ({'Host': 'evil.example'}, 403),
                ({'Origin': 'https://evil.example', 'Content-Type': 'application/json'}, 403),
                ({'Content-Type': 'text/plain'}, 415),
            ]:
                with self.assertRaises(HTTPError) as exc:
                    urlopen(Request(base + '/api/runs', data=b'{}', headers=headers))
                self.assertEqual(exc.exception.code, code)
                exc.exception.close()
            with self.assertRaises(HTTPError) as exc:
                urlopen(Request(base + '/api/runs', data=b'{', headers={'Content-Type': 'application/json'}))
            self.assertEqual(exc.exception.code, 400)
            exc.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_core_has_no_account_routes_or_tables(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            for path in ['/login', '/api/session', '/api/admin', '/landing.css']:
                with self.assertRaises(HTTPError) as exc:
                    urlopen(base + path)
                self.assertEqual(exc.exception.code, 404)
                exc.exception.close()
            with self.assertRaises(HTTPError) as exc:
                urlopen(Request(base + '/api/invite', data=b'{}', headers={'Content-Type': 'application/json'}))
            self.assertEqual(exc.exception.code, 404)
            exc.exception.close()
            with self.store.connect() as db:
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertFalse(tables & {'users', 'sessions', 'invites', 'attempts'})
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_empty_search_and_query_validation(self):
        result = self.store.import_records(self.run, 'empty-source', 'nothing matches', [])
        self.assertEqual(result['received'], 0)
        self.assertEqual(len(self.store.export(self.run)['imports']), 1)
        self.config['queries'] = ['invalid']
        with self.assertRaises(ValueError):
            self.store.create_run('invalid', self.config)
        self.config['queries'] = [{'name': 'same', 'source': 's', 'query': 'q'}] * 2
        with self.assertRaises(ValueError):
            self.store.create_run('duplicate-query', self.config)

    def test_full_text_documents_are_hashed_scoped_and_served(self):
        self.load()
        rid = self.store.records(self.run)[0]['id']
        pdf = b'%PDF-1.4 fixture'
        doc = self.store.attach_document(self.run, rid, '/tmp/S-001.pdf', pdf, 'manual retrieval', 'Publisher version')
        self.assertEqual(doc['filename'], 'S-001.pdf')
        self.assertTrue(self.store.attach_document(self.run, rid, 'copy.pdf', pdf, 'again')['existing'])
        for name, content in [('fake.pdf', b'<html>'), ('paper.docx', b'x'), ('empty.txt', b'')]:
            with self.assertRaises(ValueError):
                self.store.attach_document(self.run, rid, name, content, 'manual')
        other = self.store.create_run('other', self.config)['id']
        with self.assertRaises(ValueError):
            self.store.attach_document(other, rid, 'a.pdf', pdf, 'manual')
        with self.assertRaises(ValueError):
            self.store.document(other, doc['id'])
        record = next(r for r in self.store.records(self.run) if r['id'] == rid)
        self.assertEqual([d['id'] for d in record['documents']], [doc['id']])
        self.assertEqual(self.store.document(self.run, doc['id'])[1], pdf)
        self.assertIn('document_attached', [e['kind'] for e in self.store.export(self.run)['events']])
        xml = self.store.attach_document(self.run, rid, 'S-001.xml', b'<article><script>x</script></article>', 'Europe PMC')
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}/api/runs/{self.run}/documents/'
        try:
            with urlopen(base + doc['id']) as response:
                self.assertEqual(response.read(), pdf)
                self.assertEqual(response.headers['Content-Type'], 'application/pdf')
            with urlopen(base + xml['id']) as response:
                self.assertTrue(response.headers['Content-Type'].startswith('text/plain'))
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_active_stage_and_language_code(self):
        self.assertIn('E09', SCOPING['exclusion_codes'])
        self.config['active_stage'] = 'full_text'
        self.assertEqual(self.store.create_run('full text', self.config)['snapshot']['active_stage'], 'full_text')
        self.config['active_stage'] = 'extraction'
        with self.assertRaises(ValueError):
            self.store.create_run('bad stage', self.config)


if __name__ == '__main__':
    unittest.main()
