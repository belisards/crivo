"""Search reproduction: structured queries, OpenAlex fidelity, linked export imports, logs, reports and run comparison."""

import base64
import hashlib
import io
import json
import os
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

from crivo import formats
from crivo.cli import main
from crivo.core import Store
from crivo.errors import CrivoError, NotFound
from crivo.openalex import OpenAlex
from crivo.plugins import Registry
from crivo.reproduction import KNOWN_SOURCES
from crivo.server import handler

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'formats'
QUERIES = [
    {
        'name': 'oa-en',
        'source': 'openalex',
        'language': 'en',
        'query': 'recommendation AND political',
        'parameters': {'search_field': 'title_and_abstract', 'filter': 'from_publication_date:2020-01-01'},
    },
    {'name': 'scopus-en', 'source': 'scopus', 'language': 'en', 'query': 'TITLE-ABS-KEY(recommendation)', 'interface': 'Advanced'},
    {'name': 'wos-pt', 'source': 'wos', 'language': 'pt', 'query': 'TS=(recomendação)'},
    {'name': 'scielo-es', 'source': 'scielo_ci', 'language': 'es', 'query': 'TS=(recomendación)'},
]


def config(queries=None):
    return {'version': '1', 'question': 'q', 'criteria': {'evidence': 'all'}, 'queries': QUERIES if queries is None else queries}


def work(n, doi=None):
    return {
        'id': f'https://openalex.org/W{n}',
        'title': f'OpenAlex study number {n} about recommendation',
        'publication_year': 2024,
        'doi': doi or f'https://doi.org/10.1/{n}',
    }


def page(records, count=None):
    return {'meta': {'count': len(records) if count is None else count, 'next_cursor': None}, 'results': records}


class Base(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {'OPENALEX_API_KEY': ''})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls = []
        self.responses = [page([work(1), work(2)])]

        def fetch(url, headers):
            self.calls.append(url)
            return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]

        self.registry = Registry()
        self.registry.search['openalex'] = OpenAlex(fetch=fetch, sleep=lambda _: None)
        self.db = Path(self.tmp.name) / 'db.sqlite'
        self.store = Store(self.db, self.registry)
        self.rid = self.store.create_run('repro', config())['id']

    def dump(self):
        with self.store.connect() as db:
            return list(db.iterdump())

    def json_file(self, records, name='export.json'):
        path = Path(self.tmp.name) / name
        path.write_text(json.dumps(records), encoding='utf-8')
        return path


class StructuredQueries(Base):
    def test_known_sources_and_optional_fields(self):
        self.assertEqual(KNOWN_SOURCES, ('openalex', 'scopus', 'wos', 'scielo_ci', 'manual'))
        for bad in ({'language': ['en']}, {'parameters': 'x'}, {'interface': 3}):
            with self.assertRaises(CrivoError):
                self.store.create_run('bad', config([{'name': 'a', 'source': 'scopus', 'query': 'x', **bad}]))

    def test_old_free_text_sources_still_load_and_validate(self):
        legacy = {
            'name': 'legacy',
            'source': 'openalex (busca executada, importada)',
            'query': 'search.title_and_abstract: (a OR b)\nfilter: from_publication_date:2020-01-01\nurl_bytes: 2760',
        }
        run = self.store.create_run('legacy', config([legacy]))
        self.assertEqual(self.store.run(run['id'])['snapshot']['queries'][0]['source'], legacy['source'])
        with self.assertRaisesRegex(CrivoError, 'not a known source id'):
            self.store.search(run['id'], 'openalex', 'legacy')
        with self.assertRaisesRegex(CrivoError, 'not a known source id'):
            self.store.import_export(run['id'], records=[{'title': 'A study'}], query_name='legacy')
        with self.assertRaisesRegex(CrivoError, 'not a known source id'):
            self.store.search_log(run['id'], 'legacy', 'executed', reported_count=1)
        self.assertEqual(self.store.export(run['id'])['imports'], [])
        self.assertEqual(self.store.search_report(run['id'])['queries'][0]['status'], 'not_recorded')

    def test_openalex_rejects_other_known_sources(self):
        with self.assertRaisesRegex(CrivoError, 'only openalex queries'):
            self.store.search(self.rid, 'openalex', 'scopus-en')
        self.assertEqual(self.calls, [])


class OpenAlexFidelity(Base):
    def prepare(self, **parameters):
        query = {'name': 'q', 'source': 'openalex', 'query': 'a AND b', 'parameters': parameters}
        return OpenAlex(fetch=lambda *_: self.fail('network')).prepare(query)[0]

    def test_search_field_builds_filters(self):
        self.assertEqual(self.prepare(), {'per_page': 100, 'search': 'a AND b'})
        self.assertEqual(
            self.prepare(search_field='title_and_abstract', filter='type:article', sort='cited_by_count:desc'),
            {'per_page': 100, 'filter': 'type:article,title_and_abstract.search:a AND b', 'sort': 'cited_by_count:desc'},
        )
        self.assertEqual(self.prepare(search_field='title'), {'per_page': 100, 'filter': 'title.search:a AND b'})
        self.assertEqual(self.prepare(search_field='abstract')['filter'], 'abstract.search:a AND b')
        with self.assertRaisesRegex(ValueError, 'search_field'):
            self.prepare(search_field='fulltext')

    def test_comma_rejected_only_for_filter_modes(self):
        connector = OpenAlex(fetch=lambda *_: self.fail('network'))
        query = {'name': 'q', 'source': 'openalex', 'query': 'a, b', 'parameters': {'search_field': 'title_and_abstract'}}
        with self.assertRaisesRegex(ValueError, 'comma'):
            connector.prepare(query)
        query['parameters'] = {}
        self.assertEqual(connector.prepare(query)[0]['search'], 'a, b')

    def test_search_records_effective_filter_without_key(self):
        with patch.dict(os.environ, {'OPENALEX_API_KEY': 'private-test-value'}):
            result = self.store.search(self.rid, 'openalex', 'oa-en')
        query = parse_qs(urlparse(self.calls[0]).query)
        self.assertNotIn('search', query)
        self.assertEqual(query['filter'], ['from_publication_date:2020-01-01,title_and_abstract.search:recommendation AND political'])
        self.assertEqual(result['search']['search_field'], 'title_and_abstract')
        self.assertEqual(result['search']['parameters']['filter'], query['filter'][0])
        self.assertNotIn('private-test-value', json.dumps(self.store.export(self.rid)))

    def test_count_only_creates_no_import_or_event(self):
        self.responses = [page([work(1)], count=4321)]
        before = self.dump()
        preview = self.store.search(self.rid, 'openalex', 'oa-en', count_only=True)
        self.assertEqual(preview['reported_count'], 4321)
        self.assertTrue(preview['count_only'])
        self.assertEqual(preview['parameters']['per_page'], 1)
        self.assertEqual(parse_qs(urlparse(self.calls[0]).query)['per_page'], ['1'])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(before, self.dump())

    def test_count_only_cli(self):
        self.responses = [page([], count=7)]
        out = io.StringIO()
        with patch('crivo.cli.Store', lambda path: Store(path, self.registry)), redirect_stdout(out):
            main(['--db', str(self.db), 'search', self.rid, 'openalex', 'oa-en', '--count-only'])
        self.assertEqual(json.loads(out.getvalue())['reported_count'], 7)
        self.assertEqual(self.store.export(self.rid)['imports'], [])

    def test_count_only_retries_rate_limits(self):
        waits, calls = [], []

        def fetch(*_):
            calls.append(1)
            if len(calls) == 1:
                raise HTTPError('https://api.openalex.org', 429, 'limit', {'Retry-After': '1'}, None)
            return page([], count=3)

        connector = OpenAlex(fetch=fetch, sleep=waits.append)
        self.assertEqual(connector.count(QUERIES[0], {})['reported_count'], 3)
        self.assertEqual(waits, [1])


class LinkedImports(Base):
    def test_crivo_json_linked_to_query_stores_provenance_and_warns(self):
        records = [{'title': 'Scopus study one', 'doi': '10.9/1'}, {'title': 'Scopus study two'}]
        path = self.json_file(records, 'scopus export.json')
        content = path.read_bytes()
        result = self.store.import_export(
            self.rid,
            content=content,
            filename=str(path),
            query_name='scopus-en',
            reported_count=3,
            executed_at='2026-11-10T14:00:00+00:00',
            interface='Scopus advanced search',
        )
        self.assertEqual((result['source'], result['added'], result['query_name']), ('scopus', 2, 'scopus-en'))
        self.assertEqual(len(result['warnings']), 1)
        self.assertIn('reported 3', result['warnings'][0])
        imported = self.store.export(self.rid)['imports'][0]
        self.assertEqual(imported['query'], 'TITLE-ABS-KEY(recommendation)')
        search = imported['search']
        self.assertEqual(search['file_sha256'], hashlib.sha256(content).hexdigest())
        self.assertEqual((search['filename'], search['file_bytes'], search['format']), ('scopus export.json', len(content), 'crivo-json'))
        self.assertEqual((search['reported_count'], search['retrieved_count'], search['complete']), (3, 2, False))
        self.assertEqual(search['provider'], 'file')
        self.assertEqual(imported['raw_pages'], [{'file': content.decode(), 'encoding': 'utf-8'}])
        history = self.store.collection_imports(self.rid)[0]['search']
        self.assertEqual(history['file_sha256'], search['file_sha256'])

    def test_complete_import_has_no_warning_and_undecodable_raw_is_base64(self):
        content = json.dumps([{'title': 'Única'}], ensure_ascii=False).encode('utf-16')
        result = self.store.import_export(self.rid, content=content, filename='x.json', query_name='wos-pt', reported_count=1)
        self.assertEqual(result['warnings'], [])
        self.assertTrue(result['search']['complete'])
        raw = self.store.export(self.rid)['imports'][0]['raw_pages'][0]
        self.assertEqual((raw['encoding'], base64.b64decode(raw['file'])), ('base64', content))

    def test_validation(self):
        with self.assertRaises(NotFound):
            self.store.import_export(self.rid, records=[], query_name='absent')
        with self.assertRaisesRegex(CrivoError, 'conflicts'):
            self.store.import_export(self.rid, records=[], query_name='scopus-en', source='wos')
        for bad in ({'reported_count': -1}, {'reported_count': True}, {'executed_at': 'yesterday'}, {'interface': 3}):
            with self.assertRaises(CrivoError):
                self.store.import_export(self.rid, records=[], query_name='scopus-en', **bad)
        with self.assertRaisesRegex(CrivoError, 'detect'):
            self.store.import_export(self.rid, content=b'not an export', query_name='scopus-en')
        self.assertEqual(self.store.export(self.rid)['imports'], [])

    def test_ris_fixture_linked_import(self):
        content = (FIXTURES / 'sample.ris').read_bytes()
        expected = len(formats.parse('ris', content))
        result = self.store.import_export(self.rid, content=content, filename='sample.ris', query_name='scopus-en', reported_count=expected)
        self.assertEqual((result['search']['format'], result['received'], result['warnings']), ('ris', expected, []))

    def test_cli_import_legacy_and_linked(self):
        out = io.StringIO()
        legacy = self.json_file([{'title': 'Legacy study'}], 'legacy.json')
        with redirect_stdout(out):
            main(['--db', str(self.db), 'import', self.rid, str(legacy), '--source', 'demo'])
        self.assertEqual(json.loads(out.getvalue())['added'], 1)
        out = io.StringIO()
        with redirect_stdout(out):
            main(['--db', str(self.db), 'import', self.rid, str(legacy), '--source', 'demo', '--query', 'free text label'])
        self.assertIn('free text', json.loads(out.getvalue())['warnings'][0])
        out = io.StringIO()
        with redirect_stdout(out):
            main(
                ['--db', str(self.db), 'import', self.rid, str(FIXTURES / 'scopus.csv'), '--query', 'scopus-en']
                + ['--reported-count', '999', '--executed-at', '2026-11-10', '--interface', 'web']
            )
        result = json.loads(out.getvalue())
        self.assertEqual((result['source'], result['search']['format']), ('scopus', 'scopus-csv'))
        self.assertTrue(result['warnings'])
        err = io.StringIO()
        with patch('sys.stderr', err), self.assertRaises(SystemExit):
            main(['--db', str(self.db), 'import', self.rid, str(legacy), '--query', 'absent', '--reported-count', '1'])
        self.assertIn('Named query not found', err.getvalue())


class SearchLog(Base):
    def test_statuses_and_validation(self):
        before = self.dump()
        with self.assertRaisesRegex(CrivoError, 'count'):
            self.store.search_log(self.rid, 'wos-pt', 'executed')
        with self.assertRaisesRegex(CrivoError, 'reason'):
            self.store.search_log(self.rid, 'wos-pt', 'not_executed')
        with self.assertRaisesRegex(CrivoError, 'no result count'):
            self.store.search_log(self.rid, 'wos-pt', 'not_executed', reason='No access', reported_count=1)
        with self.assertRaisesRegex(CrivoError, 'status'):
            self.store.search_log(self.rid, 'wos-pt', 'skipped', reason='x')
        with self.assertRaises(NotFound):
            self.store.search_log(self.rid, 'absent', 'executed', reported_count=1)
        self.assertEqual(before, self.dump())
        done = self.store.search_log(self.rid, 'wos-pt', 'executed', reported_count=0, executed_at='2026-11-01', interface='WoS')
        skipped = self.store.search_log(self.rid, 'scielo-es', 'not_executed', reason='No institutional access')
        self.assertEqual((done['received'], done['search']['status']), (0, 'executed'))
        history = self.store.collection_imports(self.rid)
        self.assertEqual([h['source'] for h in history], ['wos', 'scielo_ci'])
        self.assertEqual(history[1]['search']['reason'], 'No institutional access')
        report = {q['name']: q for q in self.store.search_report(self.rid)['queries']}
        self.assertEqual(report['wos-pt']['status'], 'executed')
        self.assertEqual(report['wos-pt']['executions'][0]['reported_count'], 0)
        self.assertEqual(report['scielo-es']['status'], 'not_executed')
        self.assertEqual(report['scielo-es']['executions'][0]['import_id'], skipped['import_id'])
        self.assertEqual(report['oa-en']['status'], 'not_recorded')


class ReportAndCompare(Base):
    def populate(self, rid):
        self.store.search(rid, 'openalex', 'oa-en')
        shared = {'title': 'A Scopus copy with another title', 'doi': 'https://doi.org/10.1/1', 'year': '2024'}
        self.store.import_export(rid, records=[shared, {'title': 'Only in Scopus, a long title'}], query_name='scopus-en', reported_count=2)

    def test_report_overlap_after_dedupe_and_run_isolation(self):
        self.populate(self.rid)
        other = self.store.create_run('other', config())['id']
        self.store.import_export(other, records=[{'title': 'Unrelated'}], query_name='wos-pt')
        before = self.store.search_report(self.rid)
        self.assertEqual(before['totals']['unique_records'], 3)  # Exact DOI links are automatic on import.
        self.assertEqual(before['totals']['duplicates_linked'], 1)
        self.store.deduplicate(self.rid, True)
        report = self.store.search_report(self.rid)
        self.assertEqual(
            report['sources'], {'openalex': {'retrieved': 2, 'unique_records': 2}, 'scopus': {'retrieved': 2, 'unique_records': 2}}
        )
        self.assertIn({'sources': ['openalex', 'scopus'], 'records': 1}, report['overlap'])
        self.assertEqual(report['pairwise_overlap'], [{'sources': ['openalex', 'scopus'], 'records': 1}])
        totals = report['totals']
        self.assertEqual((totals['retrieved'], totals['unique_records'], totals['duplicates_linked']), (4, 3, 1))
        self.assertEqual((totals['executed'], totals['not_recorded']), (2, 2))
        scopus = next(q for q in report['queries'] if q['name'] == 'scopus-en')
        self.assertEqual((scopus['language'], scopus['interface'], scopus['executions'][0]['complete']), ('en', 'Advanced', True))
        self.assertEqual(report, self.store.export(self.rid)['search_report'])
        isolated = self.store.search_report(other)
        self.assertEqual(isolated['sources'], {'wos': {'retrieved': 1, 'unique_records': 1}})
        self.assertEqual(isolated['totals']['retrieved'], 1)

    def test_unlinked_and_legacy_text_matched_imports(self):
        self.store.import_records(self.rid, 'scopus', 'TITLE-ABS-KEY(recommendation)', [{'title': 'Manual import'}])
        self.store.import_records(self.rid, 'elsewhere', 'other', [{'title': 'Loose import'}])
        report = self.store.search_report(self.rid)
        scopus = next(q for q in report['queries'] if q['name'] == 'scopus-en')
        self.assertEqual((scopus['status'], scopus['executions'][0]['provider']), ('executed', 'manual'))
        self.assertEqual([u['source'] for u in report['unlinked_imports']], ['elsewhere'])

    def test_compare_runs_read_only(self):
        self.populate(self.rid)
        other = self.store.create_run('reference', config())['id']
        self.store.import_export(
            other,
            records=[
                {'title': 'Different title, same DOI', 'doi': '10.1/2'},
                {'title': 'Only in Scopus, a long title.'},
                {'title': 'Only in the reference run, nowhere else'},
                {'title': 'OpenAlex study number 1 about recommendation', 'year': 2024, 'doi': '10.1/1'},
            ],
            query_name='wos-pt',
        )
        record = self.store.records(other)[0]['id']
        note = {'stage': 'title_abstract', 'decision': 'incerto', 'reviewer': 'A', 'rationale': 'Check', 'expected_previous': None}
        self.store.annotate(other, record, note)
        self.store.deduplicate(self.rid, True)
        before = self.dump()
        result = self.store.compare_runs(self.rid, other)
        self.assertEqual(before, self.dump())
        self.assertEqual(self.store.records(self.rid)[0]['annotations'], [])
        counts = result['counts']
        self.assertEqual((counts['records'], counts['other_records']), (3, 4))
        self.assertEqual((counts['found_again'], counts['new'], counts['missing'], counts['possible']), (2, 1, 2, 1))
        found = {item['match']['reason'] for item in result['found_again']}
        self.assertEqual(found, {'exact_doi'})
        merged = next(i for i in result['found_again'] if i['doi'].endswith('10.1/1'))
        self.assertEqual(merged['sources'], ['openalex', 'scopus'])
        self.assertEqual(result['possible'][0]['record']['title'], 'Only in Scopus, a long title')
        self.assertEqual(result['possible'][0]['reason'], 'candidate')
        self.assertIn('Only in Scopus, a long title', [r['title'] for r in result['new']])
        self.assertEqual(result['by_source']['wos']['missing'], 2)
        self.assertEqual(result['by_source']['scopus'], {'found_again': 1, 'new': 1, 'missing': 0})
        with self.assertRaises(CrivoError):
            self.store.compare_runs(self.rid, self.rid)
        with self.assertRaises(NotFound):
            self.store.compare_runs(self.rid, 'absent')


class HTTPRoutes(Base):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        request = Request(self.base + path, data=data, headers={'Content-Type': 'application/json'})
        try:
            with urlopen(request) as response:
                return response.status, json.load(response)
        except HTTPError as exc:
            with exc:
                return exc.code, json.load(exc)

    def test_new_routes(self):
        run = f'/api/runs/{self.rid}'
        status, preview = self.call(run + '/search', {'provider': 'openalex', 'query_name': 'oa-en', 'count_only': True})
        self.assertEqual((status, preview['reported_count']), (200, 2))
        self.assertEqual(self.call(run + '/search', {'provider': 'openalex', 'query_name': 'oa-en', 'count_only': 'yes'})[0], 400)
        self.assertEqual(self.store.collection_imports(self.rid), [])
        self.assertEqual(self.call(run + '/import', {'source': 's', 'records': [{'title': 'Legacy'}]})[0], 201)
        content = (FIXTURES / 'sample.ris').read_text(encoding='utf-8')
        status, body = self.call(
            run + '/import', {'query_name': 'scopus-en', 'content': content, 'filename': '../secret/dir/sample.ris', 'reported_count': 999}
        )
        self.assertEqual((status, body['search']['format'], body['search']['filename']), (201, 'ris', 'sample.ris'))
        self.assertTrue(body['warnings'])
        self.assertEqual(self.call(run + '/import', {'query_name': 'absent', 'records': []})[0], 404)
        self.assertEqual(self.call(run + '/import', {'query_name': 'scopus-en'})[0], 400)
        self.assertEqual(self.call(run + '/import', {'query_name': 'scopus-en', 'content': 5})[0], 400)
        self.assertEqual(self.call(run + '/search-log', {'query_name': 'wos-pt', 'status': 'executed', 'count': 3})[0], 201)
        self.assertEqual(self.call(run + '/search-log', {'query_name': 'wos-pt', 'status': 'not_executed'})[0], 400)
        self.assertEqual(self.call(run + '/search-log', {'status': 'executed'}), (400, {'error': 'Missing field: query_name'}))
        status, report = self.call(run + '/search-report')
        self.assertEqual((status, report['totals']['executed']), (200, 2))
        self.assertEqual(self.call('/api/runs/absent/search-report')[0], 404)
        other = self.store.create_run('other', config())['id']
        status, compared = self.call(run + f'/compare?other={other}')
        self.assertEqual((status, compared['counts']['missing']), (200, 0))
        self.assertEqual(self.call(run + '/compare')[0], 400)
        self.assertEqual(self.call(run + '/compare?other=absent')[0], 404)


if __name__ == '__main__':
    unittest.main()
