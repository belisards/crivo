"""Invite-only accounts for a shared private workspace; no public registration."""
import hashlib
import hmac
import re
import secrets
import time
from http.cookies import SimpleCookie

class AccessDenied(ValueError):
    pass

def token_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()

def password_hash(password, salt):
    if not isinstance(password, str) or not 12 <= len(password) <= 1024:
        raise ValueError('Password must contain 12–1024 characters')
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=32768, r=8, p=1, maxmem=67108864).hex()

class Accounts:
    def __init__(self, store):
        self.store = store
        with store.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt TEXT NOT NULL, password TEXT NOT NULL, role TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS invites(hash TEXT PRIMARY KEY, label TEXT NOT NULL, role TEXT NOT NULL, expires REAL NOT NULL, used INTEGER NOT NULL DEFAULT 0, creator TEXT);
            CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS attempts(bucket TEXT PRIMARY KEY, count INTEGER NOT NULL, resets REAL NOT NULL);
            ''')

    def invite(self, label, role='reviewer', creator=None, hours=72):
        if role not in ('admin', 'reviewer') or not isinstance(label, str) or not label.strip():
            raise ValueError('Invite requires a label and valid role')
        raw=secrets.token_urlsafe(32)
        with self.store.connect() as db:
            db.execute('INSERT INTO invites VALUES(?,?,?,?,0,?)', (token_hash(raw), label.strip(), role, time.time()+hours*3600, creator))
        return raw

    def bootstrap(self):
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM users WHERE role="admin" AND active=1').fetchone() or db.execute('SELECT 1 FROM invites WHERE role="admin" AND used=0 AND expires>?',(time.time(),)).fetchone():
                raise ValueError('An administrator or active administrator invitation already exists')
            raw=secrets.token_urlsafe(32)
            db.execute('INSERT INTO invites VALUES(?,?,?,?,0,NULL)',(token_hash(raw),'Workspace owner','admin',time.time()+86400))
        return raw

    def throttle(self, address):
        key=token_hash(address)
        now=time.time()
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM attempts WHERE bucket=?',(key,)).fetchone()
            if row and row['resets']>now and row['count']>=15:
                raise AccessDenied('Too many attempts. Try again in 15 minutes.')
            if not row or row['resets']<=now:
                db.execute('INSERT OR REPLACE INTO attempts VALUES(?,1,?)',(key,now+900))
            else:
                db.execute('UPDATE attempts SET count=count+1 WHERE bucket=?',(key,))
            db.execute('DELETE FROM attempts WHERE resets<?',(now-900,))

    def accept(self, token, username, password):
        if not isinstance(username,str) or not re.fullmatch(r'[a-zA-Z0-9_.-]{3,64}',username):
            raise ValueError('Username must use 3–64 letters, numbers, dots, hyphens or underscores')
        if not isinstance(token,str): raise ValueError('Invalid invitation')
        salt=secrets.token_hex(16)
        hashed=password_hash(password,salt)
        uid=secrets.token_hex(16)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            invite=db.execute('SELECT * FROM invites WHERE hash=? AND used=0 AND expires>?',(token_hash(token),time.time())).fetchone()
            if not invite: raise AccessDenied('Invitation is invalid, expired or already used')
            db.execute('INSERT INTO users VALUES(?,?,?,?,?,1)',(uid,username.lower(),salt,hashed,invite['role']))
            db.execute('UPDATE invites SET used=1 WHERE hash=?',(token_hash(token),))
        return self.session(uid)

    def login(self, username, password):
        if not isinstance(username,str): raise AccessDenied('Invalid username or password')
        with self.store.connect() as db:
            row=db.execute('SELECT * FROM users WHERE username=? AND active=1',(username.lower(),)).fetchone()
        # Perform the same KDF for unknown users to reduce username timing leakage.
        try: hashed=password_hash(password, row['salt'] if row else '00'*16)
        except ValueError: raise AccessDenied('Invalid username or password') from None
        if not row or not hmac.compare_digest(hashed,row['password']):
            raise AccessDenied('Invalid username or password')
        return self.session(row['id'])

    def session(self, uid):
        raw=secrets.token_urlsafe(32)
        with self.store.connect() as db:
            db.execute('DELETE FROM sessions WHERE expires<?',(time.time(),))
            db.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(raw),uid,time.time()+43200))
        return raw

    def raw_cookie(self, headers):
        try:
            cookie=SimpleCookie();cookie.load(headers.get('Cookie',''))
            return cookie['colmeia_session'].value if 'colmeia_session' in cookie else ''
        except Exception: return ''

    def user(self, headers):
        raw=self.raw_cookie(headers)
        if not raw: return None
        with self.store.connect() as db:
            row=db.execute('SELECT u.id,u.username,u.role FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.hash=? AND s.expires>? AND u.active=1',(token_hash(raw),time.time())).fetchone()
        return dict(row) if row else None

    def logout(self, headers):
        with self.store.connect() as db:
            db.execute('DELETE FROM sessions WHERE hash=?',(token_hash(self.raw_cookie(headers)),))

    def members(self):
        with self.store.connect() as db:
            return {'users':[dict(r) for r in db.execute('SELECT id,username,role,active FROM users')], 'invites':[dict(r) for r in db.execute('SELECT hash AS id,label,role,expires,used FROM invites ORDER BY expires DESC')]}

    def revoke(self, kind, identity, actor):
        with self.store.connect() as db:
            if kind=='invite': db.execute('UPDATE invites SET used=1 WHERE hash=?',(identity,))
            elif kind=='user':
                if identity==actor: raise ValueError('Cannot revoke your own account')
                db.execute('UPDATE users SET active=0 WHERE id=?',(identity,))
                db.execute('DELETE FROM sessions WHERE user_id=?',(identity,))
            else: raise ValueError('Invalid revocation type')
        return {'revoked':True}
