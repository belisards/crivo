"""Focus review journeys against a disposable database, never production."""

import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from browser_helpers import open_review, select_run
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

root = Path(__file__).resolve().parents[1]
tmp = Path(tempfile.mkdtemp(prefix='crivo-focus-'))
store = Store(tmp / 'review.sqlite')
cfg = json.loads((root / 'examples/protocol.json').read_text())
cfg['active_stage'] = 'full_text'
run = store.create_run('Focused review · full text', cfg)['id']
store.import_records(run, 'fixture', '', json.loads((root / 'examples/records.json').read_text()))
records = store.records(run)
a, b = records[0]['id'], records[1]['id']
store.annotate(
    run, a, {'stage': 'title_abstract', 'decision': 'avancar', 'reviewer': 'Fixture', 'rationale': 'Screened', 'expected_previous': None}
)
# A complete minimal PDF lets Chromium load the viewer without a corrupt-file warning.
objects = [
    b'<< /Type /Catalog /Pages 2 0 R >>',
    b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] >>',
]
pdf = b'%PDF-1.4\n'
offsets = [0]
for i, obj in enumerate(objects, 1):
    offsets.append(len(pdf))
    pdf += f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n'
xref = len(pdf)
pdf += b'xref\n0 4\n0000000000 65535 f \n' + b''.join(f'{n:010d} 00000 n \n'.encode() for n in offsets[1:])
pdf += f'trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
store.attach_document(run, a, 'fixture.pdf', pdf, 'test fixture')
for rec in store.records(run):
    store.review_eligibility(
        run, rec['id'], {'decision': 'retain', 'reviewer': 'fixture', 'rationale': 'Eligibility fixture', 'expected_previous': None}
    )
srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    page.on('pageerror', lambda e: errors.append(str(e)))
    base = f'http://127.0.0.1:{srv.server_port}'
    page.goto(base)
    open_review(page)
    page.wait_for_selector('.record')
    page.locator('#codingStep').click()
    page.locator(f'[data-record="{a}"]').click()
    page.locator('#focusToggle').click()
    assert not page.locator('.appbar').is_visible()
    assert not page.locator('.queue').is_visible()
    # Desktops open the original PDF first; the reviewer's choice then carries to the next paper.
    assert page.locator('iframe').is_visible() and page.locator('#pdfView').get_attribute('aria-pressed') == 'true'
    assert not page.locator('#largerText').is_visible()
    page.locator('#textView').click()
    assert not page.locator('iframe').is_visible() and page.locator('#largerText').is_visible()
    page.locator('#pdfView').click()
    assert page.locator('iframe').is_visible()
    response = page.request.get(base + page.locator('iframe').get_attribute('src'))
    assert "frame-ancestors 'self'" in response.headers['content-security-policy']
    assert "frame-ancestors 'none'" in page.request.get(base + '/').headers['content-security-policy']
    page.fill('[name=rationale]', 'Keep this unsaved draft')

    def dismiss_dialog(dialog):
        dialog.dismiss()

    page.on('dialog', dismiss_dialog)
    page.locator('#nextPaper').click()
    page.remove_listener('dialog', dismiss_dialog)
    assert page.locator('[name=rationale]').input_value() == 'Keep this unsaved draft'
    page.locator('#focusToggle').click()
    assert page.locator('[name=rationale]').input_value() == 'Keep this unsaved draft'
    page.locator('#focusToggle').click()
    for width in (1440, 768, 390):
        page.set_viewport_size({'width': width, 'height': 1000})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        page.screenshot(path=str(tmp / f'focus-{width}.png'), full_page=True)
    page.set_viewport_size({'width': 1440, 'height': 1000})

    # A conflict must preserve the draft and prevent moving to the next paper.
    def conflict(route):
        route.fulfill(status=409, content_type='application/json', body='{"error":"Conflicting judgment; reload and review history."}')

    page.route('**/annotate', conflict)
    page.locator('button[name=advance]').click()
    page.locator('#notice.error').wait_for()
    assert page.locator('[name=rationale]').input_value() == 'Keep this unsaved draft'
    assert len(store.records(run)[0]['annotations']) == 1
    page.unroute('**/annotate', conflict)
    page.locator('button[name=advance]').click()
    page.locator('#notice:not(.error)').wait_for()
    assert page.locator('.record.selected').get_attribute('data-record') == b
    assert [a['data']['stage'] for a in store.records(run)[0]['annotations']] == ['title_abstract', 'full_text']
    page.locator('#focusToggle').click()
    # Empty filtered queues must not leave an unrelated paper open.
    page.fill('#filter', 'no such paper 94391')
    assert page.locator('#annotationForm').count() == 0
    assert page.locator('#nextPaper').is_disabled()
    page.fill('#filter', '')
    page.locator('[data-language]').click()
    assert page.locator('#focusToggle').inner_text() == 'Modo foco'
    page.locator('#focusToggle').click()
    assert page.locator('button[name=advance]').inner_text() == 'Salvar e avançar'
    # Title/abstract focus uses the same desk without carrying full-text decisions over.
    cfg['active_stage'] = 'title_abstract'
    ta = store.create_run('Focused review · title and abstract', cfg)['id']
    store.import_records(ta, 'fixture', '', json.loads((root / 'examples/records.json').read_text()))
    page.reload()
    page.wait_for_selector('.record')
    select_run(page, ta)
    open_review(page)
    page.wait_for_function("() => document.querySelector('[name=stage]')?.value === 'title_abstract'")
    page.locator('#focusToggle').click()
    assert page.locator('.abstract').is_visible()
    assert page.locator('iframe').count() == 0
    assert page.locator('[name=rationale]').input_value() == ''
    page.screenshot(path=str(tmp / 'title-abstract-focus.png'), full_page=True)
    # The review queue collapses into the toolbar, stays collapsed after a reload and coexists with focus mode.
    page.locator('#focusToggle').click()
    toggle = page.locator('#sidebarToggle')
    assert page.locator('.queue').is_visible() and toggle.get_attribute('aria-pressed') == 'false'
    paper_left = page.locator('#paper').bounding_box()['x']
    toggle.click()
    assert not page.locator('.queue').is_visible()
    assert toggle.get_attribute('aria-pressed') == 'true'
    assert toggle.get_attribute('aria-label') == 'Mostrar barra lateral'
    assert page.locator('#paper').bounding_box()['x'] < paper_left
    page.reload()
    page.wait_for_selector('.record', state='attached')
    assert not page.locator('.queue').is_visible()
    assert page.locator('#sidebarToggle').get_attribute('aria-pressed') == 'true'
    page.locator('#focusToggle').click()
    assert not page.locator('.appbar').is_visible() and not page.locator('#sidebarToggle').is_visible()
    page.keyboard.press('Escape')
    assert page.locator('.appbar').is_visible() and not page.locator('.queue').is_visible()
    page.locator('#sidebarToggle').click()
    assert page.locator('.queue').is_visible()
    page.locator('#queueClose').click()
    assert not page.locator('.queue').is_visible()
    page.locator('#sidebarToggle').click()
    page.reload()
    page.wait_for_selector('.record')
    assert page.locator('#sidebarToggle').get_attribute('aria-label') == 'Ocultar barra lateral'
    assert not errors, errors
    browser.close()
srv.shutdown()
print(f'FOCUS UI PASS; screenshots: {tmp}')
