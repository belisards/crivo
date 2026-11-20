"""Transactional review domain. Run snapshots, imports and judgments are append-only."""

import hashlib
import json
import shutil
import sqlite3
import uuid
from collections import defaultdict
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from . import filters as keyword
from . import reproduction as repro
from . import taxonomy
from .dedupe import classify, doi
from .errors import Conflict, CrivoError, NotFound
from .plugins import ARTICLE_TAGS, Registry
from .search import SearchResult

DOCUMENT_TYPES = {'.pdf': 'application/pdf', '.xml': 'application/xml', '.html': 'text/html', '.txt': 'text/plain'}
MAX_DOCUMENT = 100_000_000
ASSESSMENTS = ('meets', 'fails', 'uncertain')

# Each entry upgrades the schema by one version. Existing entries must never change.
MIGRATIONS = [
    """
    CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, created TEXT NOT NULL,
        snapshot TEXT NOT NULL, hash TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), data TEXT NOT NULL,
        fingerprint TEXT NOT NULL, duplicate_of TEXT REFERENCES records(id), duplicate_reason TEXT,
        UNIQUE(run_id, fingerprint));
    CREATE TABLE IF NOT EXISTS imports(id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), created TEXT NOT NULL,
        source TEXT NOT NULL, query TEXT NOT NULL, raw TEXT NOT NULL, hash TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS search_details(import_id TEXT PRIMARY KEY REFERENCES imports(id), provenance TEXT NOT NULL,
        raw_pages TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS provenance(record_id TEXT REFERENCES records(id), import_id TEXT REFERENCES imports(id),
        position INTEGER, PRIMARY KEY(import_id, position));
    CREATE TABLE IF NOT EXISTS annotations(id TEXT PRIMARY KEY, record_id TEXT NOT NULL REFERENCES records(id),
        created TEXT NOT NULL, data TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, run_id TEXT REFERENCES runs(id), created TEXT NOT NULL,
        kind TEXT NOT NULL, data TEXT NOT NULL);
    """,
    """
    CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, record_id TEXT NOT NULL REFERENCES records(id),
        created TEXT NOT NULL, sha256 TEXT NOT NULL, data TEXT NOT NULL, UNIQUE(record_id, sha256));
    CREATE INDEX IF NOT EXISTS records_run ON records(run_id);
    CREATE INDEX IF NOT EXISTS annotations_record ON annotations(record_id);
    CREATE INDEX IF NOT EXISTS provenance_record ON provenance(record_id);
    CREATE INDEX IF NOT EXISTS imports_run ON imports(run_id);
    CREATE INDEX IF NOT EXISTS events_run ON events(run_id);
    """,
    """
    CREATE TABLE IF NOT EXISTS filters(id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), created TEXT NOT NULL,
        definition TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
    CREATE INDEX IF NOT EXISTS filters_run ON filters(run_id);
    """,
    """
    CREATE TABLE IF NOT EXISTS eligibility_reviews(id TEXT PRIMARY KEY,
        record_id TEXT NOT NULL REFERENCES records(id), created TEXT NOT NULL, data TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS eligibility_record ON eligibility_reviews(record_id);
    """,
    """
    CREATE TABLE IF NOT EXISTS suggestions(id TEXT PRIMARY KEY,
        record_id TEXT NOT NULL REFERENCES records(id), created TEXT NOT NULL, data TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS suggestions_record ON suggestions(record_id);
    """,
    """
    CREATE TABLE IF NOT EXISTS suggestion_reviews(id TEXT PRIMARY KEY,
        suggestion_id TEXT NOT NULL REFERENCES suggestions(id), created TEXT NOT NULL, data TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS suggestion_reviews_suggestion ON suggestion_reviews(suggestion_id);
    """,
    """
    CREATE TABLE IF NOT EXISTS taxonomies(id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), created TEXT NOT NULL,
        definition TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS taxonomies_run ON taxonomies(run_id);
    CREATE TABLE IF NOT EXISTS codings(id TEXT PRIMARY KEY, record_id TEXT NOT NULL REFERENCES records(id),
        created TEXT NOT NULL, data TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS codings_record ON codings(record_id);
    """,
    """
    CREATE TABLE projects(id TEXT PRIMARY KEY, name TEXT NOT NULL, created TEXT NOT NULL);
    CREATE TABLE project_runs(run_id TEXT PRIMARY KEY REFERENCES runs(id),
        project_id TEXT NOT NULL REFERENCES projects(id),
        position INTEGER NOT NULL, parent_run_id TEXT REFERENCES runs(id),
        UNIQUE(project_id, position));
    INSERT INTO projects SELECT id, name, created FROM runs;
    INSERT INTO project_runs SELECT id, id, 1, NULL FROM runs;
    CREATE INDEX project_runs_project ON project_runs(project_id);
    """,
]
SCHEMA_VERSION = len(MIGRATIONS)


def stamp():
    return datetime.now(UTC).isoformat()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def required(value, name):
    if not isinstance(value, str) or not value.strip():
        raise CrivoError(f'{name} must be non-empty text')
    return value.strip()


def validate_config(config, registry, *, frozen_method=None):
    if not isinstance(config, dict):
        raise CrivoError('config must be an object')
    if config.get('ai_assistance', 'copilot') != 'copilot':
        raise CrivoError('Only copilot AI assistance is available; peer review is not yet supported')
    for key in ('version', 'question'):
        required(config.get(key), key)
    if not isinstance(config.get('criteria'), dict) or not config['criteria']:
        raise CrivoError('criteria must be a non-empty object')
    if not isinstance(config.get('queries'), list):
        raise CrivoError('queries must be a list')
    names = set()
    for query in config['queries']:
        if not isinstance(query, dict):
            raise CrivoError('Each query must be an object')
        for key in ('name', 'source', 'query'):
            required(query.get(key), f'query.{key}')
        if query['name'] in names:
            raise CrivoError('Query names must be unique within a run')
        repro.validate_query_fields(query)
        names.add(query['name'])
    method = frozen_method or registry.method(config.get('method', 'jbi_scoping'))
    if 'active_stage' in config and config['active_stage'] not in method['stages']:
        raise CrivoError('active_stage must be one of the method stages')
    return method


def validate_record(record):
    if not isinstance(record, dict):
        raise CrivoError('Each record must be an object')
    required(record.get('title'), 'record.title')
    for key in ('abstract', 'doi', 'authors', 'url'):
        if key in record and not isinstance(record[key], str):
            raise CrivoError(f'record.{key} must be text')
    year = record.get('year')
    if 'year' in record and (isinstance(year, bool) or not isinstance(year, str | int)):
        raise CrivoError('record.year must be text or integer')


def validate_tags(data):
    tags = data.get('tags', [])
    if not isinstance(tags, list) or any(not isinstance(tag, str) or tag not in ARTICLE_TAGS for tag in tags):
        raise CrivoError('Invalid article tags')
    if len(tags) != len(set(tags)):
        raise CrivoError('Article tags must be unique')


def validate_annotation(data, method):
    if not isinstance(data, dict):
        raise CrivoError('annotation must be an object')
    if data.get('decision') not in method['decisions'] or data.get('stage') not in method['stages']:
        raise CrivoError('Invalid decision or stage')
    validate_tags(data)
    required(data.get('reviewer'), 'reviewer')
    required(data.get('rationale'), 'rationale')
    if data.get('actor_type', 'human') not in ('human', 'agent'):
        raise CrivoError('actor_type must be human or agent')
    if data['decision'] == 'excluir':
        if data.get('exclusion_code') not in method['exclusion_codes']:
            raise CrivoError('Exclusion requires an active exclusion code')
        required(data.get('quote'), 'Exclusion evidence quote')
    checks = data.get('checks', {})
    if not isinstance(checks, dict):
        raise CrivoError('checks must be an object')
    for key, value in checks.items():
        if key not in method['fields'] or value not in ASSESSMENTS:
            raise CrivoError('Invalid criterion assessment')


def validate_eligibility(data, method):
    choices = method.get('eligibility_decisions', ['retain', 'exclude', 'uncertain'])
    if not isinstance(data, dict) or data.get('decision') not in choices:
        raise CrivoError('Choose ' + ', '.join(choices))
    validate_tags(data)
    required(data.get('reviewer'), 'reviewer')
    required(data.get('rationale'), 'rationale')
    if data.get('actor_type', 'human') not in ('human', 'agent'):
        raise CrivoError('actor_type must be human or agent')
    for field in ('quote', 'location', 'notes'):
        if field in data and not isinstance(data[field], str):
            raise CrivoError(f'{field} must be text')
    if data['decision'] == 'exclude':
        if data.get('exclusion_code') not in method['exclusion_codes']:
            raise CrivoError('Exclusion requires an active exclusion code')
        if not (data.get('quote', '').strip() or data.get('location', '').strip()):
            raise CrivoError('Exclusion requires a supporting quote or page / section reference')


# What a change suggestion may replace, and which fields of the judgment it builds on carry over.
CHANGE_FIELDS = {'annotation': ('decision', 'exclusion_code', 'checks', 'tags'), 'eligibility': ('decision', 'exclusion_code', 'tags')}
CARRIED = {
    'annotation': ('stage', 'decision', 'exclusion_code', 'quote', 'checks', 'tags'),
    'eligibility': ('decision', 'exclusion_code', 'quote', 'location', 'tags'),
}


def proposal(suggestion, base):
    """The judgment a change suggestion would produce from the latest judgment it targets."""
    target, changes = suggestion['target'], suggestion['changes']
    data = {key: base[key] for key in CARRIED[target] if key in base}
    if target == 'annotation':
        data['stage'] = suggestion['stage']
        data['checks'] = {**data.get('checks', {}), **changes.get('checks', {})}
    data.update({key: value for key, value in changes.items() if key != 'checks'})
    if data.get('decision') not in ('excluir', 'exclude'):
        data.pop('exclusion_code', None)
    if 'decision' in changes or 'exclusion_code' in changes:
        data.update({key: suggestion[key] for key in ('quote', 'location') if suggestion.get(key)})
    if target == 'annotation':
        data.pop('location', None)
    return data


def unpack(row, *json_fields):
    item = dict(row)
    for name in json_fields:
        item[name] = json.loads(item[name])
    return item


def document_view(row):
    return {'id': row['id'], 'created': row['created'], 'sha256': row['sha256'], **json.loads(row['data'])}


class Store:
    def __init__(self, path, registry=None):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.registry = registry or Registry().load()
        self.files = Path(path).with_name(Path(path).name + '.documents')
        self.migrate()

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

    def migrate(self):
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version > SCHEMA_VERSION:
                raise CrivoError(f'Database schema {version} is newer than this Crivo (schema {SCHEMA_VERSION}). Upgrade Crivo.')
            for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
                db.executescript(script)
                db.execute(f'PRAGMA user_version={number}')

    def event(self, db, run, kind, data):
        db.execute('INSERT INTO events(run_id,created,kind,data) VALUES(?,?,?,?)', (run, stamp(), kind, encode(data)))

    def create_run(self, name, config, *, project_id=None, parent_run_id=None, expected_previous=None):
        required(name, 'name')
        frozen_method = None
        if parent_run_id is not None and isinstance(config, dict):
            parent = self.run(parent_run_id)['snapshot']
            if config.get('method', 'jbi_scoping') == parent['method']:
                frozen_method = parent['method_snapshot']
        method = validate_config(config, self.registry, frozen_method=frozen_method)
        snapshot = json.loads(encode({'ai_assistance': 'copilot', **config, 'method': method['id'], 'method_snapshot': method}))
        rid = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if project_id is None:
                if parent_run_id is not None:
                    raise CrivoError('A parent run requires a project')
                project_id = uuid.uuid4().hex
                db.execute('INSERT INTO projects VALUES(?,?,?)', (project_id, name.strip(), stamp()))
                position = 1
            else:
                if not db.execute('SELECT 1 FROM projects WHERE id=?', (project_id,)).fetchone():
                    raise NotFound('Project not found')
                latest = db.execute(
                    'SELECT run_id, position FROM project_runs WHERE project_id=? ORDER BY position DESC LIMIT 1', (project_id,)
                ).fetchone()
                if expected_previous != (latest['run_id'] if latest else None):
                    raise Conflict('Project has changed; reload its versions before creating a new one')
                if (
                    parent_run_id is None
                    or not db.execute('SELECT 1 FROM project_runs WHERE project_id=? AND run_id=?', (project_id, parent_run_id)).fetchone()
                ):
                    raise CrivoError('Choose a parent run from this project')
                position = latest['position'] + 1 if latest else 1
            if db.execute('SELECT 1 FROM runs WHERE name=?', (name.strip(),)).fetchone():
                raise sqlite3.IntegrityError('A run with this name already exists')
            db.execute('INSERT INTO runs VALUES(?,?,?,?,?)', (rid, name.strip(), stamp(), encode(snapshot), digest(snapshot)))
            db.execute('INSERT INTO project_runs VALUES(?,?,?,?)', (rid, project_id, position, parent_run_id))
            self.event(db, rid, 'run_created', {'config_hash': digest(snapshot)})
        return self.run(rid)

    def runs(self):
        with self.connect() as db:
            return [
                unpack(r, 'snapshot')
                for r in db.execute(
                    'SELECT r.*, pr.project_id, pr.position, pr.parent_run_id, p.name AS project_name '
                    'FROM runs r JOIN project_runs pr ON pr.run_id=r.id JOIN projects p ON p.id=pr.project_id '
                    'ORDER BY r.created DESC, r.id'
                )
            ]

    def run(self, rid):
        with self.connect() as db:
            row = db.execute(
                'SELECT r.*, pr.project_id, pr.position, pr.parent_run_id, p.name AS project_name '
                'FROM runs r JOIN project_runs pr ON pr.run_id=r.id JOIN projects p ON p.id=pr.project_id WHERE r.id=?',
                (rid,),
            ).fetchone()
        if not row:
            raise NotFound('Run not found')
        return unpack(row, 'snapshot')

    def projects(self):
        with self.connect() as db:
            return [
                dict(row)
                for row in db.execute(
                    'SELECT p.*, count(pr.run_id) AS run_count FROM projects p '
                    'JOIN project_runs pr ON pr.project_id=p.id GROUP BY p.id ORDER BY p.created DESC, p.id'
                )
            ]

    def project(self, project_id):
        with self.connect() as db:
            row = db.execute('SELECT * FROM projects WHERE id=?', (project_id,)).fetchone()
        if not row:
            raise NotFound('Project not found')
        versions = sorted((r for r in self.runs() if r['project_id'] == project_id), key=lambda r: r['position'])
        return {**dict(row), 'runs': versions, 'latest_run_id': versions[-1]['id'] if versions else None}

    def rename_project(self, project_id, name, expected_previous):
        name = required(name, 'name')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT name FROM projects WHERE id=?', (project_id,)).fetchone()
            if not row:
                raise NotFound('Project not found')
            if row['name'] != expected_previous:
                raise Conflict('Project name changed; reload before renaming')
            db.execute('UPDATE projects SET name=? WHERE id=?', (name, project_id))
            for run in db.execute('SELECT run_id FROM project_runs WHERE project_id=?', (project_id,)).fetchall():
                self.event(
                    db, run['run_id'], 'project_renamed', {'project_id': project_id, 'previous_name': expected_previous, 'name': name}
                )
        return self.project(project_id)

    def consolidate_projects(self, project_id, expected_previous):
        """Move complete project histories into one identity, with optimistic membership checks.

        expected_previous maps every selected run ID to its current project ID and position.
        Frozen runs, evidence and judgments are never edited by this operation.
        """
        if not isinstance(expected_previous, dict) or not expected_previous:
            raise CrivoError('Supply the reviewed run membership map as expected_previous')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM projects WHERE id=?', (project_id,)).fetchone():
                raise NotFound('Project not found')
            rows = [dict(r) for r in db.execute('SELECT pr.*, r.created FROM project_runs pr JOIN runs r ON r.id=pr.run_id')]
            selected = [r for r in rows if r['run_id'] in expected_previous]
            actual = {r['run_id']: {'project_id': r['project_id'], 'position': r['position']} for r in selected}
            if actual != expected_previous:
                raise Conflict('Project membership changed; review the consolidation again')
            sources = {r['project_id'] for r in selected} | {project_id}
            if any(r['project_id'] in sources and r['run_id'] not in expected_previous for r in rows):
                raise Conflict('Include every version of the selected projects; a version may have been added')
            if sources == {project_id}:
                return self.project(project_id)
            # Preserve existing target positions; append whole source histories in chronological order.
            position = max((r['position'] for r in selected if r['project_id'] == project_id), default=0)
            moving = sorted(
                (r for r in selected if r['project_id'] != project_id), key=lambda r: (r['created'], r['position'], r['run_id'])
            )
            for row in moving:
                position += 1
                db.execute('UPDATE project_runs SET project_id=?, position=? WHERE run_id=?', (project_id, position, row['run_id']))
                self.event(
                    db,
                    row['run_id'],
                    'project_consolidated',
                    {
                        'previous_project_id': row['project_id'],
                        'previous_position': row['position'],
                        'project_id': project_id,
                        'position': position,
                    },
                )
        return self.project(project_id)

    def import_records(self, rid, source, query, records, search_result=None):
        self.run(rid)
        required(source, 'source')
        if not isinstance(query, str) or not isinstance(records, list):
            raise CrivoError('query must be text; records must be a list')
        for record in records:
            validate_record(record)
        iid = uuid.uuid4().hex
        added = 0
        with self.connect() as db:
            doi_canonical = {}
            for row in db.execute('SELECT id, data FROM records WHERE run_id=? AND duplicate_of IS NULL ORDER BY rowid', (rid,)):
                key = doi(json.loads(row['data']).get('doi'))
                if key:
                    doi_canonical.setdefault(key, row['id'])
            linked = []
            db.execute('INSERT INTO imports VALUES(?,?,?,?,?,?,?)', (iid, rid, stamp(), source, query, encode(records), digest(records)))
            if search_result is not None:
                db.execute(
                    'INSERT INTO search_details VALUES(?,?,?)', (iid, encode(search_result.provenance), encode(search_result.raw_pages))
                )
            for index, record in enumerate(records):
                fingerprint = digest(record)
                existing = db.execute('SELECT id FROM records WHERE run_id=? AND fingerprint=?', (rid, fingerprint)).fetchone()
                record_id = existing['id'] if existing else uuid.uuid4().hex
                if not existing:
                    key = doi(record.get('doi'))
                    canonical = doi_canonical.get(key) if key else None
                    db.execute(
                        'INSERT INTO records(id,run_id,data,fingerprint,duplicate_of,duplicate_reason) VALUES(?,?,?,?,?,?)',
                        (record_id, rid, encode(record), fingerprint, canonical, 'exact_doi' if canonical else None),
                    )
                    if canonical:
                        linked.append({'record': record_id, 'canonical': canonical, 'reason': 'exact_doi'})
                    elif key:
                        doi_canonical[key] = record_id
                    added += 1
                db.execute('INSERT INTO provenance VALUES(?,?,?)', (record_id, iid, index))
            self.event(db, rid, 'import', {'import_id': iid, 'added': added, 'received': len(records)})
            if linked:
                self.event(db, rid, 'dedupe', {'matches': linked, 'candidates': [], 'automatic': True, 'import_id': iid})
        return {'import_id': iid, 'added': added, 'received': len(records)}

    def record_prior_deduplication(self, rid, import_id, data):
        """Document deduplication done before an import; it never links or changes records."""
        self.run(rid)
        if not isinstance(data, dict):
            raise CrivoError('Prior deduplication must be an object')
        before, after = data.get('before'), data.get('after')
        if not all(isinstance(n, int) and not isinstance(n, bool) for n in (before, after)) or not 0 <= after <= before:
            raise CrivoError('before and after must be whole numbers with 0 <= after <= before')
        method = data.get('method', '')
        if not isinstance(method, str):
            raise CrivoError('method must be text')
        entry = {'import_id': import_id, 'before': before, 'after': after, 'removed': before - after, 'method': method.strip()}
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM imports WHERE id=? AND run_id=?', (import_id, rid)).fetchone():
                raise NotFound('Import not found')
            self.event(db, rid, 'prior_deduplication', entry)
        return entry

    def collection_imports(self, rid):
        """Read collection history without loading records or exposing provider payloads."""
        self.run(rid)
        with self.connect() as db:
            try:
                rows = db.execute(
                    'SELECT id,run_id,created,source,query,json_array_length(raw) AS received FROM imports WHERE run_id=? ORDER BY rowid',
                    (rid,),
                ).fetchall()
            except sqlite3.OperationalError as exc:
                if 'no such function: json_array_length' not in str(exc):
                    raise
                rows = [
                    {**dict(row), 'received': len(json.loads(row['raw']))}
                    for row in db.execute('SELECT id,run_id,created,source,query,raw FROM imports WHERE run_id=? ORDER BY rowid', (rid,))
                ]
                for row in rows:
                    row.pop('raw')
            added, prior = {}, {}
            kinds = "('import','prior_deduplication')"
            for event in db.execute(f'SELECT kind,data FROM events WHERE run_id=? AND kind IN {kinds} ORDER BY id', (rid,)):
                data = json.loads(event['data'])
                if event['kind'] == 'prior_deduplication':
                    prior[data['import_id']] = {k: v for k, v in data.items() if k != 'import_id'}
                elif 'import_id' in data:
                    added[data['import_id']] = data.get('added')
            record_ids = defaultdict(dict)
            for row in db.execute(
                'SELECT p.import_id,p.record_id FROM provenance p JOIN imports i ON i.id=p.import_id '
                'JOIN records r ON r.id=p.record_id WHERE i.run_id=? AND r.run_id=? ORDER BY i.rowid,p.position',
                (rid, rid),
            ):
                record_ids[row['import_id']][row['record_id']] = None
            search = {
                row['import_id']: json.loads(row['provenance'])
                for row in db.execute(
                    'SELECT s.import_id,s.provenance FROM search_details s JOIN imports i ON i.id=s.import_id WHERE i.run_id=?', (rid,)
                )
            }
        # Deliberately omit endpoints, parameters and arbitrary plugin metadata: the
        # collection panel needs execution facts, not transport details or credentials.
        search_fields = (
            'provider',
            'query_name',
            'started',
            'finished',
            'pages',
            'reported_count',
            'retrieved_count',
            'complete',
            'status',
            'reason',
            'format',
            'filename',
            'file_sha256',
            'executed_at',
            'interface',
        )
        result = []
        for row in rows:
            item = {**dict(row), 'added': added.get(row['id']), 'record_ids': list(record_ids[row['id']])}
            item['prior_deduplication'] = prior.get(row['id'])
            if row['id'] in search:
                item['search'] = {key: search[row['id']][key] for key in search_fields if key in search[row['id']]}
            result.append(item)
        return result

    def records(self, rid):
        self.run(rid)
        annotations, sources, documents, eligibility = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
        suggestions, codings = defaultdict(list), defaultdict(list)
        with self.connect() as db:
            rows = db.execute('SELECT * FROM records WHERE run_id=? ORDER BY rowid', (rid,)).fetchall()
            in_run = 'SELECT id FROM records WHERE run_id=?'
            for coding in db.execute(f'SELECT * FROM codings WHERE record_id IN ({in_run}) ORDER BY rowid', (rid,)):
                codings[coding['record_id']].append(unpack(coding, 'data'))
            for review in db.execute(f'SELECT * FROM eligibility_reviews WHERE record_id IN ({in_run}) ORDER BY rowid', (rid,)):
                eligibility[review['record_id']].append(unpack(review, 'data'))
            resolutions = {
                r['suggestion_id']: {'id': r['id'], 'created': r['created'], **json.loads(r['data'])}
                for r in db.execute(
                    f'SELECT v.* FROM suggestion_reviews v JOIN suggestions s ON v.suggestion_id=s.id '
                    f'WHERE s.record_id IN ({in_run}) ORDER BY v.rowid',
                    (rid,),
                )
            }
            for suggestion in db.execute(f'SELECT * FROM suggestions WHERE record_id IN ({in_run}) ORDER BY rowid', (rid,)):
                item = unpack(suggestion, 'data')
                if item['data'].get('kind') == 'change':
                    item['resolution'] = resolutions.get(item['id'])
                suggestions[suggestion['record_id']].append(item)
            for a in db.execute(f'SELECT * FROM annotations WHERE record_id IN ({in_run}) ORDER BY rowid', (rid,)):
                annotations[a['record_id']].append(unpack(a, 'data'))
            for s in db.execute(
                f'SELECT p.record_id, i.id, i.source, i.query, i.created, p.position FROM provenance p '
                f'JOIN imports i ON p.import_id=i.id WHERE p.record_id IN ({in_run}) ORDER BY i.rowid, p.position',
                (rid,),
            ):
                item = dict(s)
                sources[item.pop('record_id')].append(item)
            for d in db.execute(f'SELECT * FROM documents WHERE record_id IN ({in_run}) ORDER BY rowid', (rid,)):
                documents[d['record_id']].append(document_view(d))
        active = [f for f in self.filters(rid) if f['active']]
        result = []
        for r in rows:
            item = {**unpack(r, 'data'), 'annotations': annotations[r['id']], 'documents': documents[r['id']], 'sources': sources[r['id']]}
            item['eligibility'] = eligibility[r['id']]
            item['suggestions'] = suggestions[r['id']]
            item['codings'] = codings[r['id']]
            item['filters'] = [
                {'filter_id': f['id'], 'name': f['definition']['name'], **keyword.evaluate(f['definition'], item['data'])} for f in active
            ]
            item['filtered_out'] = any(f['outcome'] == 'filtered_out' for f in item['filters'])
            result.append(item)
        return result

    def related_records(self, rid, record_id, other_run_id):
        """Find possible copies in another run without modifying either history."""
        if rid == other_run_id:
            raise CrivoError('Choose a different run')
        record = next((item for item in self.records(rid) if item['id'] == record_id), None)
        if record is None:
            raise NotFound('Record not found in run')
        other_run = self.run(other_run_id)
        matches = []
        for other in self.records(other_run_id):
            reason = classify(record['data'], other['data'])
            if reason:
                matches.append({'reason': reason, 'record': other})
        return {'run': other_run, 'matches': matches}

    def filters(self, rid):
        with self.connect() as db:
            rows = db.execute('SELECT * FROM filters WHERE run_id=? ORDER BY rowid', (rid,)).fetchall()
        return [{**unpack(f, 'definition'), 'active': bool(f['active'])} for f in rows]

    def preview_filter(self, rid, definition):
        self.run(rid)
        definition = keyword.validate(definition)
        with self.connect() as db:
            rows = db.execute('SELECT id, data FROM records WHERE run_id=? AND duplicate_of IS NULL ORDER BY rowid', (rid,)).fetchall()
        results = [
            {'record_id': r['id'], 'title': json.loads(r['data'])['title'], **keyword.evaluate(definition, json.loads(r['data']))}
            for r in rows
        ]
        counts = {outcome: sum(r['outcome'] == outcome for r in results) for outcome in ('kept', 'filtered_out', 'unverifiable')}
        return {'definition': definition, 'counts': counts, 'records': results}

    def add_filter(self, rid, definition):
        self.run(rid)
        definition = keyword.validate(definition)
        fid = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('INSERT INTO filters VALUES(?,?,?,?,1)', (fid, rid, stamp(), encode(definition)))
            self.event(db, rid, 'filter_added', {'filter_id': fid, 'definition': definition})
        return {'id': fid, 'run_id': rid, 'definition': definition, 'active': True}

    def set_filter_active(self, rid, filter_id, active):
        if not isinstance(active, bool):
            raise CrivoError('active must be true or false')
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM filters WHERE id=? AND run_id=?', (filter_id, rid)).fetchone():
                raise NotFound('Filter not found')
            db.execute('UPDATE filters SET active=? WHERE id=?', (int(active), filter_id))
            self.event(db, rid, 'filter_activated' if active else 'filter_deactivated', {'filter_id': filter_id})
        return {'id': filter_id, 'active': active}

    def deduplicate(self, rid, apply=False):
        canonical, matches, candidates = [], [], []
        for record in self.records(rid):
            if record['duplicate_of']:
                continue
            match = None
            for other in canonical:
                reason = classify(record['data'], other['data'])
                if reason == 'candidate':
                    candidates.append({'record': record['id'], 'canonical': other['id'], 'reason': reason})
                elif reason:
                    match = {'record': record['id'], 'canonical': other['id'], 'reason': reason}
                    matches.append(match)
                    break
            if not match:
                canonical.append(record)
        if apply:
            with self.connect() as db:
                for m in matches:
                    db.execute(
                        'UPDATE records SET duplicate_of=?,duplicate_reason=? WHERE id=?', (m['canonical'], m['reason'], m['record'])
                    )
                self.event(db, rid, 'dedupe', {'matches': matches, 'candidates': candidates})
        return {'applied': apply, 'matches': matches, 'candidates': candidates}

    def restore(self, rid, record_id):
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone():
                raise NotFound('Record not found')
            db.execute('UPDATE records SET duplicate_of=NULL,duplicate_reason=NULL WHERE id=?', (record_id,))
            self.event(db, rid, 'duplicate_restored', {'record_id': record_id})
        return {'restored': record_id}

    def review_eligibility(self, rid, record_id, data):
        """Append a full-text eligibility judgment without rewriting coding or run criteria."""
        method = self.run(rid)['snapshot']['method_snapshot']
        if 'full_text' not in method['stages']:
            raise CrivoError('This method has no full-text stage')
        validate_eligibility(data, method)
        aid = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone():
                raise NotFound('Record not found in this run')
            latest = db.execute('SELECT id FROM eligibility_reviews WHERE record_id=? ORDER BY rowid DESC LIMIT 1', (record_id,)).fetchone()
            previous = latest['id'] if latest else None
            if data.get('expected_previous') != previous:
                raise Conflict('Eligibility changed: reload history before saving')
            saved = {**data, 'actor_type': data.get('actor_type', 'human'), 'supersedes': previous}
            db.execute('INSERT INTO eligibility_reviews VALUES(?,?,?,?)', (aid, record_id, stamp(), encode(saved)))
            self.event(db, rid, 'eligibility_review', {'review_id': aid, 'record_id': record_id})
        return {'id': aid, **saved}

    def suggest(self, rid, record_id, data):
        """Append an agent's eligibility suggestion. It is advice beside the human history and never a decision."""
        method = self.run(rid)['snapshot']['method_snapshot']
        if isinstance(data, dict) and data.get('kind') == 'change':
            return self.suggest_change(rid, record_id, data, method)
        if not isinstance(data, dict) or data.get('decision') not in ('retain', 'exclude', 'uncertain'):
            raise CrivoError('Suggest retain, exclude or uncertain')
        if data.get('actor_type') != 'agent':
            raise CrivoError('Suggestions come from agents: set actor_type to agent')
        required(data.get('reviewer'), 'reviewer')
        required(data.get('rationale'), 'rationale')
        for field in ('quote', 'location', 'confidence', 'design'):
            if field in data and not isinstance(data[field], str):
                raise CrivoError(f'{field} must be text')
        if data['decision'] == 'exclude' and data.get('exclusion_code') not in method['exclusion_codes']:
            raise CrivoError('An exclusion suggestion requires an active exclusion code')
        sid = uuid.uuid4().hex
        saved = {**data, 'kind': 'eligibility'}
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone():
                raise NotFound('Record not found in this run')
            db.execute('INSERT INTO suggestions VALUES(?,?,?,?)', (sid, record_id, stamp(), encode(saved)))
            self.event(db, rid, 'suggestion', {'suggestion_id': sid, 'record_id': record_id, 'reviewer': data['reviewer']})
        return {'id': sid, **saved}

    def latest_judgments(self, db, record_id, target, stage=None):
        """Conflict token (latest judgment ID of the target history) and the latest judgment data it builds on."""
        table = 'annotations' if target == 'annotation' else 'eligibility_reviews'
        rows = db.execute(f'SELECT id, data FROM {table} WHERE record_id=? ORDER BY rowid', (record_id,)).fetchall()
        history = [(row['id'], json.loads(row['data'])) for row in rows]
        base = [data for _, data in history if target != 'annotation' or data.get('stage') == stage]
        return (history[-1][0] if history else None), (base[-1] if base else {})

    def suggest_change(self, rid, record_id, data, method):
        """Queue an agent's proposed replacement of categories in the latest judgment. Only a person can apply it."""
        if data.get('actor_type') != 'agent':
            raise CrivoError('Suggestions come from agents: set actor_type to agent')
        required(data.get('reviewer'), 'reviewer')
        required(data.get('rationale'), 'rationale')
        for field in ('quote', 'location', 'confidence'):
            if field in data and not isinstance(data[field], str):
                raise CrivoError(f'{field} must be text')
        target, changes = data.get('target'), data.get('changes')
        if target not in CHANGE_FIELDS:
            raise CrivoError('target must be annotation or eligibility')
        if target == 'annotation' and data.get('stage') not in method['stages']:
            raise CrivoError('An annotation change needs a method stage')
        if target == 'eligibility' and 'full_text' not in method['stages']:
            raise CrivoError('This method has no full-text stage')
        if not isinstance(changes, dict) or not changes or set(changes) - set(CHANGE_FIELDS[target]):
            raise CrivoError(f'changes must replace some of: {", ".join(CHANGE_FIELDS[target])}')
        if 'checks' in changes and (not isinstance(changes['checks'], dict) or not changes['checks']):
            raise CrivoError('checks must be a non-empty object')
        sid = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone():
                raise NotFound('Record not found in this run')
            based_on, base = self.latest_judgments(db, record_id, target, data.get('stage'))
            if 'expected_previous' in data and data['expected_previous'] != based_on:
                raise Conflict('The judgment changed before this suggestion was queued')
            proposed = proposal(data, base)
            checked = {**proposed, 'reviewer': 'check', 'rationale': 'check'}
            if target == 'annotation':
                validate_annotation(checked, method)
            else:
                validate_eligibility(checked, method)
            current = {key: base.get(key) for key in changes if key != 'checks'}
            if 'checks' in changes:
                current['checks'] = {key: base.get('checks', {}).get(key) for key in changes['checks']}
            if current == {key: changes[key] if key == 'checks' else proposed.get(key) for key in changes}:
                raise CrivoError('This suggestion changes nothing')
            saved = {**{key: value for key, value in data.items() if key != 'expected_previous'}, 'based_on': based_on, 'current': current}
            db.execute('INSERT INTO suggestions VALUES(?,?,?,?)', (sid, record_id, stamp(), encode(saved)))
            self.event(db, rid, 'suggestion', {'suggestion_id': sid, 'record_id': record_id, 'reviewer': data['reviewer']})
        return {'id': sid, **saved}

    def resolve_suggestion(self, rid, suggestion_id, data):
        """A person accepts (saving a new judgment in their name) or rejects a change suggestion."""
        if not isinstance(data, dict) or data.get('action') not in ('accept', 'reject'):
            raise CrivoError('Choose accept or reject')
        reviewer = required(data.get('reviewer'), 'reviewer')
        if 'note' in data and not isinstance(data['note'], str):
            raise CrivoError('note must be text')
        with self.connect() as db:
            row = db.execute(
                'SELECT s.* FROM suggestions s JOIN records r ON s.record_id=r.id WHERE s.id=? AND r.run_id=?', (suggestion_id, rid)
            ).fetchone()
            if not row:
                raise NotFound('Suggestion not found in this run')
            if db.execute('SELECT 1 FROM suggestion_reviews WHERE suggestion_id=?', (suggestion_id,)).fetchone():
                raise Conflict('This suggestion was already resolved')
            suggestion = json.loads(row['data'])
            if suggestion.get('kind') != 'change':
                raise CrivoError('Only change suggestions are resolved here')
            target, record_id = suggestion['target'], row['record_id']
            based_on, base = self.latest_judgments(db, record_id, target, suggestion.get('stage'))
            eligibility = self.latest_judgments(db, record_id, 'eligibility')[0]
        judgment = None
        if data['action'] == 'accept':
            if based_on != suggestion['based_on']:
                raise Conflict('This record changed after the suggestion was made; reject it or ask for a new one')
            note = data.get('note', '').strip()
            rationale = f'Accepted AI suggestion from {suggestion["reviewer"]}: {suggestion["rationale"]}' + (f' — {note}' if note else '')
            extra = {key: value for key, value in data.items() if key not in ('action', 'note')}
            proposed = {**proposal(suggestion, base), **extra, 'rationale': rationale, 'actor_type': 'human'}
            proposed.update({'suggestion_id': suggestion_id, 'expected_previous': based_on})
            if target == 'annotation':
                if suggestion['stage'] == 'full_text':
                    proposed['expected_eligibility'] = eligibility
                judgment = self.annotate(rid, record_id, proposed)
            else:
                judgment = self.review_eligibility(rid, record_id, proposed)
        review = {'action': data['action'], 'reviewer': reviewer, 'note': data.get('note', ''), 'judgment_id': judgment and judgment['id']}
        review.update({key: value for key, value in data.items() if key not in review})
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM suggestion_reviews WHERE suggestion_id=?', (suggestion_id,)).fetchone():
                raise Conflict('This suggestion was already resolved')
            rev_id = uuid.uuid4().hex
            db.execute('INSERT INTO suggestion_reviews VALUES(?,?,?,?)', (rev_id, suggestion_id, stamp(), encode(review)))
            self.event(db, rid, 'suggestion_resolved', {'suggestion_id': suggestion_id, 'record_id': record_id, **review})
        return {'id': rev_id, 'suggestion_id': suggestion_id, **review}

    def taxonomies(self, rid):
        """Versions of the run's article taxonomy, oldest first. The latest is the one in use."""
        self.run(rid)
        with self.connect() as db:
            rows = db.execute('SELECT * FROM taxonomies WHERE run_id=? ORDER BY rowid', (rid,)).fetchall()
        return [unpack(t, 'definition') for t in rows]

    def add_taxonomy(self, rid, definition):
        """Append a taxonomy version. Earlier versions and the codings made with them stay unchanged."""
        self.run(rid)
        definition = taxonomy.validate_definition(definition)
        if any(t['definition']['version'] == definition['version'] for t in self.taxonomies(rid)):
            raise CrivoError('This taxonomy version already exists in the run; give the revision a new version')
        tid = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('INSERT INTO taxonomies VALUES(?,?,?,?)', (tid, rid, stamp(), encode(definition)))
            self.event(db, rid, 'taxonomy_added', {'taxonomy_id': tid, 'version': definition['version']})
        return {'id': tid, 'run_id': rid, 'definition': definition}

    def code(self, rid, record_id, data):
        """Append an article-level coding against a taxonomy version for a paper retained at full text."""
        if not isinstance(data, dict):
            raise CrivoError('coding must be an object')
        required(data.get('reviewer'), 'reviewer')
        if data.get('actor_type', 'human') not in ('human', 'agent'):
            raise CrivoError('actor_type must be human or agent')
        cid = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone():
                raise NotFound('Record not found in this run')
            row = db.execute('SELECT definition FROM taxonomies WHERE id=? AND run_id=?', (data.get('taxonomy_id'), rid)).fetchone()
            if not row:
                raise NotFound('Taxonomy not found in this run')
            taxonomy.validate_coding(data, json.loads(row['definition']))
            eligible = db.execute(
                'SELECT data FROM eligibility_reviews WHERE record_id=? ORDER BY rowid DESC LIMIT 1', (record_id,)
            ).fetchone()
            if not eligible or json.loads(eligible['data'])['decision'] != 'retain':
                raise CrivoError('Retain this paper in full-text eligibility before coding it')
            latest = db.execute('SELECT id FROM codings WHERE record_id=? ORDER BY rowid DESC LIMIT 1', (record_id,)).fetchone()
            previous = latest['id'] if latest else None
            if data.get('expected_previous') != previous:
                raise Conflict('Coding changed: reload history before saving')
            saved = {**data, 'actor_type': data.get('actor_type', 'human'), 'supersedes': previous}
            db.execute('INSERT INTO codings VALUES(?,?,?,?)', (cid, record_id, stamp(), encode(saved)))
            self.event(db, rid, 'coding', {'coding_id': cid, 'record_id': record_id})
        return {'id': cid, **saved}

    def annotate(self, rid, record_id, data):
        validate_annotation(data, self.run(rid)['snapshot']['method_snapshot'])
        aid = uuid.uuid4().hex
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone():
                raise NotFound('Record not found in this run')
            if data['stage'] == 'full_text':
                eligible = db.execute(
                    'SELECT id,data FROM eligibility_reviews WHERE record_id=? ORDER BY rowid DESC LIMIT 1', (record_id,)
                ).fetchone()
                if not eligible or json.loads(eligible['data'])['decision'] != 'retain':
                    raise CrivoError('Retain this paper in full-text eligibility before detailed coding')
                if data.get('expected_eligibility') != eligible['id']:
                    raise Conflict('Eligibility changed: reload history before coding')
            latest = db.execute('SELECT id FROM annotations WHERE record_id=? ORDER BY rowid DESC LIMIT 1', (record_id,)).fetchone()
            previous = latest['id'] if latest else None
            if data.get('expected_previous') != previous:
                raise Conflict('Decision changed: reload history before saving')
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
            raise CrivoError('Full text must be PDF, XML, HTML or plain text')
        if not isinstance(content, bytes) or not 0 < len(content) <= MAX_DOCUMENT:
            raise CrivoError('Full text must be a non-empty file of at most 100 MB')
        if media_type == 'application/pdf' and not content.startswith(b'%PDF-'):
            raise CrivoError('File is not a PDF')
        if not isinstance(note, str):
            raise CrivoError('note must be text')
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM records WHERE id=? AND run_id=?', (record_id, rid)).fetchone():
                raise NotFound('Record not found in this run')
        sha = hashlib.sha256(content).hexdigest()
        target = self.files / sha
        if not target.exists():
            self.files.mkdir(parents=True, exist_ok=True)
            partial = target.with_suffix(f'.{uuid.uuid4().hex}.partial')
            partial.write_bytes(content)
            partial.replace(target)
        with self.connect() as db:
            existing = db.execute('SELECT * FROM documents WHERE record_id=? AND sha256=?', (record_id, sha)).fetchone()
            if existing:
                return {**document_view(existing), 'existing': True}
            did = uuid.uuid4().hex
            data = {'filename': name, 'media_type': media_type, 'size': len(content), 'source': source.strip(), 'note': note}
            db.execute('INSERT INTO documents VALUES(?,?,?,?,?)', (did, record_id, stamp(), sha, encode(data)))
            self.event(db, rid, 'document_attached', {'document_id': did, 'record_id': record_id, 'sha256': sha})
        return {'id': did, 'sha256': sha, **data}

    def document(self, rid, document_id):
        with self.connect() as db:
            row = db.execute(
                'SELECT d.* FROM documents d JOIN records r ON d.record_id=r.id WHERE d.id=? AND r.run_id=?', (document_id, rid)
            ).fetchone()
        if not row:
            raise NotFound('Document not found')
        try:
            content = (self.files / row['sha256']).read_bytes()
        except FileNotFoundError:
            raise CrivoError('Stored document file is missing; restore it from a backup') from None
        if hashlib.sha256(content).hexdigest() != row['sha256']:
            raise CrivoError('Stored document does not match its hash')
        return {**document_view(row), 'record_id': row['record_id']}, content

    def export(self, rid):
        run = self.run(rid)
        with self.connect() as db:
            imports = [unpack(i, 'raw') for i in db.execute('SELECT * FROM imports WHERE run_id=? ORDER BY rowid', (rid,))]
            for item in imports:
                details = db.execute('SELECT provenance,raw_pages FROM search_details WHERE import_id=?', (item['id'],)).fetchone()
                if details:
                    item['search'] = json.loads(details['provenance'])
                    item['raw_pages'] = json.loads(details['raw_pages'])
            events = [unpack(e, 'data') for e in db.execute('SELECT * FROM events WHERE run_id=? ORDER BY id', (rid,))]
        return {
            'schema_version': 1,
            'run': run,
            'records': self.records(rid),
            'filters': self.filters(rid),
            'taxonomies': self.taxonomies(rid),
            'imports': imports,
            'events': events,
            'search_report': self.search_report(rid),
        }

    def frozen_query(self, run, query_name):
        query = next((q for q in run['snapshot']['queries'] if q['name'] == query_name), None)
        if not query:
            raise NotFound('Named query not found')
        return query

    def search(self, rid, provider, query_name, count_only=False, credentials=None):
        """Run or preview a frozen query. `credentials` (e.g. {'openalex': key}) is per-request and never stored."""
        run = self.run(rid)
        if provider not in self.registry.search:
            raise CrivoError('Search provider not installed')
        query = self.frozen_query(run, query_name)
        if provider == 'openalex':
            # Plugin providers define their own sources; the built-in connector needs a structured query.
            repro.check_known_source(query)
            if query['source'] != 'openalex':
                raise CrivoError(f'Query {query_name!r} has source {query["source"]!r}; only openalex queries run with OpenAlex')
        connector = self.registry.search[provider]
        if count_only:
            # A preview: one request, no import, no event.
            if not callable(getattr(connector, 'count', None)):
                return {'count_only': True, 'run_id': rid, 'supported': False, 'reported_count': None}
            if getattr(connector, 'accepts_credentials', False):
                preview = connector.count(query, run['snapshot'], credentials=credentials)
            else:
                preview = connector.count(query, run['snapshot'])
            return {'count_only': True, 'run_id': rid, **preview}
        if getattr(connector, 'accepts_credentials', False):
            result = connector(query, run['snapshot'], credentials=credentials)
        else:
            result = connector(query, run['snapshot'])
        if isinstance(result, SearchResult):
            imported = self.import_records(rid, query['source'], query['query'], result.records, result)
            return {**imported, 'search': result.provenance}
        return self.import_records(rid, query['source'], query['query'], result)

    def import_export(
        self,
        rid,
        *,
        content=None,
        records=None,
        filename=None,
        fmt='auto',
        query_name=None,
        source=None,
        query=None,
        reported_count=None,
        executed_at=None,
        interface=None,
    ):
        """Import an export file (or a record list) with file provenance, optionally linked to a frozen query.

        Linked imports take the frozen query's source and exact text, and record the
        file hash, the reported and retrieved counts and how the search was executed.
        A count mismatch is reported as a warning; nothing is excluded or truncated.
        """
        run = self.run(rid)
        reported_count = repro.count(reported_count, 'reported_count')
        executed_at = repro.timestamp(executed_at)
        interface = repro.optional_text(interface, 'interface')
        if fmt is None:
            fmt = 'auto'
        if not isinstance(fmt, str):
            raise CrivoError('format must be text')
        if (content is None) == (records is None):
            raise CrivoError('Supply either file content or a records list')
        warnings = []
        linked = None
        if query_name is not None:
            linked = self.frozen_query(run, required(query_name, 'query_name'))
            repro.check_known_source(linked, self.registry.search)
            if source is not None and required(source, 'source') != linked['source']:
                raise CrivoError(f'source {source!r} conflicts with the frozen source {linked["source"]!r} of query {linked["name"]!r}')
            source, query = linked['source'], linked['query']
        source = required(source, 'source')
        if query is None:
            query = ''
        meta, raw = {'filename': None, 'file_sha256': None, 'file_bytes': None}, None
        if content is not None:
            meta, raw = repro.file_metadata(content, filename)
            fmt, records = self.parse_export(content, fmt)
        else:
            fmt = 'records' if fmt == 'auto' else fmt
            if not isinstance(records, list):
                raise CrivoError('records must be a list')
        retrieved = len(records)
        provenance = {
            'provider': 'file',
            'query_name': linked['name'] if linked else None,
            'format': fmt,
            **meta,
            'reported_count': reported_count,
            'retrieved_count': retrieved,
            'executed_at': executed_at,
            'interface': interface,
        }
        if reported_count is not None:
            provenance['complete'] = reported_count == retrieved
            if reported_count != retrieved:
                warnings.append(
                    f'The database reported {reported_count} results but the file holds {retrieved} records. '
                    'Check export limits (for example per-file caps) and import the remaining parts.'
                )
        result = SearchResult(records, provenance, [raw] if raw else [])
        imported = self.import_records(rid, source, query, records, result)
        return {**imported, 'source': source, 'query_name': provenance['query_name'], 'search': provenance, 'warnings': warnings}

    @staticmethod
    def parse_export(content, fmt):
        try:
            from . import formats
        except ImportError:
            formats = None
        if formats is None:
            if fmt not in ('auto', 'crivo-json'):
                raise CrivoError('Export parsers are not installed')
            try:
                records = json.loads(content.decode('utf-8-sig'))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise CrivoError('File is not a Crivo JSON record list') from None
            return 'crivo-json', records
        if fmt == 'auto':
            fmt = formats.detect(content)
            if not fmt:
                raise CrivoError('Could not detect the file format; pass one of: ' + ', '.join(formats.FORMATS))
        elif fmt not in formats.FORMATS:
            raise CrivoError('format must be auto or one of: ' + ', '.join(formats.FORMATS))
        return fmt, formats.parse(fmt, content)

    def search_log(self, rid, query_name, status, *, reported_count=None, executed_at=None, interface=None, reason=None):
        """Record a query outcome without records: executed with a count, or not executed with a reason."""
        run = self.run(rid)
        query = self.frozen_query(run, required(query_name, 'query_name'))
        repro.check_known_source(query, self.registry.search)
        if status not in repro.LOG_STATUSES:
            raise CrivoError('status must be executed or not_executed')
        reported_count = repro.count(reported_count, 'count')
        reason = repro.optional_text(reason, 'reason')
        if status == 'executed' and reported_count is None:
            raise CrivoError('An executed query needs its reported result count')
        if status == 'not_executed':
            if not reason:
                raise CrivoError('A query that was not executed needs a reason')
            if reported_count is not None:
                raise CrivoError('A query that was not executed has no result count')
        provenance = {
            'provider': 'log',
            'query_name': query['name'],
            'status': status,
            'reported_count': reported_count,
            'executed_at': repro.timestamp(executed_at),
            'interface': repro.optional_text(interface, 'interface'),
            'reason': reason,
        }
        imported = self.import_records(rid, query['source'], query['query'], [], SearchResult([], provenance, []))
        return {**imported, 'search': provenance}

    def search_report(self, rid):
        """Per-query execution status, per-source counts and source overlap after deduplication."""
        run = self.run(rid)
        queries = run['snapshot'].get('queries', [])
        by_name = {q['name']: q for q in queries}
        with self.connect() as db:
            imports = [
                dict(r)
                for r in db.execute('SELECT id,created,source,query,raw FROM imports WHERE run_id=? ORDER BY rowid', (rid,)).fetchall()
            ]
            details = {
                r['import_id']: json.loads(r['provenance'])
                for r in db.execute(
                    'SELECT s.import_id,s.provenance FROM search_details s JOIN imports i ON i.id=s.import_id WHERE i.run_id=?', (rid,)
                )
            }
            added, prior = {}, []
            for event in db.execute("SELECT kind,data FROM events WHERE run_id=? AND kind IN ('import','prior_deduplication')", (rid,)):
                data = json.loads(event['data'])
                if event['kind'] == 'prior_deduplication':
                    prior.append(data)
                elif 'import_id' in data:
                    added[data['import_id']] = data.get('added')
            rows = db.execute('SELECT id,duplicate_of FROM records WHERE run_id=?', (rid,)).fetchall()
            links = db.execute(
                'SELECT p.import_id,p.record_id FROM provenance p JOIN imports i ON i.id=p.import_id WHERE i.run_id=?', (rid,)
            ).fetchall()
        canonical = repro.canonical_map(rows)
        executions = defaultdict(list)
        unlinked, import_source = [], {}
        for item in imports:
            search = details.get(item['id'], {})
            name = search.get('query_name')
            if name not in by_name:
                # Older imports have no query_name: link them only by an exact source and query text match.
                same = [q['name'] for q in queries if q['source'] == item['source'] and q['query'] == item['query']]
                name = same[0] if len(same) == 1 else None
            received = len(json.loads(item['raw']))
            status = search.get('status', 'executed')
            execution = {
                'import_id': item['id'],
                'provider': search.get('provider', 'manual'),
                'status': status,
                'executed_at': search.get('executed_at') or search.get('started') or item['created'],
                'imported_at': item['created'],
                'reported_count': search.get('reported_count'),
                'retrieved_count': search.get('retrieved_count', received),
                'added': added.get(item['id']),
                'format': search.get('format'),
                'file_sha256': search.get('file_sha256'),
                'interface': search.get('interface'),
                'complete': search.get('complete'),
            }
            if status == 'not_executed':
                execution['reason'] = search.get('reason')
            import_source[item['id']] = by_name[name]['source'] if name else item['source']
            if name:
                executions[name].append(execution)
            else:
                unlinked.append({**execution, 'source': item['source'], 'query': item['query']})
        report_queries = []
        for q in queries:
            runs_of = executions[q['name']]
            statuses = {e['status'] for e in runs_of}
            status = 'executed' if 'executed' in statuses else 'not_executed' if 'not_executed' in statuses else 'not_recorded'
            report_queries.append(
                {
                    'name': q['name'],
                    'source': q['source'],
                    'language': q.get('language'),
                    'query': q['query'],
                    'parameters': q.get('parameters'),
                    'interface': q.get('interface'),
                    'status': status,
                    'executions': runs_of,
                }
            )
        sources_by_record = defaultdict(set)
        retrieved = defaultdict(int)
        for link in links:
            source = import_source[link['import_id']]
            retrieved[source] += 1
            sources_by_record[canonical[link['record_id']]].add(source)
        sources = {}
        for source in sorted(set(import_source.values())):
            unique = sum(1 for found in sources_by_record.values() if source in found)
            sources[source] = {'retrieved': retrieved.get(source, 0), 'unique_records': unique}
        totals = {
            'queries': len(queries),
            'executed': sum(q['status'] == 'executed' for q in report_queries),
            'not_executed': sum(q['status'] == 'not_executed' for q in report_queries),
            'not_recorded': sum(q['status'] == 'not_recorded' for q in report_queries),
            'retrieved': sum(retrieved.values()),
            'records': len(rows),
            'duplicates_linked': sum(1 for r in rows if r['duplicate_of']),
            'unique_records': len(sources_by_record),
            'prior_deduplication': {
                'imports': len(prior),
                'before': sum(p['before'] for p in prior),
                'after': sum(p['after'] for p in prior),
                'removed': sum(p['removed'] for p in prior),
            },
        }
        return {
            'run_id': rid,
            'queries': report_queries,
            'unlinked_imports': unlinked,
            'sources': sources,
            'overlap': repro.overlap(sources_by_record),
            'pairwise_overlap': repro.pairwise(sources_by_record),
            'totals': totals,
        }

    def compare_runs(self, rid, other_rid):
        """Read-only comparison of the canonical records of two runs. Never copies judgments."""
        if rid == other_rid:
            raise CrivoError('Choose a different run to compare with')
        mine, theirs = self.comparable_records(rid), self.comparable_records(other_rid)
        exact, candidates = repro.match_records([r['data'] for r in mine], [r['data'] for r in theirs])

        def view(item):
            return {key: item[key] for key in ('record_id', 'title', 'doi', 'year', 'sources')}

        found = []
        for i, (j, reason) in sorted(exact.items()):
            found.append({**view(mine[i]), 'match': {**view(theirs[j]), 'reason': reason}})
        matched_theirs = {j for j, _ in exact.values()}
        new = [view(mine[i]) for i in range(len(mine)) if i not in exact]
        missing = [view(theirs[j]) for j in range(len(theirs)) if j not in matched_theirs]
        possible = [{'record': view(mine[i]), 'other': view(theirs[j]), 'reason': 'candidate'} for i, j in candidates]
        by_source = defaultdict(lambda: {'found_again': 0, 'new': 0, 'missing': 0})
        for item in found:
            for source in item['sources']:
                by_source[source]['found_again'] += 1
        for key, items in (('new', new), ('missing', missing)):
            for item in items:
                for source in item['sources']:
                    by_source[source][key] += 1
        return {
            'run_id': rid,
            'other_run_id': other_rid,
            'counts': {
                'records': len(mine),
                'other_records': len(theirs),
                'found_again': len(found),
                'new': len(new),
                'missing': len(missing),
                'possible': len(possible),
            },
            'found_again': found,
            'new': new,
            'missing': missing,
            'possible': possible,
            'by_source': dict(sorted(by_source.items())),
        }

    def comparable_records(self, rid):
        """Canonical records of a run with the sources of every linked occurrence (duplicates folded in)."""
        run = self.run(rid)
        names = {q['name']: q['source'] for q in run['snapshot'].get('queries', [])}
        with self.connect() as db:
            rows = db.execute('SELECT id,data,duplicate_of FROM records WHERE run_id=? ORDER BY rowid', (rid,)).fetchall()
            imports = {}
            for row in db.execute(
                'SELECT i.id,i.source,s.provenance FROM imports i LEFT JOIN search_details s ON s.import_id=i.id WHERE i.run_id=?', (rid,)
            ):
                name = json.loads(row['provenance']).get('query_name') if row['provenance'] else None
                imports[row['id']] = names.get(name, row['source'])
            links = db.execute(
                'SELECT p.import_id,p.record_id FROM provenance p JOIN imports i ON i.id=p.import_id WHERE i.run_id=?', (rid,)
            ).fetchall()
        canonical = repro.canonical_map(rows)
        sources = defaultdict(set)
        for link in links:
            sources[canonical[link['record_id']]].add(imports[link['import_id']])
        result = []
        for row in rows:
            if row['id'] != canonical[row['id']]:
                continue
            data = json.loads(row['data'])
            result.append(
                {
                    'record_id': row['id'],
                    'title': data['title'],
                    'doi': data.get('doi', ''),
                    'year': data.get('year', ''),
                    'sources': sorted(sources[row['id']]),
                    'data': data,
                }
            )
        return result

    def backup(self, destination):
        """Write a consistent copy of the database and its full-text files while Crivo may be running."""
        target = Path(destination)
        if target.exists():
            raise CrivoError('Backup destination already exists')
        target.parent.mkdir(parents=True, exist_ok=True)
        source = sqlite3.connect(self.path)
        copy = sqlite3.connect(target)
        try:
            with copy:
                source.backup(copy)
        finally:
            copy.close()
            source.close()
        files = 0
        if self.files.is_dir():
            out = target.with_name(target.name + '.documents')
            out.mkdir()
            for item in self.files.iterdir():
                if not item.name.endswith('.partial'):
                    shutil.copy2(item, out / item.name)
                    files += 1
        return {'database': str(target), 'documents': files, 'schema_version': SCHEMA_VERSION}
