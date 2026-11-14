"""Mobile reading, PDF text safety, document switching and thumb-friendly review."""

import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from pdf_fixture import make_pdf
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

root = Path(tempfile.mkdtemp(prefix='crivo-mobile-reader-'))
store = Store(root / 'review.sqlite')
config = {
    'version': '1',
    'question': 'Mobile reading',
    'criteria': {'context': 'Real platforms'},
    'queries': [],
    'active_stage': 'full_text',
}
run = store.create_run('Mobile full-text review', config)['id']
store.import_records(
    run, 'fixture', '', [{'title': 'Political recommendations and exposure', 'abstract': 'Synthetic fixture.'}, {'title': 'Next study'}]
)
a, b = [r['id'] for r in store.records(run)]
first = store.attach_document(
    run,
    a,
    'main.pdf',
    make_pdf(
        ['A readable paper\nPolitical recommendations and exposure.\n<script>alert(1)</script>', 'Methods\nThe next page of the paper.']
    ),
    'fixture',
)
second = store.attach_document(run, a, 'supplement.pdf', make_pdf(['Supplementary methods']), 'fixture')
blank = store.attach_document(run, b, 'scanned.pdf', make_pdf(['']), 'fixture')
srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, locale='en-US')
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(f'http://127.0.0.1:{srv.server_port}')
    page.wait_for_selector('.record', state='attached')
    # Outside focus mode the phone layout already reads, decides and navigates from the dock.
    assert page.locator('#mobileReviewDock').is_visible()
    assert not page.locator('.assessment-pane').is_visible()
    assert not page.locator('nav').is_visible() and not page.locator('#sidebarToggle').is_visible()
    page.locator('#menuToggle').click()
    assert page.locator('#menuToggle').get_attribute('aria-expanded') == 'true'
    assert not page.locator('nav button[data-view=filters]').is_visible()
    page.locator('#workspaceTools summary').click()
    assert page.locator('nav button[data-view=filters]').is_visible() and page.locator('#export').is_visible()
    assert page.locator('nav button[data-view=filters]').bounding_box()['height'] >= 44
    page.keyboard.press('Escape')
    assert not page.locator('nav').is_visible()
    page.locator('#mobileQueue').click()
    assert page.locator('.queue').is_visible()
    page.mouse.click(385, 300)
    assert not page.locator('.queue').is_visible()
    page.locator('#focusToggle').click()
    page.get_by_text('A readable paper', exact=False).wait_for()
    assert page.locator('.text-page').count() == 2
    assert page.locator('#readableText script').count() == 0
    assert '<script>alert(1)</script>' in page.locator('#readableText').inner_text()
    assert not page.locator('.assessment-pane').is_visible()
    assert page.locator('#mobileReviewDock').is_visible()
    page.locator('#largerText').click()
    assert page.locator('#readableText').get_attribute('data-size') == '20'
    for width in (390, 360, 768, 1440):
        page.set_viewport_size({'width': width, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        page.screenshot(path=str(root / f'reader-{width}.png'), full_page=True)
    page.set_viewport_size({'width': 390, 'height': 844})
    page.locator('.text-page').first.scroll_into_view_if_needed()
    page.screenshot(path=str(root / 'mobile-reading-viewport.png'))
    page.locator('#mobileDecide').click()
    assert page.locator('.assessment-pane').is_visible()
    assert not page.locator('.reading-pane').is_visible()
    page.locator('[data-eligibility=retain]').click()
    page.locator('[name=rationale]').fill('Read the complete paper; retain for coding.')
    page.locator('#mobileRead').click()
    page.select_option('#readerDocument', second['id'])
    page.get_by_text('Supplementary methods', exact=False).wait_for()
    page.select_option('#readerDocument', first['id'])
    page.get_by_text('A readable paper', exact=False).wait_for()
    page.locator('#pdfView').click()
    assert page.locator('iframe').is_visible()
    page.locator('#textView').click()
    page.locator('#mobileDecide').click()
    assert page.locator('[name=rationale]').input_value() == 'Read the complete paper; retain for coding.'
    page.screenshot(path=str(root / 'mobile-decision.png'), full_page=True)
    page.locator('[data-eligibility=retain]').scroll_into_view_if_needed()
    page.screenshot(path=str(root / 'mobile-decision-viewport.png'))
    # Deciding swaps the Decide button for Save & next, keeping the dock to a single row.
    assert not page.locator('#mobileDecide').is_visible()
    boxes = [page.locator('#' + b).bounding_box() for b in ('mobileQueue', 'mobilePrevious', 'mobileRead', 'mobileSave', 'mobileNext')]
    assert len({round(box['y']) for box in boxes}) == 1, boxes
    for box in boxes:
        assert box['height'] >= 44 and box['width'] >= 44 and box['y'] + box['height'] <= 844, box
    page.locator('#mobileSave').click()
    page.get_by_text('No readable text was found.', exact=False).wait_for()
    assert not page.locator('.assessment-pane').is_visible()
    assert store.records(run)[0]['eligibility'][0]['data']['decision'] == 'retain'
    page.locator('#pdfView').click()
    assert page.locator('iframe').is_visible()
    assert not errors, errors
    browser.close()
srv.shutdown()
print(f'MOBILE READER PASS; screenshots: {root}')
