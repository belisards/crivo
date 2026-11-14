"""Shared helpers for offline bibliographic export parsers."""

import re

UT_DATABASES = {'WOS': 'wos', 'SCIELO': 'scielo_ci'}


def clean(value):
    return ' '.join(str(value or '').split())


def year(value):
    match = re.search(r'\d{4}', str(value or ''))
    return match.group(0) if match else ''


def doi(value):
    return re.sub(r'^(https?://(dx\.)?doi\.org/|doi:\s*)', '', clean(value), flags=re.I).lower()


def ut_database(source_id):
    prefix, sep, _ = str(source_id or '').partition(':')
    return UT_DATABASES.get(prefix.strip().upper(), '') if sep else ''


def record(raw, **fields):
    """Build a Crivo record with the shared normalized keys; every value is text."""
    out = {key: clean(fields.get(key)) for key in ('title', 'abstract', 'authors', 'venue', 'type', 'language', 'keywords')}
    out.update(
        year=year(fields.get('year')),
        doi=doi(fields.get('doi')),
        url=clean(fields.get('url')),
        source_id=clean(fields.get('source_id')),
        source_database=fields.get('source_database') or ut_database(fields.get('source_id')),
        raw={str(k): str(v) for k, v in raw.items()},
    )
    return out


def require_titles(records, label):
    """Raise when any record lacks a title. `records` holds (position, record) pairs."""
    missing = [str(pos) for pos, rec in records if not rec.get('title')]
    if missing:
        raise ValueError(f'{label} without title: {", ".join(missing[:20])}{" ..." if len(missing) > 20 else ""}')
    return [rec for _, rec in records]
