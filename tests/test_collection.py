"""Read-only collection history retains executions independently of record deduplication."""

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from crivo.core import Store
from crivo.errors import NotFound
from crivo.search import SearchResult
from crivo.server import handler


class CollectionHistory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'db.sqlite')
        self.config = json.loads((Path(__file__).resolve().parents[1] / 'examples/protocol.json').read_text())
        self.rid = self.store.create_run('collection', self.config)['id']

    def test_repeated_records_and_dedupe_preserve_each_execution(self):
        a = {'title': 'Synthetic first study', 'doi': '10.1234/example'}
        b = {'title': 'Synthetic first study, second source', 'doi': '10.1234/example'}
        first = self.store.import_records(self.rid, 'manual', 'first', [a, a, b])
        second = self.store.import_records(self.rid, 'another source', 'repeat', [b, a])
        records = self.store.records(self.rid)
        history = self.store.collection_imports(self.rid)
        self.assertEqual([h['id'] for h in history], [first['import_id'], second['import_id']])
        self.assertEqual([(h['received'], h['added']) for h in history], [(3, 2), (2, 0)])
        self.assertEqual(history[0]['record_ids'], [r['id'] for r in records])
        self.assertEqual(history[1]['record_ids'], [r['id'] for r in reversed(records)])
        self.assertEqual([h['source'] for h in history], ['manual', 'another source'])
        self.assertNotIn('search', history[0])
        self.assertTrue(any(r['duplicate_of'] for r in records))

    def test_automatic_doi_linking_preserves_decisions_and_run_isolation(self):
        first = {'title': 'First source', 'doi': '10.1234/example'}
        second = {'title': 'Another source', 'doi': 'https://doi.org/10.1234/EXAMPLE'}
        self.store.import_records(self.rid, 'first', '', [first])
        canonical = self.store.records(self.rid)[0]['id']
        annotation = self.store.annotate(
            self.rid,
            canonical,
            {'stage': 'title_abstract', 'decision': 'incerto', 'reviewer': 'A', 'rationale': 'Review', 'expected_previous': None},
        )
        other = self.store.create_run('other', self.config)['id']
        self.store.import_records(other, 'other', '', [second])
        self.store.import_records(self.rid, 'second', '', [second])
        records = self.store.records(self.rid)
        self.assertEqual(records[1]['duplicate_of'], canonical)
        self.assertEqual(records[0]['annotations'][0]['id'], annotation['id'])
        self.assertIsNone(self.store.records(other)[0]['duplicate_of'])
        self.store.restore(self.rid, records[1]['id'])
        self.store.import_records(self.rid, 'repeat', '', [second])
        self.assertIsNone(self.store.records(self.rid)[1]['duplicate_of'])

    def test_zero_result_search_is_retained_without_transport_details(self):
        provenance = {
            'provider': 'fixture',
            'query_name': 'empty strategy',
            'reported_count': 0,
            'retrieved_count': 0,
            'complete': True,
            'pages': 1,
            'parameters': {'api_key': 'synthetic-secret'},
            'api_key': 'synthetic-secret',
            'endpoint': 'https://example.invalid/?api_key=synthetic-secret',
        }
        imported = self.store.import_records(self.rid, 'fixture', 'no results', [], SearchResult([], provenance, [{'raw': 'payload'}]))
        history = self.store.collection_imports(self.rid)
        self.assertEqual(len(history), 1)
        item = history[0]
        self.assertEqual((item['id'], item['run_id']), (imported['import_id'], self.rid))
        self.assertEqual((item['received'], item['added'], item['record_ids']), (0, 0, []))
        self.assertEqual(
            item['search'],
            {
                'provider': 'fixture',
                'query_name': 'empty strategy',
                'reported_count': 0,
                'retrieved_count': 0,
                'complete': True,
                'pages': 1,
            },
        )
        self.assertNotIn('synthetic-secret', json.dumps(history))
        self.assertFalse({'raw', 'raw_pages', 'hash'} & item.keys())

    def test_reads_do_not_change_frozen_history_and_runs_are_isolated(self):
        other = self.store.create_run('other', self.config)['id']
        self.store.import_records(self.rid, 'mine', '', [{'title': 'Identical study'}])
        self.store.import_records(other, 'theirs', '', [{'title': 'Identical study'}])
        before = {rid: self.store.export(rid) for rid in (self.rid, other)}
        with self.store.connect() as db:
            dump_before = list(db.iterdump())
        mine, theirs = self.store.collection_imports(self.rid), self.store.collection_imports(other)
        self.assertEqual([item['run_id'] for item in mine], [self.rid])
        self.assertEqual([item['source'] for item in mine], ['mine'])
        self.assertFalse(set(mine[0]['record_ids']) & set(theirs[0]['record_ids']))
        self.assertEqual(before, {rid: self.store.export(rid) for rid in (self.rid, other)})
        with self.store.connect() as db:
            self.assertEqual(dump_before, list(db.iterdump()))
        empty = self.store.create_run('empty', self.config)['id']
        self.assertEqual(self.store.collection_imports(empty), [])
        with self.assertRaises(NotFound):
            self.store.collection_imports('absent')

    def test_legacy_missing_event_does_not_invent_added_count(self):
        imported = self.store.import_records(self.rid, 'legacy', '', [{'title': 'Synthetic study'}])
        # Model an old database whose import survives but its corresponding event is absent.
        with self.store.connect() as db:
            db.execute("DELETE FROM events WHERE run_id=? AND kind='import'", (self.rid,))
        self.store.import_records(self.rid, 'newer', '', [])
        old, new = self.store.collection_imports(self.rid)
        self.assertEqual(old['id'], imported['import_id'])
        self.assertEqual(old['received'], 1)
        self.assertIsNone(old['added'])
        self.assertEqual(new['added'], 0)

    def test_http_history_and_unknown_run(self):
        self.store.import_records(self.rid, 'manual', '', [])
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f'http://127.0.0.1:{server.server_port}'
            with urlopen(base + f'/api/runs/{self.rid}/imports') as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response), self.store.collection_imports(self.rid))
            with self.assertRaises(HTTPError) as error:
                urlopen(base + '/api/runs/absent/imports')
            self.assertEqual(error.exception.code, 404)
            error.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
