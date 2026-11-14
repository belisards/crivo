"""Article taxonomy: versioned definitions, validated codings, append-only history and the eligibility gate."""

import json
import tempfile
import unittest
from pathlib import Path

from crivo.core import Store
from crivo.errors import Conflict, CrivoError, NotFound

ROOT = Path(__file__).resolve().parents[1]


class Taxonomy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / 'review.sqlite')
        config = {'version': '1', 'question': 'Q', 'criteria': {'context': 'Video'}, 'queries': [], 'active_stage': 'full_text'}
        self.run = self.store.create_run('review', config)['id']
        self.store.import_records(self.run, 'fixture', '', [{'title': 'Audit'}, {'title': 'Essay'}])
        self.record, self.other = [r['id'] for r in self.store.records(self.run)]
        human = {'reviewer': 'ana', 'rationale': 'Read', 'expected_previous': None}
        self.store.review_eligibility(self.run, self.record, {**human, 'decision': 'retain'})
        self.store.review_eligibility(self.run, self.other, {**human, 'decision': 'uncertain'})
        self.definition = json.loads((ROOT / 'examples/taxonomy.json').read_text())
        self.taxonomy = self.store.add_taxonomy(self.run, self.definition)
        self.coding = {
            'taxonomy_id': self.taxonomy['id'],
            'basis': 'full_text',
            'values': {
                'platforms': {'values': ['youtube'], 'quote': 'We audit YouTube', 'location': 'p. 3'},
                'personalization': {'value': 'simulated'},
                'country': {'text': 'United States'},
                'direction': {'value': 'not_reported'},
            },
            'reviewer': 'ana',
            'expected_previous': None,
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_definitions_are_validated_and_versioned(self):
        for bad in [
            {**self.definition, 'fields': []},
            {**self.definition, 'fields': [{'id': 'a', 'label': 'A', 'type': 'scale'}]},
            {**self.definition, 'fields': [{'id': 'a', 'label': 'A', 'type': 'single', 'values': []}]},
            {**self.definition, 'fields': [{'id': 'a', 'label': 'A', 'type': 'single', 'values': {'b': 'B'}}]},
            {**self.definition, 'fields': [{'id': 'a', 'label': 'A', 'type': 'single', 'values': [['unclear', 'U']]}]},
            {**self.definition, 'fields': [{'id': 'a', 'label': 'A', 'type': 'single', 'values': [['b', 'B'], ['b', 'C']]}]},
            {**self.definition, 'fields': [{'id': 'a', 'label': 'A', 'type': 'text'}, {'id': 'a', 'label': 'B', 'type': 'text'}]},
        ]:
            with self.subTest(bad=bad), self.assertRaises(CrivoError):
                self.store.add_taxonomy(self.run, {**bad, 'version': 'x'})
        with self.assertRaises(CrivoError):
            self.store.add_taxonomy(self.run, self.definition)
        self.store.add_taxonomy(self.run, {**self.definition, 'version': '0.2'})
        self.assertEqual([t['definition']['version'] for t in self.store.taxonomies(self.run)], ['0.1', '0.2'])
        self.assertEqual(len(self.store.export(self.run)['taxonomies']), 2)
        stored = self.store.taxonomies(self.run)[0]['definition']['fields'][0]['values']
        self.assertEqual([v[0] for v in stored], ['youtube', 'tiktok', 'instagram', 'other'])

    def test_coding_history_and_conflicts(self):
        first = self.store.code(self.run, self.record, self.coding)
        self.assertEqual(first['actor_type'], 'human')
        with self.assertRaises(Conflict):
            self.store.code(self.run, self.record, self.coding)
        revised = {**self.coding, 'values': {'platforms': {'values': ['youtube', 'tiktok']}}, 'expected_previous': first['id']}
        second = self.store.code(self.run, self.record, revised)
        history = self.store.records(self.run)[0]['codings']
        self.assertEqual([c['id'] for c in history], [first['id'], second['id']])
        self.assertEqual(history[-1]['data']['supersedes'], first['id'])
        self.assertEqual(history[0]['data']['values']['country'], {'text': 'United States'})

    def test_invalid_codings_are_refused(self):
        values = self.coding['values']
        for bad in [
            {**self.coding, 'basis': 'memory'},
            {**self.coding, 'values': {}},
            {**self.coding, 'values': {'unknown': {'value': 'x'}}},
            {**self.coding, 'values': {'personalization': {'value': 'robots'}}},
            {**self.coding, 'values': {'platforms': {'values': []}}},
            {**self.coding, 'values': {'platforms': {'values': ['youtube', 'youtube']}}},
            {**self.coding, 'values': {'platforms': {'values': ['youtube', 'unclear']}}},
            {**self.coding, 'values': {'country': {'text': ' '}}},
            {**self.coding, 'values': {**values, 'country': {'text': 'US', 'quote': 3}}},
            {**self.coding, 'actor_type': 'robot'},
        ]:
            with self.subTest(bad=bad), self.assertRaises(CrivoError):
                self.store.code(self.run, self.record, bad)
        with self.assertRaises(NotFound):
            self.store.code(self.run, self.record, {**self.coding, 'taxonomy_id': 'missing'})

    def test_only_retained_papers_in_the_same_run_are_coded(self):
        with self.assertRaises(CrivoError):
            self.store.code(self.run, self.other, self.coding)
        other_run = self.store.create_run('other', {'version': '1', 'question': 'Q', 'criteria': {'a': 'b'}, 'queries': []})['id']
        self.store.import_records(other_run, 'fixture', '', [{'title': 'Elsewhere'}])
        elsewhere = self.store.records(other_run)[0]['id']
        with self.assertRaises(NotFound):
            self.store.code(other_run, elsewhere, self.coding)
        with self.assertRaises(NotFound):
            self.store.code(self.run, elsewhere, self.coding)
        self.assertEqual(self.store.records(self.run)[1]['codings'], [])


if __name__ == '__main__':
    unittest.main()
