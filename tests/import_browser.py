"""Exercise the manual JSON import workflow using an isolated local store."""

import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from browser_helpers import confirm_setup, navigate
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.plugins import Registry
from crivo.server import handler

with tempfile.TemporaryDirectory() as tmp:
    store = Store(Path(tmp) / 'core.sqlite', Registry())
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), headless=True, args=['--no-sandbox']
            )
            page = browser.new_page(locale='en-US')
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{server.server_port}/')
            page.locator('#workspaceTools summary').click()
            page.locator('#newRun').click()
            page.locator('#runForm [name=name]').fill('Import fixture')
            confirm_setup(page)
            page.get_by_role('button', name='Create project', exact=True).click()
            page.get_by_role('heading', name='Import fixture').wait_for()
            navigate(page, 'import')
            upload = page.locator('#importForm [name=file]')
            upload.set_input_files({'name': 'invalid.json', 'mimeType': 'application/json', 'buffer': b'{oops'})
            page.locator('#importPreview').get_by_text('Could not read this file. Choose a valid JSON file.').wait_for()
            upload.set_input_files({'name': 'object.json', 'mimeType': 'application/json', 'buffer': b'{}'})
            page.locator('#importPreview').get_by_text('The file must contain a JSON array of records.').wait_for()
            upload.set_input_files({'name': 'missing.json', 'mimeType': 'application/json', 'buffer': b'[{"abstract":"text"}]'})
            page.locator('#importPreview').get_by_text('Record 1 needs a non-empty title.').wait_for()
            records = [
                {'title': 'Fixture title', 'authors': 'A. Author', 'year': 2024, 'doi': '10.1/test', 'extra': {'value': 2}},
                {'title': 'Another title', 'abstract': 'Text', 'year': '2023'},
            ]
            upload.set_input_files({'name': 'records.json', 'mimeType': 'application/json', 'buffer': json.dumps(records).encode()})
            page.locator('#importPreview').get_by_text('2 records ready to import').wait_for()
            assert page.locator('#importPreview').get_by_text('Fixture title').count() == 1
            page.locator('#importForm [name=source]').fill('Fixture source')
            page.locator('#importForm [name=query]').fill('exact query')
            page.locator('#importSubmit').click()
            page.locator('#importStatus').get_by_text('Imported 2 new records from 2 source records.').wait_for()
            assert page.locator('#importResults').is_visible()
            exported = store.export(store.runs()[0]['id'])
            assert exported['imports'][0]['source'] == 'Fixture source'
            assert exported['imports'][0]['query'] == 'exact query'
            assert exported['imports'][0]['raw'] == records
            assert len(exported['records']) == 2
            assert not errors, errors
            browser.close()
        print('PASS: JSON preview, validation, provenance and import')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
