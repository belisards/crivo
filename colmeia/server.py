"""Local or invite-only HTTP adapter; public landing and private application."""
import json
import mimetypes
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from .accounts import Accounts, AccessDenied

STATIC = Path(__file__).parent / 'static'

def handler(store, auth=None, accounts=None, public_url=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            # Do not log paths, queries, cookies or invitation material.
            pass

        def reply(self, code, data, content_type='application/json', headers=None):
            body = json.dumps(data, ensure_ascii=False).encode() if content_type == 'application/json' else data
            self.send_response(code)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            for k,v in (headers or {}).items(): self.send_header(k,v)
            self.end_headers()
            self.wfile.write(body)

        def cookie(self, token):
            return 'colmeia_session='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age='+('43200' if token else '0')+('; Secure' if public_url and public_url.startswith('https:') else '')

        def static(self, filename):
            f=STATIC/filename
            return self.reply(200,f.read_bytes(),mimetypes.guess_type(f.name)[0]+'; charset=utf-8')

        def dispatch(self):
            local={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
            allowed={urlparse(public_url).netloc} if public_url else local
            if self.headers.get('Host') not in allowed:
                return self.reply(403, {'error':'Invalid host'})
            path=urlparse(self.path).path
            parts=path.strip('/').split('/')
            user=accounts.user(self.headers) if accounts else None
            try:
                if self.command=='GET':
                    public={'/':'landing.html','/landing.css':'landing.css','/landing.js':'landing.js','/i18n.js':'i18n.js','/login':'login.html','/auth.js':'auth.js','/auth.css':'auth.css','/logo.svg':'logo.svg'}
                    if path in public: return self.static(public[path])
                    if path=='/health': return self.reply(200,{'status':'ok'})
                    if path=='/api/session': return self.reply(200,{'private':bool(accounts),'user':user})
                if accounts and not user and path not in ('/api/login','/api/accept'):
                    if path=='/app': return self.reply(303,b'','text/plain',{'Location':'/login'})
                    return self.reply(401,{'error':'Sign in required'})
                if auth and not auth(dict(self.headers)):
                    return self.reply(401,{'error':'Authentication required'})
                if self.command=='GET':
                    if path in ('/app','/app/'): return self.static('index.html')
                    if path in ('/app.js','/style.css'): return self.static(path[1:])
                    if path=='/api/methods': return self.reply(200,list(store.registry.methods.values()))
                    if path=='/api/runs': return self.reply(200,store.runs())
                    if path=='/api/admin':
                        if not user or user['role']!='admin': raise AccessDenied('Administrator access required')
                        return self.reply(200,accounts.members())
                    if len(parts)==4 and parts[:2]==['api','runs']:
                        rid,operation=parts[2:]
                        if operation=='records': return self.reply(200,store.records(rid))
                        if operation=='export': return self.reply(200,store.export(rid))
                        if operation=='dedupe': return self.reply(200,store.deduplicate(rid))
                elif self.command=='POST':
                    origins={public_url.rstrip('/')} if public_url else {f'http://{h}' for h in local}
                    if self.headers.get('Origin') and self.headers['Origin'] not in origins:
                        return self.reply(403,{'error':'Cross-origin request rejected'})
                    if self.headers.get('Content-Type','').split(';')[0]!='application/json':
                        return self.reply(415,{'error':'Use application/json'})
                    size=int(self.headers.get('Content-Length',0))
                    if not 0<size<=10_000_000: return self.reply(413,{'error':'JSON body required; maximum 10 MB'})
                    data=json.loads(self.rfile.read(size))
                    if not isinstance(data,dict): raise ValueError('Body must be an object')
                    if accounts and path in ('/api/login','/api/accept'):
                        # In production this port is reachable only through the trusted proxy network.
                        address=self.headers.get('X-Forwarded-For',self.client_address[0]).split(',')[0].strip() if public_url else self.client_address[0]
                        accounts.throttle(address)
                        if path=='/api/login': token=accounts.login(data.get('username'),data.get('password'))
                        else: token=accounts.accept(data.get('token'),data.get('username'),data.get('password'))
                        return self.reply(200,{'ok':True},headers={'Set-Cookie':self.cookie(token)})
                    if path=='/api/logout' and accounts:
                        accounts.logout(self.headers)
                        return self.reply(200,{'ok':True},headers={'Set-Cookie':self.cookie('')})
                    if path in ('/api/invite','/api/revoke'):
                        if not user or user['role']!='admin': raise AccessDenied('Administrator access required')
                        if path=='/api/revoke': return self.reply(200,accounts.revoke(data['kind'],data['id'],user['id']))
                        token=accounts.invite(data['label'],creator=user['id'])
                        return self.reply(201,{'url':(public_url or f'http://{self.headers["Host"]}')+'/login#invite='+token})
                    if path=='/api/runs': return self.reply(201,store.create_run(data['name'],data['config']))
                    if len(parts)==4 and parts[:2]==['api','runs']:
                        rid,operation=parts[2:]
                        if operation=='import': return self.reply(201,store.import_records(rid,data['source'],data.get('query',''),data['records']))
                        if operation=='dedupe': return self.reply(200,store.deduplicate(rid,True))
                        if operation=='restore': return self.reply(200,store.restore(rid,data['record_id']))
                        if operation=='annotate':
                            annotation=data['annotation']
                            if user: annotation={**annotation,'reviewer':user['username'],'authenticated_user_id':user['id']}
                            return self.reply(201,store.annotate(rid,data['record_id'],annotation))
                        if operation=='search': return self.reply(201,store.search(rid,data['provider'],data['query_name']))
                return self.reply(404,{'error':'Not found'})
            except AccessDenied as exc: return self.reply(403,{'error':str(exc)})
            except (ValueError,KeyError,TypeError,sqlite3.IntegrityError) as exc:
                return self.reply(400,{'error':str(exc)})
        do_GET=dispatch
        do_POST=dispatch

    return Handler

def serve(store, port=8765, auth_provider=None, host='127.0.0.1', private=False, public_url=None):
    auth=None
    if auth_provider:
        if auth_provider not in store.registry.auth: raise ValueError('Unknown authentication provider')
        auth=store.registry.auth[auth_provider]
    if host!='127.0.0.1' and not (private and public_url and public_url.startswith('https://')):
        raise ValueError('External binding requires invite-only mode and an HTTPS public URL')
    server=ThreadingHTTPServer((host,port),handler(store,auth,Accounts(store) if private else None,public_url))
    print(f'Colmeia ready on {host}:{server.server_port}',flush=True)
    server.serve_forever()
