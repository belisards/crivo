"""Verified PDF text extraction, page references, safe fallback and run isolation."""

import hashlib
import json
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from pdf_fixture import make_pdf

from crivo.core import Store
from crivo.errors import CrivoError
from crivo.pdf_text import PDFText
from crivo.server import handler


class TextReader(unittest.TestCase):
    def test_unavailable_tool_is_explicit(self):
        with patch('crivo.pdf_text.shutil.which', return_value=None), self.assertRaisesRegex(CrivoError, 'unavailable'):
            PDFText().extract(make_pdf(['Paper']))

    @unittest.skipUnless(shutil.which('pdftotext'), 'Optional Poppler is not installed')
    def test_pages_cache_and_scanned_pdf_fallback(self):
        reader = PDFText()
        pdf = make_pdf(['First page\nPolitical recommendations', 'Second page\n<script>alert(1)</script>'])
        result = reader.extract(pdf)
        self.assertEqual(result['source_sha256'], hashlib.sha256(pdf).hexdigest())
        self.assertEqual([p['number'] for p in result['pages']], [1, 2])
        self.assertIn('Political recommendations', result['pages'][0]['text'])
        self.assertIs(reader.extract(pdf), result)
        self.assertEqual(reader.extract(make_pdf(['']))['status'], 'no_text')
        with self.assertRaises(CrivoError):
            reader.extract(b'%PDF-1.4 invalid')

    @unittest.skipUnless(shutil.which('pdftotext'), 'Optional Poppler is not installed')
    def test_http_checks_run_and_content_hash_before_extracting(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'review.sqlite')
            config = {'version': '1', 'question': 'Question', 'criteria': {'topic': 'Test'}, 'queries': []}
            run = store.create_run('run', config)['id']
            other = store.create_run('other', config)['id']
            store.import_records(run, 'fixture', '', [{'title': 'Paper'}])
            record = store.records(run)[0]['id']
            doc = store.attach_document(run, record, 'paper.pdf', make_pdf(['A full paper']), 'fixture')
            server = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f'http://127.0.0.1:{server.server_port}/api/runs/'
            try:
                path = f'/documents/{doc["id"]}/text'
                with urlopen(base + run + path) as response:
                    self.assertIn('A full paper', json.load(response)['pages'][0]['text'])
                with self.assertRaises(HTTPError) as error:
                    urlopen(base + other + path)
                self.assertEqual(error.exception.code, 404)
                (store.files / doc['sha256']).write_bytes(b'altered')
                with self.assertRaises(HTTPError) as error:
                    urlopen(base + run + path)
                self.assertEqual(error.exception.code, 400)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()


if __name__ == '__main__':
    unittest.main()
