"""Optional isolated UI check: pip install playwright; CHROMIUM=/path/to/chromium."""

import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from browser_helpers import confirm_setup, navigate, open_review
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    store = Store(Path(tmp) / 'ui.sqlite')
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), headless=True, args=['--no-sandbox']
            )
            page = browser.new_page(viewport={'width': 1440, 'height': 1080})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{server.server_port}/app')
            page.locator('#workspaceTools summary').click()
            page.locator('#newRun').click()
            page.locator('#runForm [name=name]').fill('Browser verification')
            confirm_setup(page)
            page.locator('#advancedConfig summary').click()
            page.locator('#config').fill((ROOT / 'examples/protocol.json').read_text())
            confirm_setup(page)
            page.get_by_role('button', name='Create project', exact=True).click()
            page.get_by_role('heading', name='Browser verification').wait_for()
            navigate(page, 'import')
            page.locator('#importForm [name=source]').fill('Synthetic UI fixture')
            page.locator('#importForm [name=file]').set_input_files(str(ROOT / 'examples/records.json'))
            page.get_by_role('button', name='Import into this project').click()
            open_review(page)
            page.locator('.record').first.click()
            page.locator('[name=reviewer]').locator('xpath=ancestor::details').evaluate('(el) => el.open = true')
            page.locator('[name=reviewer]').fill('Automated UI test')
            page.locator('[name=rationale]').fill('Synthetic UI test: publication status requires checking.')
            page.get_by_role('button', name='Save assessment', exact=True).click()
            page.get_by_role('status').filter(has_text='Assessment saved').wait_for()
            page.reload()
            page.locator('.audit-panel > summary').click()
            page.get_by_text('Decision history (1)', exact=True).wait_for()
            navigate(page, 'duplicates')
            page.get_by_role('button', name='Preview matches').click()
            page.get_by_role('heading', name='1 exact matches · 0 candidates').wait_for()
            page.get_by_role('button', name='Apply exact matches').click()
            page.get_by_role('button', name='Restore', exact=True).wait_for()
            page.get_by_role('button', name='Restore', exact=True).click()
            page.get_by_role('status').filter(has_text='Duplicate link removed').wait_for()
            navigate(page, 'protocol')
            page.get_by_role('button', name='Create a new version').click()
            revised = json.loads(page.locator('#config').input_value())
            assert revised['version'] == '1.0.0-revision'
            page.locator('#runForm [name=name]').fill('Revised run')
            confirm_setup(page)
            page.get_by_role('button', name='Create project', exact=True).click()
            page.locator('#runDialog').wait_for(state='hidden')
            assert len(store.runs()) == 2
            original = next(r for r in store.runs() if r['name'] == 'Browser verification')
            assert original['snapshot']['version'] == '1.0.0'
            page.locator('#runs').select_option(original['id'])
            page.locator('#appMenu [data-view=screen]').click()
            page.locator('.record').first.wait_for()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.set_viewport_size({'width': 390, 'height': 844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors, errors
            browser.close()
        print('UI PASS: create, import, annotate, reload, dedupe, restore, revise, responsive layout, no JS errors')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
