"""Exercise delayed startup, failure recovery and responsive navigation with disposable data."""

import os
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

from crivo.core import Store
from crivo.server import handler

with tempfile.TemporaryDirectory() as temp:
    store = Store(Path(temp) / 'review.sqlite')
    run = store.create_run(
        'Loading fixture', {'version': '1', 'question': 'How does loading behave?', 'criteria': {'topic': 'Loading'}, 'queries': []}
    )['id']
    store.import_records(run, 'fixture', '', [{'title': f'Paper {i}', 'abstract': 'Synthetic abstract.'} for i in range(100)])
    server = ThreadingHTTPServer(('127.0.0.1', 0), handler(store))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(os.environ.get('NEKO_CDP', 'http://127.0.0.1:9222'))
            context = browser.new_context(viewport={'width': 1440, 'height': 1000})
            page = context.new_page()
            errors, pending, requests = [], [], []
            mode = ['slow']

            def forward(route):
                url = route.request.url
                if '/api/workspace' in url and mode[0] == 'slow':
                    pending.append(route)
                    return
                if '/api/workspace' in url and mode[0] == 'error':
                    route.fulfill(status=503, content_type='application/json', body='{"error":"Temporarily unavailable"}')
                    return
                with urllib.request.urlopen(url) as response:
                    route.fulfill(status=response.status, headers=dict(response.headers), body=response.read())

            page.on('request', lambda request: requests.append(request.url) if '/api/' in request.url else None)
            page.route(base + '/**', forward)
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(base + f'/runs/{run}/explorer', wait_until='domcontentloaded')
            page.wait_for_function("() => document.body.dataset.loading === 'true'")
            for width in (1440, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                assert page.locator('#startup').is_visible()
                assert not page.locator('.appbar').is_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.screenshot(path=f'/tmp/crivo-loading-{width}.png')
            mode[0] = 'ready'
            for route in pending:
                forward(route)
            page.wait_for_function('() => window.crivoReady === true')
            assert len(requests) == 2, requests
            assert page.locator('#explorer').is_visible()
            assert not page.locator('#startup').is_visible()
            for width in (1440, 768, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
                page.screenshot(path=f'/tmp/crivo-ready-{width}.png')
            page.evaluate("view('protocol')")
            assert 'How does loading behave?' in page.locator('#protocolSummary').inner_text()
            page.evaluate("view('filters')")
            assert page.locator('#filters').is_visible()
            mode[0] = 'error'
            page.reload(wait_until='domcontentloaded')
            page.wait_for_function("() => document.body.dataset.loading === 'error'")
            assert page.locator('#startupMessage').inner_text() == 'Temporarily unavailable'
            assert not page.locator('.appbar').is_visible()
            mode[0] = 'ready'
            page.locator('#startupRetry').click()
            page.wait_for_function('() => window.crivoReady === true')
            assert not errors, errors
            context.close()
            browser.close()
            print('PASS: slow startup, two API requests, responsive layouts, lazy panels, failure and reload recovery')
    finally:
        server.shutdown()
        server.server_close()
