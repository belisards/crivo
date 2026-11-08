import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from crivo.core import Store
from crivo.openalex import OpenAlex
from crivo.plugins import Registry


def work(n=1):
    return {
        'id': f'https://openalex.org/W{n}',
        'title': f'Study {n}',
        'publication_year': 2024,
        'doi': f'https://doi.org/10.1/{n}',
        'authorships': [{'author': {'display_name': 'A. Author'}}],
        'abstract_inverted_index': {'Evidence': [0], 'matters.': [1]},
    }


def page(records, count=None, cursor=None):
    return {'meta': {'count': len(records) if count is None else count, 'next_cursor': cursor}, 'results': records}


class OpenAlexTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'OPENALEX_API_KEY': ''})
        self.env.start()
        self.query = {'name': 'baseline', 'source': 'openalex', 'query': 'scoping review', 'parameters': {}}

    def tearDown(self):
        self.env.stop()

    def test_only_builtin_provider(self):
        self.assertEqual(list(Registry().search), ['openalex'])
        self.assertFalse(hasattr(Registry(), 'auth'))

    def test_normalization_and_raw_preservation(self):
        response = page([work()])
        result = OpenAlex(fetch=lambda *_: response)(self.query, {})
        self.assertEqual(result.records[0]['abstract'], 'Evidence matters.')
        self.assertEqual(result.records[0]['authors'], 'A. Author')
        self.assertEqual(result.raw_pages[0]['response'], response)
        self.assertTrue(result.provenance['complete'])

    def test_pagination_and_secret_exclusion(self):
        calls = []
        responses = iter([page([work(1)], 2, 'next'), page([work(2)], 2, None)])

        def fetch(url, headers):
            calls.append((url, headers))
            return next(responses)

        with patch.dict(os.environ, {'OPENALEX_API_KEY': 'private-test-value'}):
            result = OpenAlex(fetch=fetch, sleep=lambda _: None)(self.query, {})
        self.assertEqual(len(result.records), 2)
        self.assertIn('cursor=next', calls[1][0])
        self.assertEqual(calls[0][1]['Authorization'], 'Bearer private-test-value')
        self.assertNotIn('private-test-value', json.dumps(result.__dict__))

    def test_missing_key_stops_pagination(self):
        with self.assertRaisesRegex(ValueError, 'OPENALEX_API_KEY'):
            OpenAlex(fetch=lambda *_: page([work()], 2, 'next'))(self.query, {})

    def test_limits_reject_truncation(self):
        self.query['parameters'] = {'max_results': 1}
        with self.assertRaisesRegex(ValueError, 'exceeding'):
            OpenAlex(fetch=lambda *_: page([work()], 2, 'next'))(self.query, {})

    def test_rate_limit_bounded_retry_and_redacted_errors(self):
        waits = []
        calls = []

        def fetch(*args):
            calls.append(1)
            raise HTTPError('https://sensitive.test/?secret=value', 429, 'secret-value', {'Retry-After': '1'}, None)

        with self.assertRaisesRegex(ValueError, 'rate/budget') as caught:
            OpenAlex(fetch=fetch, sleep=waits.append)(self.query, {})
        self.assertEqual(len(calls), 3)
        self.assertEqual(waits, [1, 1])
        self.assertNotIn('secret', str(caught.exception))

    def test_zero_results_preserve_execution(self):
        result = OpenAlex(fetch=lambda *_: page([]))(self.query, {})
        self.assertEqual(result.records, [])
        self.assertEqual(result.provenance['pages'], 1)

    def test_invalid_options_rejected_before_network(self):
        for opts in [{'api_key': 'unsafe'}, {'endpoint': 'http://evil'}, {'per_page': 200}, {'max_pages': True}]:
            self.query['parameters'] = opts
            with self.assertRaises(ValueError):
                OpenAlex(fetch=lambda *_: self.fail('Network called'))(self.query, {})

    def test_failed_retrieval_leaves_no_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = Registry()
            registry.search['openalex'] = OpenAlex(fetch=lambda *_: page([work()], 2, None))
            store = Store(Path(tmp) / 'db.sqlite', registry)
            run = store.create_run('test', {'version': '1', 'question': 'q', 'criteria': {'evidence': 'all'}, 'queries': [self.query]})
            with self.assertRaisesRegex(ValueError, 'ended before'):
                store.search(run['id'], 'openalex', 'baseline')
            self.assertEqual(store.export(run['id'])['imports'], [])

    def test_export_includes_query_filters_and_raw_pages(self):
        self.query['parameters'] = {'filter': 'publication_year:2024'}
        with tempfile.TemporaryDirectory() as tmp:
            registry = Registry()
            registry.search['openalex'] = OpenAlex(fetch=lambda *_: page([work()]))
            store = Store(Path(tmp) / 'db.sqlite', registry)
            run = store.create_run('test', {'version': '1', 'question': 'q', 'criteria': {'evidence': 'all'}, 'queries': [self.query]})
            store.search(run['id'], 'openalex', 'baseline')
            imported = store.export(run['id'])['imports'][0]
            self.assertEqual(imported['search']['parameters']['filter'], 'publication_year:2024')
            self.assertEqual(imported['raw_pages'][0]['response']['results'][0], work())

    def test_repeated_cursor_and_malformed_payload(self):
        with patch.dict(os.environ, {'OPENALEX_API_KEY': 'fixture'}), self.assertRaisesRegex(ValueError, 'repeated a cursor'):
            OpenAlex(fetch=lambda *_: page([work()], 2, '*'), sleep=lambda _: None)(self.query, {})
        with self.assertRaisesRegex(ValueError, 'malformed'):
            OpenAlex(fetch=lambda *_: {'results': None})(self.query, {})
