"""Keyword filter UI: preview, apply, hidden queue, per-record outcome, switch off, Portuguese."""

import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

ROOT = Path(__file__).resolve().parents[1]
store = Store(Path(tempfile.mkdtemp()) / 'db.sqlite')
run = store.create_run('filters', json.loads((ROOT / 'examples/protocol.json').read_text()))['id']
store.import_records(
    run,
    'fixture',
    '',
    [
        {'title': 'A YouTube sock-puppet audit', 'abstract': 'Recommendations drift.'},
        {'title': 'Instagram Reels and elections', 'abstract': 'Interviews.'},
        {'title': 'Facebook feed experiment', 'abstract': 'Chronological feeds.'},
        {'title': 'Recommendation and polarization', 'abstract': ''},
    ],
)
server = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=server.serve_forever, daemon=True).start()
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1280, 'height': 900})
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.add_init_script("localStorage.setItem('crivo-language','en')")
    page.goto(f'http://127.0.0.1:{server.server_port}/')
    page.wait_for_selector('.record')
    assert page.locator('.record').count() == 4
    page.locator('#workspaceTools summary').click()
    page.locator('nav [data-view=filters]').click()
    page.fill('#filterForm [name=name]', 'Video platforms')
    page.fill('#filterForm [name=terms]', 'YouTube*\nTikTok\nInstagram*')
    page.get_by_role('button', name='Preview').click()
    page.get_by_role('heading', name='2 kept · 1 hidden · 1 unverifiable').wait_for()
    assert store.filters(run) == []
    page.get_by_role('button', name='Apply filter').click()
    page.locator('#notice', has_text='Keyword filter applied').wait_for()
    page.locator('nav [data-view=screen]').click()
    assert page.locator('.record').count() == 3, page.locator('.record').count()
    assert page.locator('#queueSummary').inner_text() == '1 hidden by keyword filters · 1 unverifiable'
    page.select_option('#statusFilter', 'filtered')
    assert page.locator('.record').count() == 1
    page.locator('.record').first.click()
    assert 'Video platforms: filtered out · no term found' in page.locator('#paper').inner_text()
    page.select_option('#statusFilter', 'all')
    page.click('[data-language]')
    page.locator('#queueSummary', has_text='1 ocultos por filtros').wait_for()
    page.click('[data-language]')
    page.locator('#workspaceTools summary').click()
    page.locator('nav [data-view=filters]').click()
    page.get_by_role('button', name='Switch off').click()
    page.locator('#notice', has_text='back in the queue').wait_for()
    page.locator('nav [data-view=screen]').click()
    assert page.locator('.record').count() == 4
    browser.close()
server.shutdown()
assert not errors, errors
print('FILTER UI PASS: preview, apply, hidden queue, outcomes, Portuguese, switch off, no JS errors')
