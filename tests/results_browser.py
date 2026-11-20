"""Custom dimensions and exact Results-to-Explorer selections, using disposable data."""

import os
import tempfile
import threading
import urllib.request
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
    if os.environ.get('NEKO_CDP'):
        # The remote browser cannot reach the fixture's local loopback server.
        def forward_fixture(route):
            with urllib.request.urlopen(route.request.url) as response:
                route.fulfill(status=response.status, headers=dict(response.headers), body=response.read())

        page.route(f'{base}/**', forward_fixture)
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(f'{base}/runs/{run}/results')
    page.locator('.results-sankey').wait_for()
    assert not page.locator('#resultsShareBasis').is_visible()
    assert not page.locator('.map-flow-grid').is_visible()
    assert not page.locator('.map-breakdown').is_visible()
    page.locator('.results-settings > summary').click()
    page.locator('[data-results-disclosure="connections-0"] > summary').click()
    assert page.locator('#resultsShareBasis').input_value() == 'source'
    flows = page.locator('.map-flow-group').first
    assert flows.locator('.map-flow-value strong').all_text_contents() == ['100%', '100%', '50%', '50%']
    assert flows.locator('.map-flow-value small').all_text_contents() == ['2 / 2 papers', '2 / 2 papers', '1 / 2 papers', '1 / 2 papers']
    widths = page.locator('.map-links path').evaluate_all('(paths) => paths.map(p => Number(p.getAttribute("stroke-width")))')
    assert set(widths) == {16, 32}
    page.select_option('#resultsShareBasis', 'all')
    assert flows.locator('.map-flow-value strong').all_text_contents() == ['66.7%', '66.7%', '33.3%', '33.3%']
    page.select_option('#resultsShareBasis', 'target')
    assert 'Share of destination' in page.locator('.map-share-legend').inner_text()
    page.select_option('#resultsShareBasis', 'source')
    page.select_option('#resultsActor', 'human')
    cross_flow = flows.get_by_role('button', name='Alpha → Beta')
    assert '50%' in cross_flow.inner_text()
    page.select_option('#resultsShareBasis', 'target')
    assert '100%' in cross_flow.inner_text()
    cross_flow.click()
    assert page.locator('.map-subtotal').inner_text() == '1 / 2 papers'
    page.locator('[data-map-papers]').click()
    assert page.locator('[data-explore-record]').count() == 1
    page.evaluate("view('results')")
    page.select_option('#resultsActor', 'all')
    page.select_option('#resultsShareBasis', 'source')
    assert page.locator('select[data-map]').count() == 3
    page.locator('select[data-map]').first.select_option('fourth')
    page.locator('[data-move-map]').nth(1).click()
    assert page.locator('select[data-map]').first.input_value() == 'second'
    page.locator('[data-add-map]').click()
    assert page.locator('select[data-map]').count() == 4
    page.locator('[data-remove-map]').last.click()
    assert page.locator('select[data-map]').count() == 3
    node = page.locator('.map-nodes [role=button]').nth(2)
    node.hover()
    panel = page.locator('.map-breakdown')
    assert 'FOURTH: Alpha' in panel.inner_text()
    assert '2 / 2 (100%)' in panel.inner_text()
    assert '1 / 2 (50%)' in panel.inner_text()
    assert panel.locator('section').count() == 2
    assert 'Inputs' in panel.inner_text() and 'Outputs' in panel.inner_text()
    colors = page.locator('.map-links .map-active').evaluate_all('(links) => links.map(link => link.style.stroke)')
    assert len(set(colors)) == 4
    swatches = panel.locator('.map-swatch').evaluate_all('(items) => items.map(item => getComputedStyle(item).backgroundColor)')
    assert set(swatches) == set(colors)
    assert page.locator('.map-links .map-active').count() == 4
    assert page.locator('.map-nodes .map-active').count() == 5
    page.screenshot(path=str(tmp / 'results-hover.png'), full_page=True)
    page.keyboard.press('Escape')
    assert page.locator('.map-inspecting').count() == 0
    node.focus()
    assert 'FOURTH: Alpha' in panel.inner_text()
    page.keyboard.press('Escape')
    page.locator('details[data-results-disclosure]').evaluate_all('(panels) => panels.forEach(panel => panel.open = false)')
    for width in [1440, 768, 390]:
        page.set_viewport_size({'width': width, 'height': 1000})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        page.screenshot(path=str(tmp / f'results-{width}.png'), full_page=True)
    page.set_viewport_size({'width': 1440, 'height': 1000})
    page.locator('.map-nodes [role=button]').first.focus()
    page.keyboard.press('Enter')
    assert page.locator('.map-subtotal').inner_text() == '2 / 3 papers'
    assert page.locator('.map-filter-chip').count() == 1
    assert page.locator('.map-nodes [role=button]').count() == 5
    # A second criterion must be retained even when it matches the same papers.
    page.locator('.map-nodes [role=button]').filter(has_text='Alpha').nth(1).click()
    assert page.locator('.map-subtotal').inner_text() == '2 / 3 papers'
    assert page.locator('.map-filter-chip').count() == 2
    assert page.locator('.map-nodes [role=button]').count() == 4
    page.locator('[data-map-unfilter][data-field="fourth"]').click()
    assert page.locator('.map-filter-chip').count() == 1
    assert page.locator('.map-nodes [role=button]').count() == 5
    page.locator('.map-nodes [role=button]').filter(has_text='Beta').last.click()
    assert page.locator('.map-subtotal').inner_text() == '1 / 3 papers'
    page.locator('.map-nodes [role=button]').first.click()
    page.locator('details[data-results-disclosure]').evaluate_all('(panels) => panels.forEach(panel => panel.open = false)')
    for width in [1440, 768, 390]:
        page.set_viewport_size({'width': width, 'height': 1000})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        page.screenshot(path=str(tmp / f'subtotal-{width}.png'), full_page=True)
    page.set_viewport_size({'width': 1440, 'height': 1000})
    # Removing the upstream filter expands the population without losing the later filter.
    page.locator('[data-map-unfilter][data-field="second"]').click()
    assert page.locator('.map-subtotal').inner_text() == '2 / 3 papers'
    assert page.locator('.map-filter-chip').count() == 1
    assert 'THIRD: Beta' in page.locator('.map-filter-chip').inner_text()
    page.locator('[data-map-clear]').click()
    assert page.locator('.map-subtotal').inner_text() == '3 / 3 papers'
    assert page.locator('.map-filter-chip').count() == 0
    page.locator('.map-nodes [role=button]').first.click()
    page.locator('.map-nodes [role=button]').filter(has_text='Beta').last.click()
    page.locator('[data-map-unfilter][data-field="third"]').click()
    assert page.locator('.map-subtotal').inner_text() == '2 / 3 papers'
    page.locator('[data-map-papers]').click()
    page.locator('#clearResultSelection').wait_for()
    assert page.locator('[data-explore-record]').count() == 2
    page.locator('#clearResultSelection').click()
    assert page.locator('[data-explore-record]').count() == 3
    page.evaluate("view('results')")
    assert page.locator('select[data-map]').first.input_value() == 'second'
    page.locator('.results-settings > summary').click()
    page.select_option('#resultsActor', 'agent')
    link = page.locator('.map-links path').first
    link.evaluate('(path) => path.closest("svg").scrollIntoView({block: "center"})')
    point = link.evaluate("""path => {
        const point = path.getPointAtLength(path.getTotalLength() / 2);
        const screen = new DOMPoint(point.x, point.y).matrixTransform(path.getScreenCTM());
        return {x: screen.x, y: screen.y};
    }""")
    page.mouse.move(point['x'], point['y'])
    assert '1 / 1 (100%)' in panel.inner_text()
    page.mouse.click(point['x'], point['y'])
    assert page.locator('.map-subtotal').inner_text() == '1 / 1 papers'
    page.locator('[data-map-papers]').click()
    assert page.locator('[data-explore-record]').count() == 1
    assert page.locator('[data-explore-record]').first.get_attribute('data-explore-record') == ids[2]
    page.evaluate("view('results')")
    page.select_option('#resultsActor', 'all')
    page.locator('.results-questions > summary').click()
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
