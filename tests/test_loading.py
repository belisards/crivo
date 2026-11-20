"""Workspace transport preserves history and isolates the selected run."""

import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from crivo.core import Store
from crivo.server import handler


class Loading(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp.name) / 'review.sqlite')
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.store))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def get(self, path, headers=None):
        connection = HTTPConnection('127.0.0.1', self.server.server_port)
        connection.request('GET', path, headers=headers or {})
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return result

    def test_static_revalidation_keeps_private_data_uncached(self):
        status, headers, body = self.get('/app.js')
        self.assertEqual(status, 200)
        self.assertTrue(body)
        self.assertEqual(headers['Cache-Control'], 'private, no-cache')
        status, _, body = self.get('/app.js', {'If-None-Match': headers['ETag']})
        self.assertEqual((status, body), (304, b''))
        self.assertEqual(self.get('/app.js', {'If-None-Match': '"old-version"'})[0], 200)
        for path in ('/', '/api/workspace'):
            _, headers, _ = self.get(path)
            self.assertEqual(headers['Cache-Control'], 'no-store')
            self.assertNotIn('ETag', headers)

    def test_workspace_empty_and_selected_run(self):
        empty = json.loads(self.get('/api/workspace')[2])
        self.assertIsNone(empty['current'])
        self.assertEqual(empty['records'], [])
        config = {'version': '1', 'question': 'Q', 'criteria': {'topic': 'Loading'}, 'queries': []}
        first = self.store.create_run('First', config)['id']
        self.store.import_records(first, 'fixture', '', [{'title': 'First paper'}])
        second = self.store.create_run('Second', config)['id']
        self.store.import_records(second, 'fixture', '', [{'title': 'Second paper'}])
        before = self.store.export(first)
        payload = json.loads(self.get('/api/workspace/' + first)[2])
        self.assertEqual(payload['current']['id'], first)
        self.assertEqual(payload['records'], self.store.records(first))
        self.assertEqual(payload['imports'], self.store.collection_imports(first))
        self.assertEqual(self.store.export(first), before)
        fallback = json.loads(self.get('/api/workspace/missing')[2])
        self.assertEqual(fallback['current']['id'], self.store.runs()[0]['id'])
