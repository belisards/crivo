"""Change suggestions: a queue of agent-proposed category replacements that only a person can apply."""

import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crivo.core import Store
from crivo.errors import Conflict, CrivoError, NotFound
from crivo.server import handler


class ChangeSuggestions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / 'review.sqlite')
        config = {'version': '1', 'question': 'Q', 'criteria': {'context': 'Real platforms'}, 'queries': [], 'active_stage': 'full_text'}
        self.run = self.store.create_run('review', config)['id']
        self.store.import_records(self.run, 'fixture', '', [{'title': 'Paper'}, {'title': 'Other'}])
        self.record, self.other = [r['id'] for r in self.store.records(self.run)]
        self.screening = self.store.annotate(
            self.run,
            self.record,
            {
                'stage': 'title_abstract',
                'decision': 'avancar',
                'reviewer': 'ana',
                'rationale': 'Fits',
                'checks': {'context': 'meets'},
                'expected_previous': None,
            },
        )
        self.change = {
            'kind': 'change',
            'target': 'annotation',
            'stage': 'title_abstract',
            'changes': {'decision': 'contexto', 'checks': {'evidence': 'fails'}},
            'reviewer': 'agent/test',
            'actor_type': 'agent',
            'rationale': 'A literature review',
            'confidence': 'high',
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_suggestion_records_current_values_and_never_changes_decisions(self):
        saved = self.store.suggest(self.run, self.record, self.change)
        self.assertEqual(saved['based_on'], self.screening['id'])
        self.assertEqual(saved['current'], {'decision': 'avancar', 'checks': {'evidence': None}})
        record = self.store.records(self.run)[0]
        self.assertEqual([a['id'] for a in record['annotations']], [self.screening['id']])
        self.assertIsNone(record['suggestions'][0]['resolution'])

    def test_invalid_suggestions_are_refused(self):
        bad = [
            {**self.change, 'actor_type': 'human'},
            {**self.change, 'target': 'coding'},
            {**self.change, 'stage': 'other'},
            {**self.change, 'changes': {}},
            {**self.change, 'changes': {'title': 'x'}},
            {**self.change, 'changes': {'decision': 'maybe'}},
            {**self.change, 'changes': {'decision': 'excluir', 'exclusion_code': 'E03'}},
            {**self.change, 'changes': {'decision': 'avancar'}},
        ]
        for item in bad:
            with self.subTest(item=item), self.assertRaises(CrivoError):
                self.store.suggest(self.run, self.record, item)
        with self.assertRaises(NotFound):
            self.store.suggest(self.run, 'missing', self.change)
        exclusion = {**self.change, 'changes': {'decision': 'excluir', 'exclusion_code': 'E03'}, 'quote': 'Survey of users'}
        self.assertEqual(self.store.suggest(self.run, self.record, exclusion)['current']['exclusion_code'], None)

    def test_accept_saves_a_human_judgment_built_on_the_latest(self):
        sid = self.store.suggest(self.run, self.record, self.change)['id']
        resolved = self.store.resolve_suggestion(self.run, sid, {'action': 'accept', 'reviewer': 'ana', 'note': 'Agreed'})
        record = self.store.records(self.run)[0]
        latest = record['annotations'][-1]
        self.assertEqual(latest['id'], resolved['judgment_id'])
        self.assertEqual(latest['data']['decision'], 'contexto')
        self.assertEqual(latest['data']['checks'], {'context': 'meets', 'evidence': 'fails'})
        self.assertEqual(latest['data']['actor_type'], 'human')
        self.assertEqual(latest['data']['reviewer'], 'ana')
        self.assertEqual(latest['data']['supersedes'], self.screening['id'])
        self.assertEqual(latest['data']['suggestion_id'], sid)
        self.assertIn('Agreed', latest['data']['rationale'])
        self.assertEqual(record['suggestions'][0]['resolution']['action'], 'accept')
        with self.assertRaises(Conflict):
            self.store.resolve_suggestion(self.run, sid, {'action': 'reject', 'reviewer': 'ana'})
        kinds = [e['kind'] for e in self.store.export(self.run)['events']]
        self.assertIn('suggestion_resolved', kinds)

    def test_reject_keeps_decisions(self):
        sid = self.store.suggest(self.run, self.record, self.change)['id']
        resolved = self.store.resolve_suggestion(self.run, sid, {'action': 'reject', 'reviewer': 'ana'})
        self.assertIsNone(resolved['judgment_id'])
        record = self.store.records(self.run)[0]
        self.assertEqual(len(record['annotations']), 1)
        self.assertEqual(record['suggestions'][0]['resolution']['action'], 'reject')

    def test_stale_suggestion_cannot_be_accepted_but_can_be_rejected(self):
        sid = self.store.suggest(self.run, self.record, self.change)['id']
        self.store.annotate(
            self.run,
            self.record,
            {
                'stage': 'title_abstract',
                'decision': 'incerto',
                'reviewer': 'bia',
                'rationale': 'Unsure',
                'expected_previous': self.screening['id'],
            },
        )
        with self.assertRaises(Conflict):
            self.store.resolve_suggestion(self.run, sid, {'action': 'accept', 'reviewer': 'ana'})
        self.assertEqual(self.store.records(self.run)[0]['annotations'][-1]['data']['decision'], 'incerto')
        self.store.resolve_suggestion(self.run, sid, {'action': 'reject', 'reviewer': 'ana'})

    def test_eligibility_change_and_run_isolation(self):
        change = {**self.change, 'target': 'eligibility', 'changes': {'decision': 'exclude', 'exclusion_code': 'E07'}}
        change.pop('stage')
        with self.assertRaises(CrivoError):
            self.store.suggest(self.run, self.other, change)
        sid = self.store.suggest(self.run, self.other, {**change, 'location': 'p. 3'})['id']
        other_run = self.store.create_run('other', {'version': '1', 'question': 'Q', 'criteria': {'a': 'b'}, 'queries': []})['id']
        with self.assertRaises(NotFound):
            self.store.resolve_suggestion(other_run, sid, {'action': 'accept', 'reviewer': 'ana'})
        with self.assertRaises(CrivoError):
            self.store.resolve_suggestion(self.run, sid, {'action': 'maybe', 'reviewer': 'ana'})
        self.store.resolve_suggestion(self.run, sid, {'action': 'accept', 'reviewer': 'ana'})
        eligibility = self.store.records(self.run)[1]['eligibility'][-1]['data']
        self.assertEqual((eligibility['decision'], eligibility['exclusion_code'], eligibility['location']), ('exclude', 'E07', 'p. 3'))

    def test_legacy_eligibility_suggestions_are_not_resolved_here(self):
        legacy = {'decision': 'retain', 'reviewer': 'agent', 'rationale': 'Fits', 'actor_type': 'agent'}
        sid = self.store.suggest(self.run, self.record, legacy)['id']
        with self.assertRaises(CrivoError):
            self.store.resolve_suggestion(self.run, sid, {'action': 'accept', 'reviewer': 'ana'})

    def test_http_resolve(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_port}'

        def post(path, body):
            request = Request(base + path, json.dumps(body).encode(), {'Content-Type': 'application/json'})
            with urlopen(request) as response:
                return json.load(response)

        sid = post(f'/api/runs/{self.run}/suggest', {'record_id': self.record, 'suggestion': self.change})['id']
        with urlopen(base + f'/runs/{self.run}/suggestions') as response:
            self.assertIn(b'suggestions.js', response.read())
        post(f'/api/runs/{self.run}/resolve', {'suggestion_id': sid, 'resolution': {'action': 'reject', 'reviewer': 'ana'}})
        with self.assertRaises(HTTPError) as caught:
            post(f'/api/runs/{self.run}/resolve', {'suggestion_id': sid, 'resolution': {'action': 'accept', 'reviewer': 'ana'}})
        self.assertEqual(caught.exception.code, 409)


if __name__ == '__main__':
    unittest.main()
