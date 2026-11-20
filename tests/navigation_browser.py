"""Task navigation, guided setup and review continuity using disposable data."""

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
with tempfile.TemporaryDirectory(prefix='crivo-navigation-') as tmp:
    store = Store(Path(tmp) / 'review.sqlite')
    config = json.loads((root / 'examples/protocol.json').read_text())
    config['custom'] = {'preserved': True}
    run = store.create_run('Navigation fixture', config)['id']
    store.import_records(run, 'fixture', '', json.loads((root / 'examples/records.json').read_text()))
    records = store.records(run)
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM') or None, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1440, 'height': 1000}, locale='en-US')
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('requestfailed', lambda request: errors.append(request.url))
            page.on('response', lambda response: errors.append(str(response.status)) if response.status >= 400 else None)
            base = f'http://127.0.0.1:{server.server_port}'
            page.goto(base)
            page.locator('#overview:not(.hidden)').wait_for()
            assert page.locator('#appMenu > button').all_text_contents()[0] == 'Home'
            assert page.locator('#appMenu > button').count() == 4
            page.locator('#nextAction').click()
            page.locator('#screen:not(.hidden)').wait_for()
            page.locator('#nextPaper').click()
            chosen = page.evaluate('selected')
            page.locator('#appMenu [data-view=explorer]').click()
            page.locator('#sectionNav [data-view=search]').click()
            page.get_by_role('button', name='Import file', exact=True).click()
            page.locator('#import:not(.hidden)').wait_for()
            page.locator('#appMenu [data-view=screen]').click()
            assert page.evaluate('selected') == chosen
            page.locator('#statusFilter').select_option('pending', force=True)
            page.locator('#appMenu [data-view=overview]').click()
            page.reload()
            page.locator('#appMenu [data-view=screen]').click()
            assert page.evaluate('selected') == chosen
            assert page.locator('#statusFilter').input_value() == 'pending'
            assert not page.locator('[name=exclusion_code]').is_visible()
            page.locator('[name=decision]').select_option('excluir')
            assert page.locator('[name=exclusion_code]').is_visible()
            page.locator('[name=decision]').select_option('incerto')
            page.locator('[name=rationale]').fill('Needs more evidence; keep uncertain.')
            page.locator('#annotationForm [name=advance]').click()
            page.wait_for_function('!saving && !dirty')
            saved = next(r for r in store.records(run) if r['id'] == chosen)
            assert saved['annotations'][-1]['data']['decision'] == 'incerto'
            assert len(saved['annotations']) == 1
            page.locator('#appMenu [data-view=overview]').click()
            page.locator('#sectionNav [data-view=protocol]').click()
            page.locator('#forkRun').click()
            page.locator('#runForm [name=name]').fill('Guided revision')
            page.locator('[data-field=question]').fill('A revised question?')
            assert not page.locator('#createRunButton').is_visible()
            page.locator('#setupNext').click()
            page.locator('#protocolCriteria').wait_for()
            page.locator('#setupNext').click()
            terms = '  "exact terms" AND context  '
            page.locator('#protocolQueries [data-query] > summary').first.click()
            page.locator('#protocolQueries [data-field=query]').first.fill(terms)
            page.locator('#setupNext').click()
            page.locator('#setupConfirmation').wait_for()
            page.screenshot(path='/tmp/crivo-setup-confirmation.png', full_page=True)
            assert len(store.runs()) == 1
            page.locator('#setupBack').click()
            assert page.locator('#protocolQueries [data-field=query]').first.input_value() == terms
            page.locator('#setupNext').click()
            page.locator('#createRunButton').click()
            page.locator('#inlineProtocolEditor').wait_for(state='hidden')
            revised = next(r for r in store.runs() if r['id'] != run)
            assert revised['project_id'] == store.run(run)['project_id']
            assert revised['parent_run_id'] == run
            assert len(store.projects()) == 1
            assert page.locator('#projects option').count() == 1
            assert page.locator('#runs option').count() == 2
            assert revised['snapshot']['custom'] == {'preserved': True}
            assert revised['snapshot']['queries'][0]['query'] == terms
            assert store.run(run)['snapshot']['question'] == config['question']
            assert len(next(r for r in store.records(run) if r['id'] == chosen)['annotations']) == 1
            # Screenshot each main destination at desktop, tablet and mobile widths.
            for width in (1440, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                for section in ('overview', 'explorer', 'screen', 'results'):
                    page.goto(f'{base}/runs/{run}/{section}')
                    page.locator(f'#{section}:not(.hidden)').wait_for()
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, section)
                    page.screenshot(path=f'/tmp/crivo-{section}-{width}.png', full_page=True)
            page.locator('#menuToggle').click()
            page.get_by_role('button', name='Português', exact=True).click()
            page.locator('#menuToggle').click()
            assert page.locator('#appMenu [data-view=overview]').inner_text() == 'Início'
            assert page.locator('#appMenu [data-view=results]').inner_text() == 'Síntese'
            assert not errors, errors
            browser.close()
        print('PASS: navigation, resume, uncertain save, guided revision, frozen history, bilingual and responsive layouts')
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
