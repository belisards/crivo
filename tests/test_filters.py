import contextlib
import io
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crivo.cli import main
from crivo.core import Store
from crivo.errors import NotFound
from crivo.filters import evaluate, validate
from crivo.plugins import Registry
from crivo.server import handler

ROOT = Path(__file__).resolve().parents[1]
PLATFORMS = validate({'name': 'Platforms', 'terms': ['YouTube*', 'TikTok', 'Tik Tok', 'Instagram*']})


def outcome(record, definition=PLATFORMS):
    return evaluate(definition, record)['outcome']


class Matching(unittest.TestCase):
    def test_case_accents_boundaries_wildcards_and_phrases(self):
        self.assertEqual(evaluate(PLATFORMS, {'title': 'Audit of YOUTUBE recommendations', 'abstract': 'x'})['mentions'], ['YouTube*'])
        self.assertEqual(outcome({'title': "YouTubers and TikTok's feed", 'abstract': 'x'}), 'kept')
        self.assertEqual(outcome({'title': 'Tik  Tok politics', 'abstract': 'x'}), 'kept')
        self.assertEqual(outcome({'title': 'TikToker culture', 'abstract': 'x'}), 'filtered_out')
        self.assertEqual(outcome({'title': 'Facebook news feed', 'abstract': 'Twitter timeline'}), 'filtered_out')
        accented = validate({'name': 'pt', 'terms': ['vídeo curto']})
        self.assertEqual(outcome({'title': 'Recomendação de VIDEO  CURTO', 'abstract': 'x'}, accented), 'kept')

    def test_missing_text_is_unverifiable_not_excluded(self):
        self.assertEqual(outcome({'title': 'Recommendation and polarization', 'abstract': ''}), 'unverifiable')
        self.assertEqual(outcome({'title': 'Recommendation and polarization'}), 'unverifiable')
        self.assertEqual(outcome({'title': 'YouTube audit', 'abstract': ''}), 'kept')

    def test_drop_mode(self):
        drop = validate({'name': 'No messaging', 'terms': ['WhatsApp', 'Telegram'], 'mode': 'drop'})
        self.assertEqual(outcome({'title': 'WhatsApp groups', 'abstract': ''}, drop), 'filtered_out')
        self.assertEqual(outcome({'title': 'YouTube', 'abstract': 'feeds'}, drop), 'kept')
        self.assertEqual(outcome({'title': 'Feeds', 'abstract': ''}, drop), 'unverifiable')

    def test_custom_fields_and_validation(self):
        keywords = validate({'name': 'kw', 'terms': ['tiktok'], 'fields': ['keywords']})
        self.assertEqual(outcome({'title': 'A', 'keywords': 'TikTok; politics'}, keywords), 'kept')
        for bad in [
            {},
            {'name': 'x', 'terms': []},
            {'name': 'x', 'terms': ['*']},
            {'name': 'x', 'terms': ['a'], 'mode': 'maybe'},
            {'name': 'x', 'terms': ['a'], 'fields': []},
        ]:
            with self.assertRaises(ValueError):
                validate(bad)
        self.assertEqual(validate({'name': ' x ', 'terms': ['a  b', 'a b']})['terms'], ['a b'])


class StoreFilters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / 'db.sqlite', Registry())
        self.run = self.store.create_run('pilot', json.loads((ROOT / 'examples/protocol.json').read_text()))['id']
        self.store.import_records(
            self.run,
            'fixture',
            '',
            [
                {'title': 'A YouTube audit', 'abstract': 'Sock puppets.'},
                {'title': 'Facebook feed experiment', 'abstract': 'Chronological feeds.'},
                {'title': 'Recommendation and polarization', 'abstract': ''},
            ],
        )

    def tearDown(self):
        self.tmp.cleanup()

    def outcomes(self):
        return {r['data']['title']: (r['filtered_out'], [f['outcome'] for f in r['filters']]) for r in self.store.records(self.run)}

    def test_preview_apply_toggle_and_export(self):
        preview = self.store.preview_filter(self.run, {'name': 'Platforms', 'terms': ['YouTube*', 'TikTok', 'Instagram*']})
        self.assertEqual(preview['counts'], {'kept': 1, 'filtered_out': 1, 'unverifiable': 1})
        self.assertEqual(self.store.filters(self.run), [])
        created = self.store.add_filter(self.run, preview['definition'])
        self.assertEqual(
            self.outcomes(),
            {
                'A YouTube audit': (False, ['kept']),
                'Facebook feed experiment': (True, ['filtered_out']),
                'Recommendation and polarization': (False, ['unverifiable']),
            },
        )
        self.store.set_filter_active(self.run, created['id'], False)
        self.assertFalse(any(filtered for filtered, _ in self.outcomes().values()))
        self.store.set_filter_active(self.run, created['id'], True)
        export = self.store.export(self.run)
        self.assertEqual(export['filters'][0]['definition']['name'], 'Platforms')
        kinds = [e['kind'] for e in export['events']]
        self.assertEqual([k for k in kinds if k.startswith('filter')], ['filter_added', 'filter_deactivated', 'filter_activated'])
        self.assertEqual(len(export['records']), 3)

    def test_filters_are_run_scoped(self):
        created = self.store.add_filter(self.run, {'name': 'P', 'terms': ['YouTube']})
        other = self.store.create_run('other', json.loads((ROOT / 'examples/protocol.json').read_text()))['id']
        with self.assertRaises(NotFound):
            self.store.set_filter_active(other, created['id'], False)
        with self.assertRaises(NotFound):
            self.store.preview_filter('missing', {'name': 'P', 'terms': ['YouTube']})
        self.assertEqual(self.store.filters(other), [])


class Interfaces(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'db.sqlite'
        self.store = Store(self.db, Registry())
        self.run = self.store.create_run('pilot', json.loads((ROOT / 'examples/protocol.json').read_text()))['id']
        self.store.import_records(self.run, 'fixture', '', json.loads((ROOT / 'examples/records.json').read_text()))

    def tearDown(self):
        self.tmp.cleanup()

    def test_http_routes(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}/api/runs/{self.run}/filters'

        def post(url, body):
            request = Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
            try:
                with urlopen(request) as response:
                    return response.status, json.load(response)
            except HTTPError as exc:
                with exc:
                    return exc.code, json.load(exc)

        try:
            definition = {'name': 'Video', 'terms': ['video*']}
            status, preview = post(base + '/preview', {'filter': definition})
            self.assertEqual(status, 200)
            self.assertEqual(sum(preview['counts'].values()), 6)
            status, created = post(base, {'filter': definition})
            self.assertEqual(status, 201)
            with urlopen(base) as response:
                self.assertEqual(json.load(response)[0]['id'], created['id'])
            self.assertEqual(
                post(base + '/toggle', {'filter_id': created['id'], 'active': False}), (200, {'id': created['id'], 'active': False})
            )
            self.assertEqual(post(base + '/toggle', {'filter_id': 'nope', 'active': True})[0], 404)
            self.assertEqual(post(base, {'filter': {'name': 'x', 'terms': []}})[0], 400)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_cli(self):
        def crivo(*args):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                main(['--db', str(self.db), *args])
            return json.loads(out.getvalue())

        preview = crivo('filter', self.run, '--name', 'Video', '--term', 'video*', '--term', 'TikTok')
        self.assertTrue(all(r['outcome'] != 'kept' for r in preview['records']))
        created = crivo('filter', self.run, '--name', 'Video', '--term', 'video*', '--apply')
        self.assertEqual(crivo('filters', self.run)[0]['id'], created['id'])
        self.assertEqual(crivo('filter-toggle', self.run, created['id'], 'off')['active'], False)


if __name__ == '__main__':
    unittest.main()
