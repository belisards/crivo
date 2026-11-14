"""Search UI integration with fixture transport, never a live/paid API call."""

import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.openalex import OpenAlex
from crivo.plugins import Registry
from crivo.server import handler

with tempfile.TemporaryDirectory() as tmp:
    registry = Registry()
    registry.search['openalex'] = OpenAlex(
        fetch=lambda *_: {
            'meta': {'count': 1, 'next_cursor': None},
            'results': [{'id': 'https://openalex.org/W1', 'title': 'Fixture search result', 'publication_year': 2024}],
        }
    )
    store = Store(Path(tmp) / 'core.sqlite', registry)
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), headless=True, args=['--no-sandbox']
            )
            page = browser.new_page(locale='en-US', viewport={'width': 1440, 'height': 1000})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{server.server_port}/')
            page.locator('#workspaceTools summary').click()
            page.locator('#newRun').click()
            page.locator('#runForm [name=name]').fill('OpenAlex UI fixture')
            page.get_by_role('button', name='Create run', exact=True).click()
            page.get_by_role('heading', name='OpenAlex UI fixture').wait_for()
            page.locator('#workspaceTools summary').click()
            page.locator('nav [data-view=search]').click()
            page.get_by_role('button', name='Run search & import').click()
            page.locator('#searchStatus').filter(has_text='1 records retrieved').wait_for()
            exported = store.export(store.runs()[0]['id'])
            assert len(exported['records']) == 1
            assert exported['imports'][0]['search']['complete']
            assert len(exported['imports'][0]['raw_pages']) == 1
            assert page.get_by_text('People & invitations', exact=True).count() == 0
            page.get_by_role('button', name='Português', exact=True).click()
            page.get_by_role('heading', name='Buscar no OpenAlex', exact=True).wait_for()
            for width in (1440, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors, errors
            browser.close()
        with store.connect() as db:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert not tables & {'users', 'sessions', 'invites', 'attempts'}
        print('PASS: local-only UI, named OpenAlex query, complete import/provenance, bilingual search, no account tables')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
