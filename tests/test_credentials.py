"""Per-request search credentials: precedence, isolation from stored data and the server hook."""

import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from crivo.core import Store
from crivo.openalex import OpenAlex
from crivo.plugins import Registry
from crivo.server import handler

KEY = 'request-secret-7f3a'
ENV_KEY = 'environment-secret-91c2'
QUERY = {'name': 'oa', 'source': 'openalex', 'query': 'recommendation', 'parameters': {}}


def work(n):
    return {'id': f'https://openalex.org/W{n}', 'title': f'Study {n}', 'publication_year': 2024}


def page(records, count, cursor=None):
    return {'meta': {'count': count, 'next_cursor': cursor}, 'results': records}


class Base(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'OPENALEX_API_KEY': ''})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.headers = []
        self.responses = [page([work(1)], 2, 'next'), page([work(2)], 2)]

        def fetch(url, headers):
            self.headers.append(dict(headers))
            if not self.responses:
                raise AssertionError('unexpected request')
            return self.responses.pop(0)

        self.registry = Registry()
        self.registry.search['openalex'] = OpenAlex(fetch=fetch, sleep=lambda _: None)
        self.store = Store(Path(tmp.name) / 'db.sqlite', self.registry)
        config = {'version': '1', 'question': 'q', 'criteria': {'evidence': 'all'}, 'queries': [QUERY]}
        self.rid = self.store.create_run('creds', config)['id']

    def stored_text(self):
        with self.store.connect() as db:
            dump = '\n'.join(db.iterdump())
        return dump + json.dumps(self.store.export(self.rid)) + json.dumps(self.store.search_report(self.rid))

    def assertNoKeys(self, *texts):
        for text in texts:
            self.assertNotIn(KEY, text)
            self.assertNotIn(ENV_KEY, text)


class StoreCredentials(Base):
    def test_request_credential_is_used_and_never_stored(self):
        result = self.store.search(self.rid, 'openalex', 'oa', credentials={'openalex': f'  {KEY}\n'})
        self.assertEqual([h['Authorization'] for h in self.headers], [f'Bearer {KEY}'] * 2)
        self.assertEqual(result['search']['credential_source'], 'request')
        self.assertEqual(result['added'], 2)
        self.assertNoKeys(json.dumps(result), self.stored_text())

    def test_request_credential_takes_precedence_over_environment(self):
        with patch.dict(os.environ, {'OPENALEX_API_KEY': ENV_KEY}):
            self.store.search(self.rid, 'openalex', 'oa', credentials={'openalex': KEY})
        self.assertEqual(self.headers[0]['Authorization'], f'Bearer {KEY}')
        self.assertNoKeys(self.stored_text())

    def test_environment_fallback(self):
        with patch.dict(os.environ, {'OPENALEX_API_KEY': ENV_KEY}):
            for credentials in (None, {}, {'openalex': '   '}, {'other': KEY}):
                self.headers.clear()
                self.responses = [page([work(1)], 1)]
                result = self.store.search(self.rid, 'openalex', 'oa', credentials=credentials)
                self.assertEqual(self.headers[0]['Authorization'], f'Bearer {ENV_KEY}')
                self.assertEqual(result['search']['credential_source'], 'environment')
        self.assertNoKeys(self.stored_text())

    def test_no_key_single_page_and_pagination_error(self):
        self.responses = [page([work(1)], 1)]
        result = self.store.search(self.rid, 'openalex', 'oa')
        self.assertNotIn('Authorization', self.headers[0])
        self.assertEqual(result['search']['credential_source'], 'none')
        self.responses = [page([work(3)], 2, 'next')]
        with self.assertRaisesRegex(ValueError, 'requires an API key. Add your OpenAlex API key in your account settings'):
            self.store.search(self.rid, 'openalex', 'oa')
        self.assertEqual(len(self.store.export(self.rid)['imports']), 1)

    def test_count_preview_uses_request_credential(self):
        self.responses = [page([work(1)], 40)]
        preview = self.store.search(self.rid, 'openalex', 'oa', count_only=True, credentials={'openalex': KEY})
        self.assertEqual(self.headers[0]['Authorization'], f'Bearer {KEY}')
        self.assertEqual(preview['credential_source'], 'request')
        self.assertNoKeys(json.dumps(preview), self.stored_text())

    def test_control_characters_are_rejected_without_echo(self):
        for bad in (f'{KEY}\nX-Injected: 1', f'{KEY}\x00', f'ab\tcd{KEY}'):
            with self.assertRaises(ValueError) as exc:
                self.store.search(self.rid, 'openalex', 'oa', credentials={'openalex': bad})
            self.assertNoKeys(str(exc.exception))
        with patch.dict(os.environ, {'OPENALEX_API_KEY': f'{ENV_KEY}\rX'}), self.assertRaises(ValueError) as exc:
            self.store.search(self.rid, 'openalex', 'oa')
        self.assertNoKeys(str(exc.exception))
        self.assertEqual(self.headers, [])

    def test_authentication_failure_does_not_echo_key(self):
        def denied(url, headers):
            raise HTTPError(url, 401, 'Unauthorized', None, None)

        self.registry.search['openalex'] = OpenAlex(fetch=denied, sleep=lambda _: None)
        with self.assertRaises(ValueError) as exc:
            self.store.search(self.rid, 'openalex', 'oa', credentials={'openalex': KEY})
        self.assertIn('authentication failed', str(exc.exception))
        self.assertNoKeys(str(exc.exception), self.stored_text())

    def test_plugin_connector_without_flag_is_called_the_old_way(self):
        calls = []

        class Plain:
            def __call__(self, query, config):
                calls.append('call')
                return [{'title': 'Plugin record'}]

            def count(self, query, config):
                calls.append('count')
                return {'reported_count': 1}

        self.registry.search['plain'] = Plain()
        self.store.search(self.rid, 'plain', 'oa', credentials={'openalex': KEY})
        self.store.search(self.rid, 'plain', 'oa', count_only=True, credentials={'openalex': KEY})
        self.registry.search['fn'] = lambda query, config: [{'title': 'Function record'}]
        self.store.search(self.rid, 'fn', 'oa', credentials={'openalex': KEY})
        self.assertEqual(calls, ['call', 'count'])
        self.assertNoKeys(self.stored_text())


class ServerCredentials(Base):
    def serve(self, handler_class):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler_class)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f'http://127.0.0.1:{server.server_port}'

    def call(self, base, body):
        request = Request(
            base + f'/api/runs/{self.rid}/search', data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'}
        )
        try:
            with urlopen(request) as response:
                return response.status, response.read().decode()
        except HTTPError as exc:
            with exc:
                return exc.code, exc.read().decode()

    def hosted(self, key):
        class Hosted(handler(self.store)):
            def search_credentials(self):
                return {'openalex': key}

        return self.serve(Hosted)

    def test_core_handler_supplies_no_credentials(self):
        self.assertEqual(handler(self.store).search_credentials(None), {})
        self.responses = [page([work(1)], 1)]
        status, body = self.call(self.serve(handler(self.store)), {'provider': 'openalex', 'query_name': 'oa'})
        self.assertEqual(status, 201)
        self.assertNotIn('Authorization', self.headers[0])
        self.assertEqual(json.loads(body)['search']['credential_source'], 'none')

    def test_subclass_credentials_are_used(self):
        base = self.hosted(KEY)
        self.responses = [page([work(1)], 7)]
        status, body = self.call(base, {'provider': 'openalex', 'query_name': 'oa', 'count_only': True})
        self.assertEqual((status, json.loads(body)['credential_source']), (200, 'request'))
        self.responses = [page([work(1)], 2, 'next'), page([work(2)], 2)]
        status, body = self.call(base, {'provider': 'openalex', 'query_name': 'oa'})
        self.assertEqual(status, 201)
        self.assertEqual({h['Authorization'] for h in self.headers}, {f'Bearer {KEY}'})
        self.assertNoKeys(body, self.stored_text())

    def test_failing_request_does_not_echo_credential(self):
        status, body = self.call(self.hosted(f'{KEY}\nX'), {'provider': 'openalex', 'query_name': 'oa'})
        self.assertEqual(status, 400)
        self.assertIn('control characters', body)
        self.assertNoKeys(body)

        def denied(url, headers):
            raise HTTPError(url, 403, 'Forbidden', None, None)

        self.registry.search['openalex'] = OpenAlex(fetch=denied, sleep=lambda _: None)
        status, body = self.call(self.hosted(KEY), {'provider': 'openalex', 'query_name': 'oa'})
        self.assertEqual(status, 400)
        self.assertIn('authentication failed', body)
        self.assertNoKeys(body, self.stored_text())


if __name__ == '__main__':
    unittest.main()
