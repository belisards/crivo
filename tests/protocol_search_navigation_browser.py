"""Delayed collection responses cannot mix runs; research text stays inert in forms."""

import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from browser_helpers import navigate
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.search import SearchResult
from crivo.server import handler

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    store = Store(Path(tmp) / 'navigation.sqlite')
    config = json.loads((root / 'examples/protocol.json').read_text())
    attack = '<img src=x onerror="window.researchExecuted=true">'
    config['question'] = attack
    config['criteria']['nested'] = {'include': [False, {'literal': attack}]}
    config['queries'][0]['query'] = attack
    config['queries'][0]['custom'] = {'keep': [None, {'value': attack}]}
    first = store.create_run('First research run', config)['id']
    second = store.create_run('Second research run', config)['id']
    for rid, label in ((first, 'FIRST'), (second, 'SECOND')):
        store.import_records(rid, label, '', [{'title': label + attack}])
        store.import_records(
            rid,
            label + ' empty',
            attack,
            [],
            SearchResult(
                [],
                {
                    'provider': config['queries'][0]['source'],
                    'query_name': config['queries'][0]['name'],
                    'reported_count': 0,
                    'retrieved_count': 0,
                    'complete': True,
                },
            ),
        )
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
            page = browser.new_page(locale='en-US', viewport={'width': 1440, 'height': 1000})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{server.server_port}/runs/{second}/search')
            page.locator('#searchHistory [data-import-id]').first.wait_for()
            held = []

            def delay_first(route):
                if route.request.url.endswith(('/records', '/imports')):
                    held.append(route)
                else:
                    route.continue_()

            page.route(f'**/api/runs/{first}/*', delay_first)
            page.select_option('#projects', store.run(first)['project_id'])
            page.wait_for_function('(rid) => document.querySelector("#projects").value === rid', arg=store.run(first)['project_id'])
            # Pump browser events until both independent responses have been held.
            for _ in range(100):
                if len(held) == 2:
                    break
                page.wait_for_timeout(20)
            assert len(held) == 2
            page.select_option('#projects', store.run(second)['project_id'])
            page.wait_for_function('(rid) => current.id === rid && collectionImports.every(i => i.run_id === rid)', arg=second)
            for route in held:
                data = store.records(first) if route.request.url.endswith('/records') else store.collection_imports(first)
                route.fulfill(json=data)
            page.wait_for_timeout(200)
            state = page.evaluate('({run:current.id, imports:collectionImports.map(i=>i.run_id), records:records.map(r=>r.run_id)})')
            assert state['run'] == second, state
            assert set(state['imports']) == {second}, state
            assert set(state['records']) == {second}, state
            navigate(page, 'search')
            assert 'FIRST' not in page.locator('#searchHistory').inner_text()
            assert 'SECOND empty' in page.locator('#searchHistory').inner_text()
            assert page.locator('#search img').count() == 0
            assert page.evaluate('window.researchExecuted !== true')
            page.locator('#searchContext [data-search-protocol]').click()
            page.locator('#forkRun').click()
            page.locator('#runForm [name=name]').fill('Inert research revision')
            page.locator('#protocolEditor [data-field=question]').fill('Edited safely ' + attack)
            draft = page.evaluate('ProtocolUI.read()')
            assert draft['criteria']['nested'] == config['criteria']['nested']
            assert draft['queries'][0]['custom'] == config['queries'][0]['custom']
            assert draft['queries'][0]['query'] == attack
            for width in (1440, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
                assert page.locator('#runDialog').evaluate('(el) => el.scrollWidth <= el.clientWidth'), width
                page.evaluate('window.scrollTo(0, 0)')
                page.locator('#runDialog').evaluate('(el) => el.scrollTop = 0')
                page.screenshot(path=f'/tmp/crivo-protocol-form-{width}.png')
            assert page.locator('#runDialog img').count() == 0
            assert page.evaluate('window.researchExecuted !== true')
            assert not errors, errors
            browser.close()
        print('PASS: out-of-order collection requests, inert research text, nested revision fields and responsive form')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
