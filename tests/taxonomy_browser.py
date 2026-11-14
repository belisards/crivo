"""Detailed coding with an article taxonomy: chips, evidence, basis, history and the narrow layout."""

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
tmp = Path(tempfile.mkdtemp(prefix='crivo-taxonomy-'))
store = Store(tmp / 'review.sqlite')
cfg = json.loads((root / 'examples/protocol.json').read_text())
cfg['active_stage'] = 'full_text'
run = store.create_run('Taxonomy · full text', cfg)['id']
store.import_records(run, 'fixture', '', json.loads((root / 'examples/records.json').read_text())[:2])
ids = [r['id'] for r in store.records(run)]
for rid in ids:
    store.review_eligibility(run, rid, {'decision': 'retain', 'reviewer': 'Fixture', 'rationale': 'Read', 'expected_previous': None})
store.add_taxonomy(run, json.loads((root / 'examples/taxonomy.json').read_text()))

srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{srv.server_port}'
errors = []

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1440, 'height': 1000}, locale='en-US')
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(f'{base}/runs/{run}/coding/{ids[0]}')
    form = page.locator('#annotationForm[data-kind=taxonomy]')
    form.wait_for()
    assert form.locator('select[name=decision]').count() == 0 and form.locator('[name^=check_]').count() == 0
    assert form.locator('input[name=basis]:checked').get_attribute('value') == 'abstract'
    form.get_by_text('YouTube', exact=True).click()
    form.get_by_text('TikTok', exact=True).click()
    form.get_by_text('Simulated users (personas, bots)').click()
    platforms = form.locator('.tax-field', has_text='Platforms studied')
    platforms.get_by_text('Unclear').click()
    assert not form.locator('input[name=tax_platforms][value=youtube]').is_checked()
    platforms.get_by_text('YouTube', exact=True).click()
    platforms.get_by_text('TikTok', exact=True).click()
    assert not form.locator('input[name=tax_platforms][value=unclear]').is_checked()
    form.locator('.tax-field', has_text='Partisan direction found').get_by_text('Not reported').click()
    form.locator('input[name=tax_text_country]').fill('Germany')
    form.locator('.tax-field', has_text='Platforms studied').locator('summary').click()
    form.locator('textarea[name=tax_quote_platforms]').fill('We audit YouTube and TikTok')
    page.screenshot(path=str(tmp / 'taxonomy-desktop.png'), full_page=True)
    page.get_by_role('button', name='Save & next').click()
    page.wait_for_function(f"() => location.pathname.endsWith('{ids[1]}')")
    coding = store.records(run)[0]['codings'][-1]['data']
    platforms_saved = coding['values']['platforms']
    assert sorted(platforms_saved['values']) == ['tiktok', 'youtube'] and platforms_saved['quote'] == 'We audit YouTube and TikTok', coding
    assert coding['values']['personalization'] == {'value': 'simulated'}
    assert coding['values']['country'] == {'text': 'Germany'} and coding['basis'] == 'abstract'
    assert 'compared_platforms' not in coding['values'] and coding['values']['direction'] == {'value': 'not_reported'}

    page.get_by_role('button', name='Save coding').click()
    page.get_by_text('Answer at least one taxonomy field.').wait_for()

    page.goto(f'{base}/runs/{run}/coding/{ids[0]}')
    form.wait_for()
    assert form.locator('input[name=tax_platforms][value=tiktok]').is_checked()
    page.locator('.audit-panel > summary').click()
    assert 'Coding history (1)' in page.locator('#paper').inner_text()
    form.get_by_text('Instagram', exact=True).click()
    page.get_by_role('button', name='Save coding').click()
    page.wait_for_function("() => document.querySelector('.audit-panel').textContent.includes('Coding history (2)')")
    assert store.records(run)[0]['codings'][-1]['data']['supersedes'] == store.records(run)[0]['codings'][0]['id']

    page.get_by_role('button', name='Português', exact=True).click()
    page.get_by_text('Taxonomia do artigo').wait_for()
    page.set_viewport_size({'width': 390, 'height': 844})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.screenshot(path=str(tmp / 'taxonomy-phone-pt.png'), full_page=True)
    assert not errors, errors
    browser.close()
print('TAXONOMY UI PASS; screenshots:', tmp)
