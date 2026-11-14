"""Agent suggestions: the AI note, the re-check queue and leaving it by saving a decision."""

import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

root = Path(__file__).resolve().parents[1]
tmp = Path(tempfile.mkdtemp(prefix='crivo-suggestions-'))
store = Store(tmp / 'review.sqlite')
cfg = json.loads((root / 'examples/protocol.json').read_text())
cfg['active_stage'] = 'full_text'
run = store.create_run('Suggestions · full text', cfg)['id']
store.import_records(run, 'fixture', '', json.loads((root / 'examples/records.json').read_text())[:3])
ids = [r['id'] for r in store.records(run)]
human = {'reviewer': 'Fixture', 'rationale': 'Read', 'expected_previous': None}
store.review_eligibility(run, ids[0], {**human, 'decision': 'retain'})
store.review_eligibility(run, ids[1], {**human, 'decision': 'exclude', 'exclusion_code': 'E07', 'quote': 'An essay'})
store.review_eligibility(run, ids[2], {**human, 'decision': 'retain'})
agent = {'reviewer': 'agent-ft-test', 'actor_type': 'agent', 'rationale': 'Synthetic agent rationale.', 'confidence': 'high'}
store.suggest(run, ids[0], {**agent, 'decision': 'exclude', 'exclusion_code': 'E04', 'quote': 'Synthetic verbatim passage', 'page': 4})
store.suggest(run, ids[1], {**agent, 'decision': 'retain', 'quote': 'Another passage', 'page': 2})
store.suggest(run, ids[2], {**agent, 'decision': 'retain', 'quote': 'Agreeing passage', 'page': 1})

srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{srv.server_port}'
errors = []

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1440, 'height': 1000}, locale='en-US')
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(f'{base}/runs/{run}/overview')
    page.get_by_text('2 papers have an AI note that disagrees with your decision.').wait_for()
    page.get_by_role('button', name='Open the re-check queue →').click()
    page.locator('#sidebarToggle').click()
    page.wait_for_selector('.record.selected')
    assert page.locator('#statusFilter').input_value() == 'recheck'
    assert page.locator('.record').count() == 2, page.locator('.record').count()
    assert 'To re-check' in page.locator('#stats').text_content()
    note = page.locator('.ai-note')
    assert note.get_attribute('data-state') == 'disagrees'
    assert 'Synthetic verbatim passage' in note.inner_text() and 'p. 4' in note.inner_text()
    assert page.locator('.record.selected .tag.ai').count() == 1
    page.keyboard.press('r')
    page.locator('button[name=advance]').click()
    page.wait_for_function("() => document.querySelectorAll('.record').length === 1")
    assert store.records(run)[0]['eligibility'][-1]['data']['decision'] == 'retain'
    assert len(store.records(run)[0]['eligibility']) == 2
    page.goto(f'{base}/runs/{run}/eligibility/{ids[2]}')
    page.wait_for_selector('.ai-note')
    assert page.locator('.ai-note').get_attribute('data-state') == 'agrees'
    page.get_by_role('button', name='Português', exact=True).click()
    page.get_by_text('Concorda com a sua decisão').wait_for()
    page.screenshot(path=str(tmp / 'ai-note-pt.png'))
    page.set_viewport_size({'width': 390, 'height': 844})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    assert not errors, errors
    browser.close()
print('SUGGESTIONS UI PASS; screenshots:', tmp)
