"""Optional private-account and bilingual UI journeys in a disposable workspace."""
import os
from pathlib import Path
import tempfile
import threading
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
from colmeia.core import Store
from colmeia.plugins import Registry
from colmeia.accounts import Accounts
from colmeia.server import handler

with tempfile.TemporaryDirectory() as temp:
    store=Store(Path(temp)/'db.sqlite',Registry());accounts=Accounts(store)
    server=ThreadingHTTPServer(('127.0.0.1',0),handler(store,accounts=accounts))
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'),headless=True,args=['--no-sandbox'])
            page=browser.new_page(viewport={'width':1440,'height':1000},locale='en-US')
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(base+'/')
            for width in (1440,768,390):
                page.set_viewport_size({'width':width,'height':1000})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
                page.screenshot(path=f'/tmp/colmeia-home-en-{width}.png',full_page=True)
            page.get_by_role('button',name='Português',exact=True).click()
            page.get_by_role('heading',name='Boa pesquisa. Evidências conectadas.').wait_for()
            for width in (1440,768,390):
                page.set_viewport_size({'width':width,'height':1000})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),width
                page.screenshot(path=f'/tmp/colmeia-home-pt-{width}.png',full_page=True)
            page.goto(base+'/app');page.wait_for_url('**/login')
            page.get_by_role('heading',name='Boas-vindas.').wait_for()
            page.get_by_role('button',name='English',exact=True).click()
            token=accounts.bootstrap()
            page.goto(base+'/login#invite='+token)
            page.get_by_role('heading',name='You’re invited.').wait_for()
            page.locator('[name=username]').fill('owner')
            page.locator('[name=password]').fill('a test-only long passphrase')
            page.get_by_role('button',name='Create account',exact=True).click()
            page.wait_for_url('**/app')
            page.get_by_role('button',name='People & invitations',exact=True).click()
            page.locator('#inviteForm input').fill('Test collaborator')
            page.get_by_role('button',name='Create invitation',exact=True).click()
            link=page.locator('#inviteLink input');link.wait_for();invite=link.input_value()
            guest=browser.new_page(locale='en-US')
            guest.goto(invite)
            guest.locator('[name=username]').fill('collaborator')
            guest.locator('[name=password]').fill('a different test passphrase')
            guest.get_by_role('button',name='Create account',exact=True).click()
            guest.wait_for_url('**/app')
            assert guest.get_by_role('button',name='People & invitations',exact=True).is_hidden()
            guest.get_by_role('button',name='Sign out',exact=True).click()
            guest.wait_for_url('**/login')
            guest.goto(base+'/app');guest.wait_for_url('**/login')
            page.get_by_role('button',name='Português',exact=True).click()
            page.get_by_role('heading',name='Pessoas e convites',exact=True).wait_for()
            page.screenshot(path='/tmp/colmeia-private-pt.png',full_page=True)
            assert not errors,errors
            browser.close()
        print('PASS: bilingual landing at three sizes, invitation signup, admin invite UI, reviewer restrictions, logout and route protection')
    finally: server.shutdown();server.server_close();thread.join()
