import json
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

root = Path.cwd()
tmp = Path(tempfile.mkdtemp())
store = Store(tmp / 'db.sqlite')
cfg = json.loads((root / 'examples/protocol.json').read_text())
cfg['active_stage'] = 'full_text'
run = store.create_run('Results test', cfg)['id']
store.import_records(run, 'fixture', '', [{'title': 'First paper'}, {'title': 'Second paper'}])
ids = [x['id'] for x in store.records(run)]
for rid in ids:
    store.review_eligibility(run, rid, {'decision': 'retain', 'reviewer': 'Tester', 'rationale': 'Eligible', 'expected_previous': None})
tax = store.add_taxonomy(run, json.loads((root / 'examples/taxonomy.json').read_text()))
for i, rid in enumerate(ids):
    store.code(
        run,
        rid,
        {
            'taxonomy_id': tax['id'],
            'reviewer': 'agent/test' if i else 'Tester',
            'actor_type': 'agent' if i else 'human',
            'basis': 'abstract',
            'expected_previous': None,
            'values': {
                'platforms': {'values': ['youtube', 'tiktok'] if i else ['youtube']},
                'main_finding': {'value': 'mixed'},
                'country': {'text': 'Brasil, USA (New York, Texas)' if i else 'Brazil'},
                'political_outcome': {'values': ['extremity']},
                'direction': {'value': 'right'},
            },
        },
    )
srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(f'http://127.0.0.1:{srv.server_port}/runs/{run}/results')
    page.get_by_text('Latest coding per retained paper').wait_for()
    assert '2 / 2' in page.locator('.results-summary').inner_text()
    card = page.locator('.results-card', has_text='Platforms studied')
    assert '2 (100%)' in card.inner_text() and '1 (50%)' in card.inner_text()
    country = page.locator('.results-card', has_text='Country / market')
    assert 'Brazil' in country.inner_text() and '2 (100%)' in country.inner_text() and 'United States' in country.inner_text()
    assert page.locator('.map-links path').count() == 3
    assert 'YouTube → Extremity / radicalization: 2' in page.locator('.results-link-list').text_content()
    country.get_by_role('button', name='Brazil 2 (100%)').click()
    assert page.locator('#explorerCount').inner_text() == 'Showing 2 of 2 records'
    assert 'Country / market: Brazil' in page.locator('.explore-selection').inner_text()
    page.locator('#clearResultsSelection').click()
    page.get_by_role('button', name='Results', exact=True).click()
    card = page.locator('.results-card', has_text='Platforms studied')
    finding = page.locator('.results-card', has_text='Main finding')
    assert finding.locator('progress').count() == 0 and finding.locator('li').count() == 2
    page.select_option('#resultsActor', 'human')
    assert '1 / 1 answered' in card.inner_text()
    assert page.locator('.map-links path').count() == 2
    assert 'Second paper' not in finding.inner_text()
    page.select_option('#resultsActor', 'agent')
    assert 'Second paper' in finding.inner_text()
    page.locator('.map-links path').first.dispatch_event('click')
    assert 'Showing 1 of 2 records' in page.locator('#explorerCount').inner_text()
    page.get_by_role('button', name='Results', exact=True).click()
    page.get_by_role('button', name='Português', exact=True).click()
    page.get_by_text('Resultados', exact=True).first.wait_for()
    for width in [1440, 768, 390]:
        page.set_viewport_size({'width': width, 'height': 900})
        page.screenshot(path=f'/tmp/crivo-results-{width}.png', full_page=True)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
    assert not errors, errors
    browser.close()
print('Results browser checks passed; screenshots in /tmp/crivo-results-*.png')
