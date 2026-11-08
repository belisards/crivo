import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from colmeia.accounts import Accounts, AccessDenied, token_hash
from colmeia.core import Store
from colmeia.plugins import Registry
from colmeia.server import handler

class PrivateWorkspace(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=Store(Path(self.tmp.name)/'private.sqlite',Registry())
        self.accounts=Accounts(self.store)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),handler(self.store,accounts=self.accounts,public_url='https://colmeia.example'))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.tmp.cleanup()
    def request(self,path,body=None,cookie=None,origin='https://colmeia.example'):
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port)
        headers={'Host':'colmeia.example'}
        if body is not None: headers.update({'Content-Type':'application/json','Origin':origin})
        if cookie: headers['Cookie']=cookie
        conn.request('POST' if body is not None else 'GET',path,json.dumps(body) if body is not None else None,headers)
        response=conn.getresponse();result=(response.status,dict(response.getheaders()),response.read());conn.close();return result
    def owner(self):
        token=self.accounts.bootstrap()
        status,headers,_=self.request('/api/accept',{'token':token,'username':'owner','password':'a long test passphrase'})
        self.assertEqual(status,200)
        self.assertIn('Secure',headers['Set-Cookie']);self.assertIn('HttpOnly',headers['Set-Cookie']);self.assertIn('SameSite=Strict',headers['Set-Cookie'])
        return headers['Set-Cookie'].split(';')[0]
    def test_public_landing_private_routes(self):
        self.assertEqual(self.request('/')[0],200)
        self.assertEqual(self.request('/login')[0],200)
        self.assertEqual(self.request('/app')[0],303)
        for path in ['/api/runs','/api/methods','/app.js','/api/runs/unknown/export','/api/admin']:
            self.assertEqual(self.request(path)[0],401)
        self.assertEqual(self.request('/api/register',{})[0],401)
    def test_invites_roles_attribution_revocation_and_logout(self):
        owner=self.owner()
        self.assertEqual(self.request('/api/runs',cookie=owner)[0],200)
        with self.assertRaises(ValueError): self.accounts.bootstrap()
        status,_,body=self.request('/api/invite',{'label':'Reviewer'},owner)
        self.assertEqual(status,201)
        token=json.loads(body)['url'].split('=')[1]
        status,headers,_=self.request('/api/accept',{'token':token,'username':'reviewer','password':'reviewer test passphrase'})
        self.assertEqual(status,200);reviewer=headers['Set-Cookie'].split(';')[0]
        self.assertEqual(self.request('/api/accept',{'token':token,'username':'again','password':'another test passphrase'})[0],403)
        self.assertEqual(self.request('/api/invite',{'label':'Denied'},reviewer)[0],403)
        config={'version':'1','question':'Question','criteria':{'evidence':'empirical'},'queries':[]}
        rid=json.loads(self.request('/api/runs',{'name':'private','config':config},reviewer)[2])['id']
        self.request(f'/api/runs/{rid}/import',{'source':'test','records':[{'title':'A study'}]},reviewer)
        record=self.store.records(rid)[0]
        annotation={'stage':'title_abstract','decision':'incerto','reviewer':'forged owner','rationale':'Review needed'}
        status,_,body=self.request(f'/api/runs/{rid}/annotate',{'record_id':record['id'],'annotation':annotation},reviewer)
        self.assertEqual(status,201);self.assertEqual(json.loads(body)['reviewer'],'reviewer')
        self.assertEqual(self.request('/api/runs',{'name':'csrf','config':config},owner,origin='https://evil.test')[0],403)
        member=self.accounts.user({'Cookie':reviewer})
        self.assertEqual(self.request('/api/revoke',{'kind':'user','id':member['id']},owner)[0],200)
        self.assertEqual(self.request('/api/runs',cookie=reviewer)[0],401)
        self.request('/api/logout',{},owner)
        self.assertEqual(self.request('/api/runs',cookie=owner)[0],401)
    def test_expired_invite_password_and_throttle(self):
        token=self.accounts.invite('Expired',hours=-1)
        with self.assertRaises(AccessDenied): self.accounts.accept(token,'person','long test passphrase')
        token=self.accounts.invite('Weak password')
        with self.assertRaises(ValueError): self.accounts.accept(token,'person','short')
        for i in range(15): self.accounts.throttle('test-ip')
        with self.assertRaises(AccessDenied): self.accounts.throttle('test-ip')
    def test_login_and_hashed_storage(self):
        owner=self.owner()
        status,headers,_=self.request('/api/login',{'username':'owner','password':'a long test passphrase'})
        self.assertEqual(status,200)
        self.assertEqual(self.request('/api/login',{'username':'owner','password':'wrong long password'})[0],403)
        with self.store.connect() as db:
            row=db.execute('SELECT * FROM users').fetchone()
            self.assertNotEqual(row['password'],'a long test passphrase')
            token=owner.split('=',1)[1]
            self.assertEqual(db.execute('SELECT count(*) FROM sessions WHERE hash=?',(token,)).fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM sessions WHERE hash=?',(token_hash(token),)).fetchone()[0],1)
