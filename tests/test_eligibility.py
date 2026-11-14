"""Independent eligibility history, coding gates, migrations and run isolation."""

import json
import sqlite3
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crivo.core import MIGRATIONS, Store
from crivo.errors import Conflict, CrivoError, NotFound
from crivo.server import handler


class Eligibility(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'review.sqlite'
        self.store = Store(self.path)
        self.config = {
            'version': '1',
            'question': 'Question',
            'criteria': {'context': 'Real platforms'},
            'queries': [],
            'active_stage': 'full_text',
        }
        self.run = self.store.create_run('review', self.config)['id']
        self.store.import_records(self.run, 'fixture', '', [{'title': 'Paper'}])
        self.record = self.store.records(self.run)[0]['id']
        self.note = {'decision': 'retain', 'reviewer': 'human fixture', 'rationale': 'Read the full paper', 'expected_previous': None}
        self.coding = {
            'stage': 'full_text',
            'decision': 'avancar',
            'reviewer': 'human fixture',
            'rationale': 'Coded',
            'expected_previous': None,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_retention_gates_coding_without_inventing_assessments(self):
        before = self.store.run(self.run)
        with self.assertRaises(CrivoError):
            self.store.annotate(self.run, self.record, self.coding)
        uncertain = self.store.review_eligibility(self.run, self.record, {**self.note, 'decision': 'uncertain'})
        with self.assertRaises(CrivoError):
            self.store.annotate(self.run, self.record, self.coding)
        retained = self.store.review_eligibility(self.run, self.record, {**self.note, 'expected_previous': uncertain['id']})
        record = self.store.records(self.run)[0]
        self.assertEqual(record['annotations'], [])
        with self.assertRaises(Conflict):
            self.store.annotate(self.run, self.record, self.coding)
        coded = self.store.annotate(self.run, self.record, {**self.coding, 'expected_eligibility': retained['id']})
        self.store.review_eligibility(self.run, self.record, {**self.note, 'decision': 'uncertain', 'expected_previous': retained['id']})
        with self.assertRaises(CrivoError):
            self.store.annotate(
                self.run, self.record, {**self.coding, 'expected_previous': coded['id'], 'expected_eligibility': retained['id']}
            )
        self.assertEqual(len(self.store.records(self.run)[0]['annotations']), 1)
        self.assertEqual(self.store.run(self.run), before)
        self.assertEqual(len(self.store.export(self.run)['records'][0]['eligibility']), 3)

    def test_exclusion_requires_reason_and_evidence_reference(self):
        excluded = {**self.note, 'decision': 'exclude'}
        with self.assertRaises(CrivoError):
            self.store.review_eligibility(self.run, self.record, excluded)
        excluded['exclusion_code'] = 'E04'
        with self.assertRaises(CrivoError):
            self.store.review_eligibility(self.run, self.record, excluded)
        excluded['location'] = 'Methods, page 4'
        saved = self.store.review_eligibility(self.run, self.record, excluded)
        self.assertEqual(self.store.records(self.run)[0]['eligibility'][0]['data']['decision'], 'exclude')
        self.assertEqual(len(self.store.records(self.run)), 1)
        self.assertNotIn('quote', saved)
        with self.assertRaises(CrivoError):
            self.store.annotate(self.run, self.record, {**self.coding, 'expected_eligibility': saved['id']})

    def test_history_conflicts_isolation_and_no_title_abstract_promotion(self):
        ta = self.store.annotate(self.run, self.record, {**self.coding, 'stage': 'title_abstract'})
        self.assertEqual(self.store.records(self.run)[0]['eligibility'], [])
        first = self.store.review_eligibility(self.run, self.record, self.note)
        with self.assertRaises(Conflict):
            self.store.review_eligibility(self.run, self.record, self.note)
        other = self.store.create_run('other', self.config)['id']
        with self.assertRaises(NotFound):
            self.store.review_eligibility(other, self.record, self.note)
        second = self.store.review_eligibility(self.run, self.record, {**self.note, 'expected_previous': first['id']})
        with self.assertRaises(Conflict):
            self.store.annotate(self.run, self.record, {**self.coding, 'expected_previous': ta['id'], 'expected_eligibility': first['id']})
        self.assertEqual(second['supersedes'], first['id'])
        self.assertEqual(self.store.records(self.run)[0]['annotations'][0]['id'], ta['id'])
        self.assertEqual(len(Store(self.path).records(self.run)[0]['eligibility']), 2)

    def test_http_eligibility_conflict_and_export(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}/api/runs/{self.run}'
        try:
            payload = json.dumps({'record_id': self.record, 'review': self.note}).encode()
            request = Request(base + '/eligibility', data=payload, headers={'Content-Type': 'application/json'})
            with urlopen(request) as response:
                self.assertEqual(response.status, 201)
                saved = json.load(response)
            with self.assertRaises(HTTPError) as error:
                urlopen(request)
            self.assertEqual(error.exception.code, 409)
            with urlopen(base + '/export') as response:
                history = json.load(response)['records'][0]['eligibility']
                self.assertEqual([entry['id'] for entry in history], [saved['id']])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_agent_suggestions_never_change_decisions(self):
        human = self.store.review_eligibility(self.run, self.record, self.note)
        agent = {
            'decision': 'exclude',
            'exclusion_code': 'E07',
            'reviewer': 'agent-ft',
            'rationale': 'Essay',
            'quote': 'An essay',
            'page': 3,
        }
        with self.assertRaises(CrivoError):
            self.store.suggest(self.run, self.record, agent)
        with self.assertRaises(CrivoError):
            self.store.suggest(self.run, self.record, {**agent, 'actor_type': 'agent', 'exclusion_code': 'E99'})
        with self.assertRaises(NotFound):
            self.store.suggest(self.run, 'missing', {**agent, 'actor_type': 'agent'})
        saved = self.store.suggest(self.run, self.record, {**agent, 'actor_type': 'agent'})
        record = self.store.records(self.run)[0]
        self.assertEqual([e['id'] for e in record['eligibility']], [human['id']])
        self.assertEqual(record['eligibility'][-1]['data']['decision'], 'retain')
        self.assertEqual(record['suggestions'][-1]['id'], saved['id'])
        self.assertEqual(record['suggestions'][-1]['data']['kind'], 'eligibility')
        self.assertGreater(record['suggestions'][-1]['created'], record['eligibility'][-1]['created'])
        self.assertIn('suggestion', [e['kind'] for e in self.store.export(self.run)['events']])
        other = self.store.create_run('other', self.config)['id']
        with self.assertRaises(NotFound):
            self.store.suggest(other, self.record, {**agent, 'actor_type': 'agent'})

    def test_migration_preserves_existing_coding_and_frozen_runs(self):
        old_path = Path(self.tmp.name) / 'old.sqlite'
        with sqlite3.connect(old_path) as db:
            for script in MIGRATIONS[:-1]:
                db.executescript(script)
            db.execute(f'PRAGMA user_version={len(MIGRATIONS) - 1}')
            run = self.store.run(self.run)
            db.execute(
                'INSERT INTO runs VALUES(?,?,?,?,?)', (run['id'], run['name'], run['created'], json.dumps(run['snapshot']), run['hash'])
            )
            db.execute('INSERT INTO records VALUES(?,?,?,?,NULL,NULL)', (self.record, self.run, '{"title":"Paper"}', 'f'))
            db.execute('INSERT INTO annotations VALUES(?,?,?,?)', ('old-coding', self.record, '2026-01-01', json.dumps(self.coding)))
        upgraded = Store(old_path)
        self.assertEqual(upgraded.run(self.run)['hash'], run['hash'])
        self.assertEqual(upgraded.records(self.run)[0]['annotations'][0]['data'], self.coding)
        self.assertEqual(upgraded.records(self.run)[0]['eligibility'], [])
        self.assertEqual(upgraded.records(self.run)[0]['suggestions'], [])


if __name__ == '__main__':
    unittest.main()
