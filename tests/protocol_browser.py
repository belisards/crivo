"""Structured protocol editing preserves frozen snapshots and custom nested data."""

import copy
import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from browser_helpers import confirm_setup
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    store = Store(Path(tmp) / 'protocol.sqlite')
    config = json.loads((root / 'examples/protocol.json').read_text())
    config['method'] = 'scoping_ugc'
    config['custom'] = {'nested': [False, None, 7, {'literal': '<safe>'}]}
    config['pcc']['extra'] = {'preserve': [1, 2]}
    config['criteria']['nested'] = {'years': [2020, 2026], 'include': False}
    config['queries'][0]['parameters'] = {'filter': 'exact:value', 'nested': {'keep': [1, False]}}
    config['queries'][0]['custom'] = {'preserve': True}
    run = store.create_run('Frozen protocol fixture', config)['id']
    before = copy.deepcopy(store.run(run)['snapshot'])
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
            page.goto(f'http://127.0.0.1:{server.server_port}/runs/{run}/protocol')
            page.locator('#protocolSummary .strategy-card').wait_for()
            assert page.locator('#protocolSummary').inner_text().find(config['question']) >= 0
            page.locator('#forkRun').click()
            page.locator('#runForm [name=name]').fill('Revised protocol fixture')
            original_draft = page.evaluate('ProtocolUI.read()')
            assert original_draft['custom'] == config['custom']
            assert original_draft['criteria']['nested'] == config['criteria']['nested']
            page.locator('#protocolEditor [data-field=question]').fill('A revised question?')
            page.locator('#protocolEditor [data-field="pcc.population"]').fill('Updated population')
            page.locator('#setupNext').click()
            page.locator('#setupNext').click()
            terms = '  "exact phrase" AND (A OR B)\nNOT C  '
            page.locator('#protocolQueries [data-query="0"] > summary').click()
            page.locator('#protocolQueries [data-query="0"] [data-field=query]').fill(terms)
            page.locator('#addStrategy').click()
            page.locator('#protocolQueries [data-query="1"] .collection-options').evaluate('(el) => el.open = true')
            page.locator('#protocolQueries [data-query="1"] [data-parameter=max_results]').fill('75')
            page.locator('#protocolQueries [data-query="1"] [data-parameter=filter]').fill('type:article')
            page.locator('#protocolQueries [data-query="1"] [data-field=source]').fill('custom-catalog')
            page.locator('#protocolQueries [data-query="1"] [data-field=query]').fill('raw:syntax')
            draft = page.evaluate('ProtocolUI.read()')
            assert draft['custom'] == config['custom']
            assert draft['pcc']['extra'] == config['pcc']['extra']
            assert draft['criteria'] == config['criteria']
            assert draft['queries'][0]['parameters'] == config['queries'][0]['parameters']
            assert draft['queries'][0]['custom'] == config['queries'][0]['custom']
            assert draft['queries'][0]['query'] == terms
            assert draft['queries'][1]['parameters'] == {'max_results': 75, 'filter': 'type:article'}
            # Invalid structured JSON and advanced JSON must never silently become a valid old draft.
            page.locator('#protocolQueries [data-query="0"] > summary').click()
            parameters = page.locator('#protocolQueries [data-query="0"] [data-field=parameters]')
            parameters.locator('xpath=ancestor::details[1]').evaluate('(el) => el.open = true')
            parameters.fill('{broken')
            page.locator('#addStrategy').click()
            assert page.locator('#protocolQueries [data-query]').count() == 2
            assert parameters.input_value() == '{broken'
            assert page.evaluate('!document.querySelector("#runForm").checkValidity()')
            parameters.fill(json.dumps(config['queries'][0]['parameters']))
            confirm_setup(page)
            page.locator('#config').locator('xpath=ancestor::details').evaluate('(el) => el.open = true')
            page.locator('#config').fill('{broken')
            assert page.locator('#protocolEditorFields').evaluate('(el) => el.disabled')
            assert page.evaluate('!document.querySelector("#runForm").checkValidity()')
            page.locator('#config').fill(json.dumps(draft))
            assert not page.locator('#protocolEditorFields').evaluate('(el) => el.disabled')
            assert page.locator('#protocolEditor [data-field=question]').input_value() == 'A revised question?'
            page.once('dialog', lambda dialog: dialog.dismiss())
            page.locator('#closeDialog').click()
            assert page.locator('#inlineProtocolEditor').is_visible()
            assert not page.locator('#runDialog').is_visible()
            page.once('dialog', lambda dialog: dialog.dismiss())
            page.evaluate("view('search')")
            assert page.locator('#inlineProtocolEditor').is_visible()
            assert page.locator('#protocolEditor [data-field=question]').input_value() == 'A revised question?'
            confirm_setup(page)
            page.get_by_role('button', name='Create project', exact=True).click()
            page.locator('#inlineProtocolEditor').wait_for(state='hidden')
            revised = next(r for r in store.runs() if r['id'] != run)
            snapshot = store.run(revised['id'])['snapshot']
            assert snapshot['queries'][0]['query'] == terms
            assert snapshot['queries'][1]['source'] == 'custom-catalog'
            assert snapshot['queries'][1]['parameters'] == {'max_results': 75, 'filter': 'type:article'}
            assert snapshot['method_snapshot'] == before['method_snapshot']
            assert revised['parent_run_id'] == run
            assert snapshot['custom'] == config['custom']
            assert snapshot['criteria']['nested'] == config['criteria']['nested']
            assert store.run(run)['snapshot'] == before
            page.goto(f'http://127.0.0.1:{server.server_port}/runs/{revised["id"]}/protocol')
            page.locator('#protocolSummary .strategy-card').first.wait_for()
            page.locator('#protocolSummary [data-open-strategy="0"]').click()
            page.locator('#search:not(.hidden)').wait_for()
            page.goto(f'http://127.0.0.1:{server.server_port}/runs/{run}/protocol')
            page.get_by_role('button', name='Português', exact=True).click()
            page.get_by_role('heading', name='Estratégias de busca', exact=True).wait_for()
            for width in (1440, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            assert not errors, errors
            browser.close()
        print(
            'PASS: structured editing, exact search terms, custom/nested preservation, invalid JSON guard, frozen run isolation, strategy links and responsive bilingual protocol'
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
