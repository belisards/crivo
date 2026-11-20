"""Suggestions tab: swipe, buttons and keys resolve agent change suggestions; stale cards cannot be accepted."""

import json
import os
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from browser_helpers import navigate
from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

root = Path(__file__).resolve().parents[1]
tmp = Path(tempfile.mkdtemp(prefix='crivo-swipe-'))
store = Store(tmp / 'review.sqlite')
cfg = json.loads((root / 'examples/protocol.json').read_text())
run = store.create_run('Swipe · title/abstract', cfg)['id']
store.import_records(run, 'fixture', '', json.loads((root / 'examples/records.json').read_text())[:4])
ids = [r['id'] for r in store.records(run)]
first = {}
for rid in ids:
    human = {'stage': 'title_abstract', 'decision': 'avancar', 'reviewer': 'Fixture', 'rationale': 'Fits', 'expected_previous': None}
    first[rid] = store.annotate(run, rid, human)['id']
agent = {'kind': 'change', 'target': 'annotation', 'stage': 'title_abstract', 'reviewer': 'agent-test', 'actor_type': 'agent'}
store.suggest(run, ids[0], {**agent, 'changes': {'decision': 'contexto'}, 'rationale': 'A review.', 'confidence': 'high'})
store.suggest(run, ids[1], {**agent, 'changes': {'decision': 'excluir', 'exclusion_code': 'E03'}, 'rationale': 'Lab', 'quote': 'In a lab'})
store.suggest(run, ids[2], {**agent, 'changes': {'checks': {'evidence': 'fails'}}, 'rationale': 'No data'})
store.suggest(run, ids[3], {**agent, 'changes': {'decision': 'incerto'}, 'rationale': 'Unclear'})
store.annotate(run, ids[3], {**human, 'decision': 'contexto', 'expected_previous': first[ids[3]]})

srv = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{srv.server_port}'
errors = []


def latest(i):
    return store.records(run)[i]['annotations'][-1]['data']


def waiting(page, n):
    page.wait_for_function(f"() => document.getElementById('suggestionCount').textContent === '{n or ''}'")


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'), args=['--no-sandbox'])
    page = browser.new_page(viewport={'width': 1280, 'height': 900}, locale='en-US')
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(f'{base}/runs/{run}/overview')
    waiting(page, 4)
    navigate(page, 'suggestions')
    page.wait_for_url(f'**/runs/{run}/suggestions')
    card = page.locator('#swipeCard')
    assert 'contexto' in card.text_content() and '1 of 4 waiting' in page.locator('#suggestionPosition').inner_text()
    page.screenshot(path=str(tmp / 'swipe-desktop.png'))

    box = card.bounding_box()
    x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 80, y, steps=5)
    assert card.get_attribute('data-lean') == 'accept'
    page.mouse.move(x + 200, y, steps=5)
    page.mouse.up()
    waiting(page, 3)
    assert latest(0)['decision'] == 'contexto' and latest(0)['actor_type'] == 'human'
    assert latest(0)['reviewer'] == 'Local reviewer'

    assert 'E03' in page.locator('#swipeCard').text_content()
    page.keyboard.press('ArrowDown')
    page.wait_for_function("() => document.getElementById('swipeCard').textContent.includes('evidence')")
    page.keyboard.press('ArrowLeft')
    waiting(page, 2)
    assert latest(2).get('checks', {}) == {}

    page.wait_for_function("() => document.querySelector('.swipe-stale')")
    assert page.locator('#swipeAccept').is_disabled()
    page.keyboard.press('ArrowRight')
    assert latest(3)['decision'] == 'contexto'
    page.locator('#swipeReject').click()
    waiting(page, 1)

    page.locator('#swipeNote').fill('Checked the methods')
    page.locator('#swipeAccept').click()
    waiting(page, 0)
    assert latest(1)['decision'] == 'excluir' and latest(1)['exclusion_code'] == 'E03' and latest(1)['quote'] == 'In a lab'
    assert 'Checked the methods' in latest(1)['rationale']
    page.get_by_text('No suggestions waiting.').wait_for()
    assert '2 accepted · 2 rejected' in page.locator('#swipeHistory').text_content()

    store.suggest(run, ids[2], {**agent, 'changes': {'decision': 'incerto'}, 'rationale': 'Recheck'})
    page.reload()
    waiting(page, 1)
    page.get_by_role('button', name='Português', exact=True).click()
    page.get_by_text('1 de 1 pendentes').wait_for()
    page.set_viewport_size({'width': 390, 'height': 844})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.screenshot(path=str(tmp / 'swipe-phone-pt.png'), full_page=True)
    context_run = store.create_run('Context suggestions', {**cfg, 'method': 'scoping_video', 'active_stage': 'full_text'})['id']
    store.import_records(context_run, 'fixture', '', [{'title': 'Literature review for context'}])
    context_id = store.records(context_run)[0]['id']
    baseline = store.review_eligibility(
        context_run,
        context_id,
        {
            'decision': 'exclude',
            'exclusion_code': 'E06',
            'location': 'Methods',
            'rationale': 'Review only',
            'reviewer': 'Fixture',
            'expected_previous': None,
        },
    )
    store.suggest(
        context_run,
        context_id,
        {
            **agent,
            'target': 'eligibility',
            'expected_previous': baseline['id'],
            'changes': {'decision': 'context', 'exclusion_code': '', 'tags': ['literature_review']},
            'rationale': 'Keep this review for background.',
        },
    )
    page.evaluate("localStorage.setItem('crivo-language', 'en')")
    page.goto(f'{base}/runs/{context_run}/suggestions')
    waiting(page, 1)
    page.wait_for_function("() => document.getElementById('swipeCard').textContent.includes('Literature review')")
    assert 'Context' in page.locator('#swipeCard').text_content()
    assert 'Article tags' in page.locator('#swipeCard').text_content()
    assert store.records(context_run)[0]['eligibility'][-1]['data']['decision'] == 'exclude'
    page.locator('#swipeAccept').click()
    waiting(page, 0)
    accepted = store.records(context_run)[0]['eligibility'][-1]['data']
    assert accepted['decision'] == 'context' and accepted['tags'] == ['literature_review']
    assert not errors, errors
    browser.close()
print('SWIPE UI PASS; screenshots:', tmp)
