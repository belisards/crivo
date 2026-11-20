"""Three-choice eligibility workflow, shortcuts, coding queue and mobile layout."""

import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from browser_helpers import open_review
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

root = Path(__file__).resolve().parents[1]
tmp = Path(tempfile.mkdtemp(prefix='crivo-eligibility-'))
store = Store(tmp / 'review.sqlite')
cfg = json.loads((root / 'examples/protocol.json').read_text())
cfg['active_stage'] = 'full_text'
run = store.create_run('Full-text eligibility', cfg)['id']
store.import_records(run, 'fixture', '', json.loads((root / 'examples/records.json').read_text())[:3])
records = store.records(run)
a, b, c = [r['id'] for r in records]
store.annotate(
    run, a, {'stage': 'title_abstract', 'decision': 'avancar', 'reviewer': 'fixture', 'rationale': 'Screened', 'expected_previous': None}
)
srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1440, 'height': 1000}, locale='en-US')
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(f'http://127.0.0.1:{srv.server_port}')
    open_review(page)
    page.wait_for_selector('.record')
    assert page.locator('[data-eligibility]').count() == 3
    assert page.locator('[name=stage]').count() == 0
    assert page.locator('#codingCount').inner_text() == '(0)'
    page.locator('#codingStep').click()
    assert page.locator('#annotationForm').count() == 0
    page.locator('#eligibilityStep').click()
    page.locator('#focusToggle').click()
    # Selecting a shortcut does not save or advance; typing cannot select decisions.
    page.keyboard.press('r')
    assert page.locator('[name=decision]').input_value() == 'retain'
    assert store.records(run)[0]['eligibility'] == []
    page.locator('[name=rationale]').press_sequentially('example: e u r')
    assert page.locator('[name=decision]').input_value() == 'retain'

    def conflict(route):
        route.fulfill(status=409, content_type='application/json', body='{"error":"Eligibility changed: reload history before saving"}')

    page.route('**/eligibility', conflict)
    page.keyboard.press('Control+Enter')
    page.locator('#notice.error').wait_for()
    assert page.locator('[name=rationale]').input_value() == 'example: e u r'
    assert page.locator('#reviewPosition').inner_text() == '1 / 3'
    assert store.records(run)[0]['eligibility'] == []
    page.unroute('**/eligibility', conflict)
    page.keyboard.press('Control+Enter')
    page.wait_for_function("() => document.querySelector('#reviewPosition').textContent === '2 / 3'")
    assert store.records(run)[0]['eligibility'][0]['data']['decision'] == 'retain'
    assert len(store.records(run)[0]['annotations']) == 1
    # Exclusion requires a reason and evidence; keyboard number picks the code.
    page.locator('#reviewPosition').click()
    page.keyboard.press('e')
    page.keyboard.press('4')
    assert page.locator('[name=exclusion_code]').input_value() == 'E04'
    page.locator('[name=rationale]').fill('Recommendation is not investigated in the methods.')
    page.keyboard.press('Control+Enter')
    page.locator('#notice.error').wait_for()
    assert store.records(run)[1]['eligibility'] == []
    assert page.locator('#reviewPosition').inner_text() == '2 / 3'
    page.locator('[name=location]').fill('Methods, page 4')
    for width in (1440, 768, 390):
        page.set_viewport_size({'width': width, 'height': 1000})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        page.screenshot(path=str(tmp / f'eligibility-{width}.png'), full_page=True)
    page.keyboard.press('Control+Enter')
    page.wait_for_function("() => document.querySelector('#reviewPosition').textContent === '3 / 3'")
    page.locator('#reviewPosition').click()
    page.keyboard.press('u')
    page.keyboard.press('Control+Enter')
    page.wait_for_function("() => document.querySelector('#draftStatus').textContent === 'Choose a decision, then save'")
    assert store.records(run)[2]['eligibility'][0]['data']['decision'] == 'uncertain'
    page.locator('#codingStep').click()
    assert page.locator('.record').count() == 1
    assert page.locator('.record.selected').get_attribute('data-record') == a
    page.locator('#eligibilityStep').click()
    page.locator('#focusToggle').click()
    # On a phone the queue is a drawer opened from the thumb dock.
    assert not page.locator('#statusFilter').is_visible()
    assert not page.locator('#sidebarToggle').is_visible()
    page.locator('#mobileQueue').click()
    page.select_option('#statusFilter', 'pending')
    assert page.locator('.record').count() == 1
    assert page.locator('.record.selected').get_attribute('data-record') == c
    page.locator('#queueClose').click()
    assert not page.locator('#statusFilter').is_visible()
    page.locator('#menuToggle').click()
    page.locator('[data-language]').click()
    assert not page.locator('#appMenu').is_visible()
    assert page.locator('[data-eligibility=retain]').inner_text() == 'R Reter para codificação'
    assert len(store.records(run)) == 3
    assert not errors, errors
    browser.close()
srv.shutdown()
print(f'ELIGIBILITY UI PASS; screenshots: {tmp}')
