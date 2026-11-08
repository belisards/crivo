"""Transactional domain operations. Snapshots and decisions are append-only."""
import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager
from .plugins import Registry
from .dedupe import classify
from .search import SearchResult

def stamp():
    return datetime.now(timezone.utc).isoformat()

def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)

def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()

DOCUMENT_TYPES = {'.pdf': 'application/pdf', '.xml': 'application/xml', '.html': 'text/html', '.txt': 'text/plain'}
MAX_DOCUMENT = 100_000_000

def required(value, name):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be non-empty text')
    return value.strip()

class Store:
    def __init__(self, path, registry=None):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.registry = registry or Registry().load()
        self.files = Path(path).with_name(Path(path).name + '.documents')
        with self.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, created TEXT NOT NULL, snapshot TEXT NOT NULL, hash TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), data TEXT NOT NULL, fingerprint TEXT NOT NULL, duplicate_of TEXT REFERENCES records(id), duplicate_reason TEXT, UNIQUE(run_id,fingerprint));
            CREATE TABLE IF NOT EXISTS imports(id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), created TEXT NOT NULL, source TEXT NOT NULL, query TEXT NOT NULL, raw TEXT NOT NULL, hash TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS search_details(import_id TEXT PRIMARY KEY REFERENCES imports(id), provenance TEXT NOT NULL, raw_pages TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS provenance(record_id TEXT REFERENCES records(id), import_id TEXT REFERENCES imports(id), position INTEGER, PRIMARY KEY(import_id,position));
            CREATE TABLE IF NOT EXISTS annotations(id TEXT PRIMARY KEY, record_id TEXT NOT NULL REFERENCES records(id), created TEXT NOT NULL, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, record_id TEXT NOT NULL REFERENCES records(id), created TEXT NOT NULL, sha256 TEXT NOT NULL, data TEXT NOT NULL, UNIQUE(record_id,sha256));
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, run_id TEXT REFERENCES runs(id), created TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL);
            ''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    def event(self, db, run, kind, data):
        db.execute('INSERT INTO events(run_id,created,kind,data) VALUES(?,?,?,?)', (run, stamp(), kind, encode(data)))

    def create_run(self, name, config):
        required(name, 'name')
        if not isinstance(config, dict):
            raise ValueError('config must be an object')
        for key in ['version', 'question']:
            required(config.get(key), key)
        if not isinstance(config.get('criteria'), dict) or not config['criteria']:
            raise ValueError('criteria must be a non-empty object')
        if not isinstance(config.get('queries'), list):
            raise ValueError('queries must be a list')
        query_names = set()
        for q in config['queries']:
            if not isinstance(q, dict):
                raise ValueError('Each query must be an object')
            if q.get('name') in query_names:
                raise ValueError('Query names must be unique within a run')
            query_names.add(q.get('name'))
            for key in ['name', 'source', 'query']:
                required(q.get(key), f'query.{key}')
        method = self.registry.method(config.get('method', 'scoping'))
        if 'active_stage' in config and config['active_stage'] not in method['stages']:
            raise ValueError('active_stage must be one of the method stages')
        snapshot = json.loads(encode({**config, 'method': method['id'], 'method_snapshot': method}))
        rid = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('INSERT INTO runs VALUES(?,?,?,?,?)', (rid, name.strip(), stamp(), encode(snapshot), digest(snapshot)))
            self.event(db, rid, 'run_created', {'config_hash': digest(snapshot)})
        return self.run(rid)

    def runs(self):
        with self.connect() as db:
            return [self.unpack_run(r) for r in db.execute('SELECT * FROM runs ORDER BY created DESC')]

    def unpack_run(self, row):
        return {**dict(row), 'snapshot': json.loads(row['snapshot'])}

    def run(self, rid):
        with self.connect() as db:
            r = db.execute('SELECT * FROM runs WHERE id=?', (rid,)).fetchone()
            if not r:
                raise ValueError('Run not found')
            return self.unpack_run(r)

    def import_records(self, rid, source, query, records, search_result=None):
        self.run(rid)
        required(source, 'source')
        if not isinstance(query, str) or not isinstance(records, list):
            raise ValueError('query must be text; records must be a list')
        for record in records:
            if not isinstance(record, dict):
                raise ValueError('Each record must be an object')
            required(record.get('title'), 'record.title')
            for key in ('abstract', 'doi', 'authors', 'url'):
                if key in record and not isinstance(record[key], str):
                    raise ValueError(f'record.{key} must be text')
            if 'year' in record and (isinstance(record['year'], bool) or not isinstance(record['year'], (str, int))):
                raise ValueError('record.year must be text or integer')
        iid = uuid.uuid4().hex
        added = 0
        with self.connect() as db:
            db.execute('INSERT INTO imports VALUES(?,?,?,?,?,?,?)', (iid, rid, stamp(), source, query, encode(records), digest(records)))
            if search_result is not None:
                db.execute('INSERT INTO search_details VALUES(?,?,?)', (iid, encode(search_result.provenance), encode(search_result.raw_pages)))
            for index, record in enumerate(records):
                fp = digest(record)
                existing = db.execute('SELECT id FROM records WHERE run_id=? AND fingerprint=?', (rid, fp)).fetchone()
                record_id = existing['id'] if existing else uuid.uuid4().hex
                if not existing:
                    db.execute('INSERT INTO records(id,run_id,data,fingerprint) VALUES(?,?,?,?)', (record_id, rid, encode(record), fp))
                    added += 1
                db.execute('INSERT INTO provenance VALUES(?,?,?)', (record_id, iid, index))
            self.event(db, rid, 'import', {'import_id': iid, 'added': added, 'received': len(records)})
        return {'import_id': iid, 'added': added, 'received': len(records)}

    def records(self, rid):
        self.run(rid)
        with self.connect() as db:
            rows = db.execute('SELECT * FROM records WHERE run_id=? ORDER BY rowid', (rid,)).fetchall()
            result = []
            for r in rows:
                item = {**dict(r), 'data': json.loads(r['data'])}
                item['annotations'] = [{**dict(a), 'data': json.loads(a['data'])} for a in db.execute('SELECT * FROM annotations WHERE record_id=? ORDER BY rowid', (r['id'],))]
                item['documents'] = [{'id': d['id'], 'created': d['created'], 'sha256': d['sha256'], **json.loads(d['data'])} for d in db.execute('SELECT * FROM documents WHERE record_id=? ORDER BY rowid', (r['id'],))]
                item['sources'] = [dict(s) for s in db.execute('SELECT i.id,i.source,i.query,i.created,p.position FROM provenance p JOIN imports i ON p.import_id=i.id WHERE p.record_id=?', (r['id'],))]
                result.append(item)
            return result

    def deduplicate(self, rid, apply=False):
        rows = self.records(rid)
        canonical, matches, candidates = [], [], []
        for r in rows:
            if r['duplicate_of']:
                continue
            match = None
            for c in canonical:
                reason = classify(r['data'], c['data'])
                if reason == 'candidate':
                    candidates.append({'record': r['id'], 'canonical': c['id'], 'reason': reason})
                elif reason:
                    match = {'record': r['id'], 'canonical': c['id'], 'reason': reason}
                    matches.append(match)
                    break
            if not match:
                canonical.append(r)
        if apply:
            with self.connect() as db:
                for m in matches:
                    db.execute('UPDATE records SET duplicate_of=?,duplicate_reason=? WHERE id=?', (m['canonical'], m['reason'], m['record']))
                self.event(db, rid, 'dedupe', {'matches': matches, 'candidates': candidates})
        return {'applied': apply, 'matches': matches, 'candidates': candidates}

    def restore(self, rid, record_id):
        with self.connect() as db:
            r = db.execute('SELECT * FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone()
            if not r:
                raise ValueError('Record not found')
            db.execute('UPDATE records SET duplicate_of=NULL,duplicate_reason=NULL WHERE id=?', (record_id,))
            self.event(db, rid, 'duplicate_restored', {'record_id': record_id})
        return {'restored': record_id}

    def annotate(self, rid, record_id, data):
        method = self.run(rid)['snapshot']['method_snapshot']
        if not isinstance(data, dict):
            raise ValueError('annotation must be an object')
        if data.get('decision') not in method['decisions'] or data.get('stage') not in method['stages']:
            raise ValueError('Invalid decision or stage')
        required(data.get('reviewer'), 'reviewer')
        required(data.get('rationale'), 'rationale')
        if data.get('actor_type', 'human') not in ['human', 'agent']:
            raise ValueError('actor_type must be human or agent')
        if data['decision'] == 'excluir':
            if data.get('exclusion_code') not in method['exclusion_codes']:
                raise ValueError('Exclusion requires an active exclusion code')
            required(data.get('quote'), 'Exclusion evidence quote')
        checks = data.get('checks', {})
        if not isinstance(checks, dict):
            raise ValueError('checks must be an object')
        for key, value in checks.items():
            if key not in method['fields'] or value not in ['meets', 'fails', 'uncertain']:
                raise ValueError('Invalid criterion assessment')
        aid = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone():
                raise ValueError('Record not found in this run')
            latest = db.execute('SELECT id FROM annotations WHERE record_id=? ORDER BY rowid DESC LIMIT 1', (record_id,)).fetchone()
            previous = latest['id'] if latest else None
            if data.get('expected_previous') != previous:
                raise ValueError('Decision changed: reload history before saving')
            saved = {**data, 'actor_type': data.get('actor_type', 'human'), 'supersedes': previous}
            db.execute('INSERT INTO annotations VALUES(?,?,?,?)', (aid, record_id, stamp(), encode(saved)))
            self.event(db, rid, 'annotation', {'annotation_id': aid, 'record_id': record_id})
        return {'id': aid, **saved}

    def attach_document(self, rid, record_id, filename, content, source, note=''):
        self.run(rid)
        required(source, 'source')
        name = Path(required(filename, 'filename')).name
        media_type = DOCUMENT_TYPES.get(Path(name).suffix.lower())
        if not media_type:
            raise ValueError('Full text must be PDF, XML, HTML or plain text')
        if not isinstance(content, bytes) or not 0 < len(content) <= MAX_DOCUMENT:
            raise ValueError('Full text must be a non-empty file of at most 100 MB')
        if media_type == 'application/pdf' and not content.startswith(b'%PDF-'):
            raise ValueError('File is not a PDF')
        if not isinstance(note, str):
            raise ValueError('note must be text')
        sha = hashlib.sha256(content).hexdigest()
        target = self.files / sha
        if not target.exists():
            self.files.mkdir(parents=True, exist_ok=True)
            partial = target.with_suffix('.partial')
            partial.write_bytes(content)
            partial.replace(target)
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone():
                raise ValueError('Record not found in this run')
            existing = db.execute('SELECT * FROM documents WHERE record_id=? AND sha256=?', (record_id, sha)).fetchone()
            if existing:
                return {'id': existing['id'], 'created': existing['created'], 'sha256': sha, **json.loads(existing['data']), 'existing': True}
            did = uuid.uuid4().hex
            data = {'filename': name, 'media_type': media_type, 'size': len(content), 'source': source.strip(), 'note': note}
            db.execute('INSERT INTO documents VALUES(?,?,?,?,?)', (did, record_id, stamp(), sha, encode(data)))
            self.event(db, rid, 'document_attached', {'document_id': did, 'record_id': record_id, 'sha256': sha})
        return {'id': did, 'sha256': sha, **data}

    def document(self, rid, document_id):
        with self.connect() as db:
            d = db.execute('SELECT d.* FROM documents d JOIN records r ON d.record_id=r.id WHERE d.id=? AND r.run_id=?', (document_id, rid)).fetchone()
        if not d:
            raise ValueError('Document not found')
        content = (self.files / d['sha256']).read_bytes()
        if hashlib.sha256(content).hexdigest() != d['sha256']:
            raise ValueError('Stored document does not match its hash')
        return {'id': d['id'], 'record_id': d['record_id'], 'sha256': d['sha256'], **json.loads(d['data'])}, content

    def export(self, rid):
        with self.connect() as db:
            imports = [{**dict(i), 'raw': json.loads(i['raw'])} for i in db.execute('SELECT * FROM imports WHERE run_id=?', (rid,))]
            for item in imports:
                details = db.execute('SELECT provenance,raw_pages FROM search_details WHERE import_id=?', (item['id'],)).fetchone()
                if details:
                    item['search'] = json.loads(details['provenance'])
                    item['raw_pages'] = json.loads(details['raw_pages'])
            events = [{**dict(e), 'data': json.loads(e['data'])} for e in db.execute('SELECT * FROM events WHERE run_id=? ORDER BY id', (rid,))]
        return {'schema_version': 1, 'run': self.run(rid), 'records': self.records(rid), 'imports': imports, 'events': events}

    def search(self, rid, provider, query_name):
        run = self.run(rid)
        if provider not in self.registry.search:
            raise ValueError('Search provider not installed')
        query = next((q for q in run['snapshot']['queries'] if q['name'] == query_name), None)
        if not query:
            raise ValueError('Named query not found')
        result = self.registry.search[provider](query, run['snapshot'])
        if isinstance(result, SearchResult):
            imported = self.import_records(rid, query['source'], query['query'], result.records, result)
            return {**imported, 'search': result.provenance}
        return self.import_records(rid, query['source'], query['query'], result)
