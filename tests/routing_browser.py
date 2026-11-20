"""Deep links, back/forward navigation and the next-unreviewed queue against a disposable database."""

import json
import os
import re
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from browser_helpers import navigate, open_review, select_run
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

root = Path(__file__).resolve().parents[1]
tmp = Path(tempfile.mkdtemp(prefix='crivo-routing-'))
store = Store(tmp / 'review.sqlite')
cfg = json.loads((root / 'examples/protocol.json').read_text())
fixture = json.loads((root / 'examples/records.json').read_text())
# Route ordering needs six independent papers; DOI linking is covered by collection tests.
for index, record in enumerate(fixture):
    record['doi'] = f'10.0000/routing-{index}'
run = store.create_run('Routing · title and abstract', cfg)['id']
store.import_records(run, 'fixture', '', fixture)
ids = [r['id'] for r in store.records(run)]
for done in (ids[0], ids[2], ids[3]):
    store.annotate(
        run, done, {'stage': 'title_abstract', 'decision': 'incerto', 'reviewer': 'Fixture', 'rationale': 'Seen', 'expected_previous': None}
    )
cfg['active_stage'] = 'full_text'
full = store.create_run('Routing · full text', cfg)['id']
store.import_records(full, 'fixture', '', fixture[:3])
full_ids = [r['id'] for r in store.records(full)]
store.review_eligibility(full, full_ids[0], {'decision': 'retain', 'reviewer': 'Fixture', 'rationale': 'Keep', 'expected_previous': None})

srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{srv.server_port}'
errors = []


def path(page):
    return page.evaluate('location.pathname')


def chosen(page):
    return page.locator('.record.selected').get_attribute('data-record')


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1440, 'height': 1000}, locale='en-US')
    page.on('pageerror', lambda e: errors.append(str(e)))

    # Home resolves to the newest run; Review opens its first pending paper.
    page.goto(base + '/')
    page.locator('#overview:not(.hidden)').wait_for()
    open_review(page)
    page.wait_for_selector('.record.selected', state='attached')
    assert re.fullmatch(rf'/runs/{full}/eligibility/{full_ids[1]}', path(page)), path(page)

    # A run link without a paper opens the first unreviewed one; history is replaced, not pushed.
    page.goto(f'{base}/runs/{run}/screen')
    page.wait_for_selector('.record.selected', state='attached')
    assert path(page) == f'/runs/{run}/screen/{ids[1]}', path(page)
    assert chosen(page) == ids[1]
    start = page.evaluate('history.length')

    page.locator(f'[data-record="{ids[4]}"]').click()
    assert path(page) == f'/runs/{run}/screen/{ids[4]}'
    navigate(page, 'protocol')
    assert path(page) == f'/runs/{run}/protocol'
    assert page.locator('#protocol').is_visible()
    assert page.evaluate('history.length') == start + 3

    page.go_back()
    page.go_back()
    page.wait_for_function(
        f"() => location.pathname.endsWith('{ids[4]}') && !document.querySelector('#screen').classList.contains('hidden')"
    )
    assert chosen(page) == ids[4]
    page.go_back()
    page.wait_for_function(f"() => document.querySelector('.record.selected')?.dataset.record === '{ids[1]}'")
    page.go_forward()
    page.go_forward()
    page.go_forward()
    page.wait_for_function("() => !document.querySelector('#protocol').classList.contains('hidden')")

    # Entering Review again resumes the selected paper.
    page.locator('#appMenu [data-view=screen]').click()
    assert chosen(page) == ids[4] and path(page) == f'/runs/{run}/screen/{ids[4]}'

    # Deep links restore the paper, also after reload; an explicit record wins over the queue order.
    page.goto(f'{base}/runs/{run}/screen/{ids[3]}')
    page.wait_for_selector('.record.selected', state='attached')
    assert chosen(page) == ids[3]
    page.reload()
    page.wait_for_selector('.record.selected', state='attached')
    assert chosen(page) == ids[3]
    page.goto(f'{base}/runs/{run}/duplicates')
    page.wait_for_selector('#duplicates:not(.hidden)')

    # Unknown papers and runs fall back without breaking the page.
    page.goto(f'{base}/runs/{run}/screen/no-such-paper')
    page.wait_for_selector('#notice.error')
    assert chosen(page) == ids[1] and path(page) == f'/runs/{run}/screen/{ids[1]}'
    page.goto(f'{base}/runs/no-such-run/protocol')
    page.wait_for_selector('#notice.error')
    assert path(page) == f'/runs/{full}/protocol', path(page)

    # Save & next skips reviewed papers and wraps around; J and Previous / Next stay sequential.
    page.goto(f'{base}/runs/{run}/screen/{ids[4]}')
    page.wait_for_selector('#annotationForm')
    page.fill('[name=rationale]', 'Routing check')
    page.locator('button[name=advance]').click()
    page.wait_for_function(f"() => location.pathname.endsWith('{ids[5]}')")
    page.fill('[name=rationale]', 'Wraps around')
    page.locator('button[name=advance]').click()
    page.wait_for_function(f"() => location.pathname.endsWith('{ids[1]}')")
    assert chosen(page) == ids[1]
    page.locator('#nextPaper').click()
    assert chosen(page) == ids[2]
    page.locator('#paper h2').click()
    page.keyboard.press('j')
    assert chosen(page) == ids[3]
    page.locator('#previousPaper').click()
    page.locator('#previousPaper').click()
    assert chosen(page) == ids[1]
    page.fill('[name=rationale]', 'Last one')
    page.locator('button[name=advance]').click()
    page.wait_for_function(f"() => location.pathname.endsWith('{ids[2]}')")

    # Back with an unsaved draft asks first; dismissing keeps the draft and the URL.
    page.goto(f'{base}/runs/{run}/screen/{ids[0]}')
    page.wait_for_selector('#annotationForm')
    page.locator(f'[data-record="{ids[1]}"]').click()
    page.fill('[name=rationale]', 'Unsaved draft')
    page.once('dialog', lambda dialog: dialog.dismiss())
    page.go_back()
    page.wait_for_timeout(300)
    assert path(page) == f'/runs/{run}/screen/{ids[1]}', path(page)
    assert page.locator('[name=rationale]').input_value() == 'Unsaved draft'
    page.once('dialog', lambda dialog: dialog.accept())
    page.go_back()
    page.wait_for_function(f"() => document.querySelector('.record.selected')?.dataset.record === '{ids[0]}'")

    # Full-text runs carry the review step in the path.
    page.goto(f'{base}/runs/{full}/coding')
    page.wait_for_selector('.record.selected', state='attached')
    assert path(page) == f'/runs/{full}/coding/{full_ids[0]}'
    assert page.locator('#codingStep').get_attribute('aria-pressed') == 'true'
    page.locator('#eligibilityStep').click()
    assert path(page) == f'/runs/{full}/eligibility/{full_ids[1]}'
    page.go_back()
    page.wait_for_function("() => document.querySelector('#codingStep').getAttribute('aria-pressed') === 'true'")
    select_run(page, run)
    page.wait_for_function(f"() => location.pathname === '/runs/{run}/overview'")
    page.go_back()
    page.wait_for_function(f"() => document.querySelector('#runs').value === '{full}'")
    assert not errors, errors
    browser.close()
srv.shutdown()
print('ROUTING UI PASS')
