"""Search reproduction helpers: structured queries, export-file metadata and run comparison.

Pure functions only. Persistence stays in core.Store; network access stays in connectors.
"""

import base64
import hashlib
from datetime import datetime
from itertools import combinations
from pathlib import Path

from .dedupe import classify, doi, title
from .errors import CrivoError

# Source ids for structured queries. Only OpenAlex has a built-in network connector;
# the others are reproduced by importing export files or logging the execution.
KNOWN_SOURCES = ('openalex', 'scopus', 'wos', 'scielo_ci', 'manual')
LOG_STATUSES = ('executed', 'not_executed')
MAX_IMPORT_FILE = 50_000_000


def validate_query_fields(query):
    """Type-check the optional structured fields. Free-text sources stay valid for old runs."""
    for key in ('language', 'interface'):
        if key in query and not isinstance(query[key], str):
            raise CrivoError(f'query.{key} must be text')
    if 'parameters' in query and not isinstance(query['parameters'], dict):
        raise CrivoError('query.parameters must be an object')


def check_known_source(query, extra=()):
    """Raise a clear error when a frozen query cannot be executed or linked by source id."""
    allowed = set(KNOWN_SOURCES) | set(extra)
    if query['source'] not in allowed:
        raise CrivoError(
            f'Query {query["name"]!r} has source {query["source"]!r}, which is not a known source id '
            f'({", ".join(KNOWN_SOURCES)}). Frozen runs are never rewritten: create a new run version '
            'whose query uses a known source id.'
        )


def count(value, name):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise CrivoError(f'{name} must be a whole number of at least 0')
    return value


def timestamp(value, name='executed_at'):
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise CrivoError(f'{name} must be an ISO 8601 date or date-time')
    try:
        datetime.fromisoformat(value.strip())
    except ValueError:
        raise CrivoError(f'{name} must be an ISO 8601 date or date-time') from None
    return value.strip()


def optional_text(value, name):
    if value is None:
        return None
    if not isinstance(value, str):
        raise CrivoError(f'{name} must be text')
    return value.strip() or None


def file_metadata(content, filename):
    """Hash, size, basename and a faithful raw copy of an export file."""
    if not isinstance(content, bytes) or not 0 < len(content) <= MAX_IMPORT_FILE:
        raise CrivoError('Import file must be non-empty and at most 50 MB')
    try:
        raw = {'file': content.decode('utf-8'), 'encoding': 'utf-8'}
    except UnicodeDecodeError:
        raw = {'file': base64.b64encode(content).decode('ascii'), 'encoding': 'base64'}
    meta = {
        'filename': Path(filename).name if filename else None,
        'file_sha256': hashlib.sha256(content).hexdigest(),
        'file_bytes': len(content),
    }
    return meta, raw


def canonical_map(rows):
    """Map each record id to its canonical id by following duplicate links."""
    parent = {row['id']: row['duplicate_of'] for row in rows}

    def root(rid):
        seen = set()
        while parent.get(rid) and rid not in seen:
            seen.add(rid)
            rid = parent[rid]
        return rid

    return {rid: root(rid) for rid in parent}


def overlap(sources_by_record):
    """Count canonical records per exact source combination, largest combinations first."""
    groups = {}
    for sources in sources_by_record.values():
        key = tuple(sorted(sources))
        if key:
            groups[key] = groups.get(key, 0) + 1
    rows = [{'sources': list(key), 'records': n} for key, n in groups.items()]
    return sorted(rows, key=lambda r: (-len(r['sources']), r['sources']))


def pairwise(sources_by_record):
    """Records shared by each pair of sources (a record in three sources counts for every pair)."""
    counts = {}
    for sources in sources_by_record.values():
        for pair in combinations(sorted(sources), 2):
            counts[pair] = counts.get(pair, 0) + 1
    return [{'sources': list(pair), 'records': n} for pair, n in sorted(counts.items())]


def match_records(mine, theirs):
    """Conservative cross-run matching with dedupe.classify.

    Returns (exact, candidates): exact maps a record index in `mine` to (index in
    `theirs`, reason); candidates lists (mine index, theirs index) similar-title
    pairs among unmatched records. Candidates are never treated as matches.
    """
    by_doi, by_title = {}, {}
    for j, item in enumerate(theirs):
        if doi(item.get('doi')):
            by_doi.setdefault(doi(item.get('doi')), []).append(j)
        by_title.setdefault(title(item['title']), []).append(j)
    exact = {}
    for i, item in enumerate(mine):
        options = by_doi.get(doi(item.get('doi')), []) if doi(item.get('doi')) else []
        options = options + [j for j in by_title.get(title(item['title']), []) if j not in options]
        for j in options:
            reason = classify(item, theirs[j])
            if reason in ('exact_doi', 'exact_title_year'):
                exact[i] = (j, reason)
                break
    candidates = []
    used = {j for j, _ in exact.values()}
    rest = [j for j in range(len(theirs)) if j not in used]
    for i, item in enumerate(mine):
        if i in exact:
            continue
        for j in rest:
            if classify(item, theirs[j]) == 'candidate':
                candidates.append((i, j))
    return exact, candidates
