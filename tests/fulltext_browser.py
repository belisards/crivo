"""Full-text stage UI: stage-aware counters, documents, filters, keyboard navigation and the coding form without exclusion or period."""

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

ROOT = Path(__file__).resolve().parents[1]
tmp = tempfile.mkdtemp()
store = Store(Path(tmp) / 'db.sqlite')
cfg = json.loads((ROOT / 'examples/protocol.json').read_text())
cfg['active_stage'] = 'full_text'
run = store.create_run('ft', cfg)['id']
store.import_records(run, 'fixture', '', json.loads((ROOT / 'examples/records.json').read_text()))
recs = store.records(run)
a, b = recs[0]['id'], recs[1]['id']
store.annotate(run, a, {'stage': 'title_abstract', 'decision': 'avancar', 'reviewer': 'R', 'rationale': 'TA ok', 'expected_previous': None})
store.attach_document(run, a, 'A.pdf', b'%PDF-1.4 x', 'test')
for rec in store.records(run):
    store.review_eligibility(
        run, rec['id'], {'decision': 'retain', 'reviewer': 'fixture', 'rationale': 'Eligibility fixture', 'expected_previous': None}
    )
srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
errs = []
with sync_playwright() as p:
    br = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    pg = br.new_page()
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.goto(f'http://127.0.0.1:{srv.server_port}/')
    open_review(pg)
    pg.wait_for_selector('.record')
    pg.locator('#codingStep').click()
    stats = pg.locator('#stats').text_content()
    print('STATS', stats.replace(chr(10), ' '))
    assert 'Awaiting full-text review' in stats and 'Title/abstract screened' in stats
    first = pg.locator('.record').first.inner_text()
    print('LIST', first.replace('\n', ' | '))
    assert 'PENDING' in first.upper(), first
    pg.locator(f'[data-record="{a}"]').click()
    pg.locator('.document-links > summary').click()
    paper = pg.locator('#paper').inner_text()
    assert 'A.pdf' in paper and 'Earlier stages: Title & abstract → avancar' in paper, paper
    assert pg.locator('[name=stage]').input_value() == 'full_text'
    assert pg.locator('textarea[name=rationale]').input_value() == ''
    href = pg.locator('.documents a').get_attribute('href')
    r = pg.request.get(f'http://127.0.0.1:{srv.server_port}' + href)
    assert r.body() == b'%PDF-1.4 x'
    pg.locator('#paper h2').click()
    pg.keyboard.press('j')
    assert pg.locator('.record.selected').get_attribute('data-record') != a
    pg.keyboard.press('k')
    assert pg.locator('.record.selected').get_attribute('data-record') == a
    pg.select_option('#statusFilter', 'without_text')
    assert pg.locator('.record').count() == len(recs) - 1
    pg.select_option('#statusFilter', 'with_text')
    assert pg.locator('.record').count() == 1
    pg.select_option('#statusFilter', 'all')
    pg.locator(f'[data-record="{a}"]').click()
    assert pg.locator('select[name=exclusion_code]').count() == 0 and pg.locator('select[name=check_period]').count() == 0
    assert 'excluir' not in pg.locator('select[name=decision]').inner_text()
    pg.select_option('select[name=decision]', 'contexto')
    pg.fill('textarea[name=rationale]', 'Coded as context')
    pg.get_by_role('button', name='Save assessment', exact=True).click()
    pg.locator('#notice', has_text='saved').wait_for()
    pg.locator(f'[data-record="{b}"]').click()
    pg.locator('.record').first.click()
    hist = store.records(run)[0]['annotations']
    assert [h['data']['stage'] for h in hist] == ['title_abstract', 'full_text'], hist
    pg.click('[data-language]')
    paper = pg.locator('#paper').inner_text()
    assert 'Texto completo' in paper and 'Etapas anteriores' in paper, paper
    br.close()
assert not errs, errs
print('FT UI PASS')
