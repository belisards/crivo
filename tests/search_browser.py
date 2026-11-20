"""Search UI integration with fixture transport, never a live/paid API call."""

import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from browser_helpers import confirm_setup, navigate
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.openalex import OpenAlex
from crivo.plugins import Registry
from crivo.server import handler

with tempfile.TemporaryDirectory() as tmp:
    registry = Registry()
    calls = []

    def fetch(url, *_):
        calls.append(url)
        empty = 'zero-results' in url
        return {
            'meta': {'count': 0 if empty else 1, 'next_cursor': None},
            'results': [] if empty else [{'id': 'https://openalex.org/W1', 'title': 'Fixture search result', 'publication_year': 2024}],
        }

    registry.search['openalex'] = OpenAlex(fetch=fetch)
    plugin_calls = []

    def search_only(query, config):
        plugin_calls.append(query['name'])
        return [{'title': 'Search-only connector result'}]

    registry.search['search-only'] = search_only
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
            answers, dialogs = [False], []

            def answer(dialog):
                dialogs.append(dialog.message)
                dialog.accept() if (answers.pop(0) if answers else True) else dialog.dismiss()

            page.on('dialog', answer)
            page.goto(f'http://127.0.0.1:{server.server_port}/')
            page.locator('#workspaceTools summary').click()
            page.locator('#newRun').click()
            page.locator('#runForm [name=name]').fill('OpenAlex UI fixture')
            config = json.loads(page.locator('#config').input_value())
            config['question'] = 'Exact research question stays unchanged'
            config['queries'] = [
                {'name': 'main', 'source': 'openalex', 'language': 'en', 'query': 'political exposure'},
                {'name': 'empty', 'source': 'openalex', 'language': 'pt', 'query': 'zero-results'},
                {'name': 'plugin', 'source': 'search-only', 'query': 'fixture'},
                {'name': 'manual', 'source': 'external-source', 'language': 'en', 'query': 'offline strategy'},
            ]
            confirm_setup(page)
            page.locator('#advancedConfig summary').click()
            page.locator('#config').fill(json.dumps(config))
            confirm_setup(page)
            page.get_by_role('button', name='Create project', exact=True).click()
            page.get_by_role('heading', name='OpenAlex UI fixture').wait_for()
            navigate(page, 'search')
            assert page.locator('#searchContext').inner_text().find(config['question']) >= 0
            assert page.locator('#searchQuery option').count() == 4
            assert not calls
            page.select_option('#searchQuery', 'manual')
            assert not page.locator('#executeSearch').is_visible()
            assert page.get_by_role('button', name='Import results', exact=True).is_visible()
            assert not calls
            page.select_option('#searchQuery', 'main')
            page.get_by_role('button', name='Run search & import').click()
            page.locator('#searchStatus').filter(has_text='1 results reported. Nothing was imported.').wait_for()
            assert dialogs == ['1 results reported. Retrieve and import all of them?'] and len(calls) == 1
            assert 'per_page=1' in calls[0] and not store.export(store.runs()[0]['id'])['records']
            calls.clear()
            page.get_by_role('button', name='Run search & import').click()
            page.locator('#searchStatus').filter(has_text='1 records retrieved').wait_for()
            exported = store.export(store.runs()[0]['id'])
            assert len(exported['records']) == 1
            assert exported['imports'][0]['search']['complete']
            assert len(exported['imports'][0]['raw_pages']) == 1
            page.locator('#searchResults').get_by_text('Fixture search result', exact=True).wait_for()
            assert len(calls) == 2
            page.select_option('#searchQuery', 'empty')
            assert 'No executions for this strategy yet.' in page.locator('#searchHistory').inner_text()
            assert len(calls) == 2
            page.get_by_role('button', name='Run search & import').click()
            page.locator('#searchStatus').filter(has_text='0 records retrieved').wait_for()
            assert page.locator('#searchQuery').input_value() == 'empty'
            assert 'No records were returned by this execution.' in page.locator('#searchResults').inner_text()
            assert page.locator('#searchHistory [data-import-id]').count() == 1
            assert len(calls) == 4
            rid = store.runs()[0]['id']
            store.import_records(rid, 'openalex', 'political exposure', [{'title': 'Unlinked manual fixture'}])
            page.reload()
            page.locator('#searchHistory').get_by_text('Other imports', exact=True).wait_for()
            assert page.locator('#searchHistory > [data-import-id]').count() == 1
            page.locator('#searchHistory summary').click()
            page.locator('#searchHistory details [data-import-id]').click()
            page.locator('#searchResults').get_by_text('Unlinked manual fixture', exact=True).wait_for()
            store.import_records(rid, 'fixture', 'pagination', [{'title': f'Page fixture {i:02}'} for i in range(30)])
            page.reload()
            page.locator('#searchHistory summary').click()
            page.locator('#searchHistory details [data-import-id]').last.click()
            assert page.locator('#searchResults [data-collected-record]').count() == 25
            page.get_by_role('button', name='Next page', exact=True).click()
            assert page.locator('#searchResults [data-collected-record]').count() == 5
            page.get_by_role('button', name='Previous page', exact=True).click()
            assert page.locator('#searchResults [data-collected-record]').count() == 25
            page.locator('#searchHistory details [data-import-id]').first.click()
            page.get_by_role('button', name='Review paper', exact=True).click()
            page.locator('#paper').get_by_text('Unlinked manual fixture', exact=True).first.wait_for()
            navigate(page, 'search')
            page.select_option('#searchQuery', 'plugin')
            answers.append(False)
            page.get_by_role('button', name='Run search & import').click()
            page.locator('#searchStatus').get_by_text('Nothing was imported.', exact=True).wait_for()
            assert not plugin_calls
            page.get_by_role('button', name='Run search & import').click()
            page.locator('#searchStatus').filter(has_text='1 records retrieved').wait_for()
            assert plugin_calls == ['plugin']
            assert 'cannot preview' in dialogs[-1]
            assert page.get_by_text('People & invitations', exact=True).count() == 0
            page.get_by_role('button', name='Português', exact=True).click()
            page.get_by_role('heading', name='Plano de pesquisa', exact=True).wait_for()
            assert config['question'] in page.locator('#searchContext').inner_text()
            for width in (1440, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.screenshot(path=f'/tmp/crivo-search-{width}.png', full_page=True)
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
