"""Custom dimensions and exact Results-to-Explorer selections, using disposable data."""

import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

tmp = Path(tempfile.mkdtemp(prefix='crivo-results-'))
store = Store(tmp / 'review.sqlite')
config = {'version': '1', 'question': 'Q', 'criteria': {'context': 'Video'}, 'queries': [], 'active_stage': 'full_text'}
run = store.create_run('Results fixture', config)['id']
store.import_records(run, 'fixture', '', [{'title': f'Paper {i}'} for i in range(3)])
ids = [r['id'] for r in store.records(run)]
definition = {
    'name': 'Fixture taxonomy',
    'version': '1',
    'fields': [
        {'id': key, 'label': key.upper(), 'type': 'multi', 'values': [['a', 'Alpha'], ['b', 'Beta']]}
        for key in ['first', 'second', 'third', 'fourth']
    ]
    + [{'id': 'country', 'label': 'Country', 'type': 'text'}],
}
taxonomy = store.add_taxonomy(run, definition)
for i, rid in enumerate(ids):
    store.review_eligibility(
        run, rid, {'decision': 'retain', 'reviewer': 'Synthetic fixture', 'rationale': 'Synthetic test data', 'expected_previous': None}
    )
    store.code(
        run,
        rid,
        {
            'taxonomy_id': taxonomy['id'],
            'basis': 'abstract',
            'reviewer': 'Synthetic fixture',
            'actor_type': 'agent' if i == 2 else 'human',
            'expected_previous': None,
            'values': {
                **{key: {'values': ['a', 'b'] if i == 0 else ['a'] if i == 1 else ['b']} for key in ['first', 'second', 'third', 'fourth']},
                'country': {'text': 'Brazil' if i < 2 else 'France'},
            },
        },
    )
other = store.create_run('Other run', config)['id']
srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{srv.server_port}'
errors = []
with sync_playwright() as p:
    browser = (
        p.chromium.connect_over_cdp(os.environ['NEKO_CDP'])
        if os.environ.get('NEKO_CDP')
        else p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    )
    page = browser.new_page(viewport={'width': 1440, 'height': 1000}, locale='en-US')
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(f'{base}/runs/{run}/results')
    page.locator('.results-sankey').wait_for()
    assert page.locator('select[data-map]').count() == 3
    page.locator('select[data-map]').first.select_option('fourth')
    page.locator('[data-move-map]').nth(1).click()
    assert page.locator('select[data-map]').first.input_value() == 'second'
    page.locator('[data-add-map]').click()
    assert page.locator('select[data-map]').count() == 4
    page.locator('[data-remove-map]').last.click()
    assert page.locator('select[data-map]').count() == 3
    for width in [1440, 768, 390]:
        page.set_viewport_size({'width': width, 'height': 1000})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        page.screenshot(path=str(tmp / f'results-{width}.png'), full_page=True)
    page.set_viewport_size({'width': 1440, 'height': 1000})
    page.locator('.map-nodes [role=button]').first.focus()
    page.keyboard.press('Enter')
    page.locator('#clearResultSelection').wait_for()
    assert page.locator('[data-explore-record]').count() == 2
    page.locator('#clearResultSelection').click()
    assert page.locator('[data-explore-record]').count() == 3
    page.evaluate("view('results')")
    assert page.locator('select[data-map]').first.input_value() == 'second'
    page.select_option('#resultsActor', 'agent')
    link = page.locator('.map-links path').first
    link.evaluate('(path) => path.closest("svg").scrollIntoView({block: "center"})')
    point = link.evaluate("""path => {
        const point = path.getPointAtLength(path.getTotalLength() / 2);
        const screen = new DOMPoint(point.x, point.y).matrixTransform(path.getScreenCTM());
        return {x: screen.x, y: screen.y};
    }""")
    page.mouse.click(point['x'], point['y'])
    assert page.locator('[data-explore-record]').count() == 1
    assert page.locator('[data-explore-record]').first.get_attribute('data-explore-record') == ids[2]
    page.evaluate("view('results')")
    page.select_option('#resultsActor', 'all')
    page.locator('.results-card', has_text='Country').get_by_role('button', name='Brazil').click()
    assert page.locator('[data-explore-record]').count() == 2
    page.evaluate("view('results')")
    page.locator('.results-card').first.get_by_role('button', name='Not reported').click()
    assert page.locator('[data-explore-record]').count() == 0
    page.locator('#clearExplorer').click()
    assert page.locator('[data-explore-record]').count() == 3
    page.evaluate("ExplorerUI.openSelection([], 'Empty selection')")
    page.evaluate('(id) => refresh(id)', other)
    page.locator('#clearResultSelection').wait_for(state='detached')
    assert not errors, errors
    browser.close()
srv.shutdown()
print('RESULTS UI PASS; screenshots:', tmp)
