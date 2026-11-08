"""Post-search keyword filters: deterministic, reversible screening aids, never deletions.

A record whose searched fields are incomplete and that mentions no term is "unverifiable"
and stays in the queue: missing information is uncertainty, not exclusion.
"""

import re
import unicodedata
from functools import lru_cache

from .errors import CrivoError

MODES = ('keep', 'drop')
MAX_TERMS = 200


def fold(text):
    """Case-, width- and accent-insensitive form used on both terms and record text."""
    decomposed = unicodedata.normalize('NFKD', unicodedata.normalize('NFKC', text).casefold())
    return ''.join(c for c in decomposed if not unicodedata.combining(c))


@lru_cache(maxsize=1024)
def pattern(term):
    prefix = term.endswith('*')
    words = fold(term.rstrip('*')).split()
    body = r'\s+'.join(re.escape(w) for w in words)
    return re.compile(r'(?<!\w)' + body + (r'\w*' if prefix else r'(?!\w)'))


def validate(definition):
    if not isinstance(definition, dict):
        raise CrivoError('filter must be an object')
    name = definition.get('name')
    if not isinstance(name, str) or not name.strip():
        raise CrivoError('filter.name must be non-empty text')
    terms = definition.get('terms')
    if not isinstance(terms, list) or not 0 < len(terms) <= MAX_TERMS:
        raise CrivoError(f'filter.terms must list 1–{MAX_TERMS} terms')
    cleaned = []
    for term in terms:
        if not isinstance(term, str) or not term.strip().rstrip('*').strip():
            raise CrivoError('Each filter term must be non-empty text')
        cleaned.append(' '.join(term.split()))
    fields = definition.get('fields', ['title', 'abstract'])
    if not isinstance(fields, list) or not fields or not all(isinstance(f, str) and f.strip() for f in fields):
        raise CrivoError('filter.fields must list record fields, e.g. ["title", "abstract"]')
    mode = definition.get('mode', 'keep')
    if mode not in MODES:
        raise CrivoError('filter.mode must be "keep" (keep records that mention a term) or "drop"')
    return {
        'name': name.strip(),
        'terms': list(dict.fromkeys(cleaned)),
        'fields': list(dict.fromkeys(f.strip() for f in fields)),
        'mode': mode,
    }


def evaluate(definition, record):
    """Return {'outcome': kept|filtered_out|unverifiable, 'mentions': [...], 'missing': [...]}."""
    texts = {field: record.get(field) for field in definition['fields']}
    missing = [field for field, value in texts.items() if not (isinstance(value, str | int) and str(value).strip())]
    folded = {field: fold(str(value)) for field, value in texts.items() if field not in missing}
    mentions = [term for term in definition['terms'] if any(pattern(term).search(text) for text in folded.values())]
    mentioned = bool(mentions)
    if not mentioned and missing:
        outcome = 'unverifiable'
    elif mentioned == (definition['mode'] == 'keep'):
        outcome = 'kept'
    else:
        outcome = 'filtered_out'
    return {'outcome': outcome, 'mentions': mentions, 'missing': missing}
