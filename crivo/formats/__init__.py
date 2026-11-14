"""Offline parsers for bibliographic database exports (Scopus, Web of Science, SciELO CI, RIS, Crivo JSON).

These parsers never contact any service. They turn a file the user exported from a database website into
Crivo records. Every row must produce a record: a row without a title raises ValueError, it is never skipped.
"""

import csv
import json
import re

from . import ris, scopus, wos
from .common import require_titles


def parse_crivo_json(text):
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f'Malformed JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}') from None
    if isinstance(data, dict):
        data = data.get('records')
    if not isinstance(data, list):
        raise ValueError('Crivo JSON must be an array of records or an object with a "records" array')
    bad = [str(i) for i, item in enumerate(data, 1) if not isinstance(item, dict)]
    if bad:
        raise ValueError(f'Crivo JSON records that are not objects: {", ".join(bad[:20])}')
    has_title = lambda item: isinstance(item.get('title'), str) and item['title'].strip()  # noqa: E731
    return require_titles([(i, item if has_title(item) else {}) for i, item in enumerate(data, 1)], 'Crivo JSON records')


FORMATS = {
    'ris': ris.parse,
    'scopus-csv': scopus.parse,
    'wos-tab': wos.parse_tab,
    'wos-plain': wos.parse_plain,
    'crivo-json': parse_crivo_json,
}


def decode(data):
    """Decode export bytes: UTF-8 (with or without BOM) or UTF-16 (BOM, or LE without BOM)."""
    if isinstance(data, str):
        return data.lstrip('﻿')
    if not isinstance(data, bytes | bytearray):
        raise ValueError('Import data must be bytes')
    data = bytes(data)
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        encoding = 'utf-16'
    elif len(data) >= 4 and data[1] == 0 and data[3] == 0 and data[0] != 0:
        encoding = 'utf-16-le'
    else:
        encoding = 'utf-8-sig'
    try:
        return data.decode(encoding).lstrip('﻿')
    except UnicodeDecodeError as exc:
        raise ValueError(f'Import file is not valid {encoding.upper()} text (byte {exc.start}); re-export it as UTF-8') from None


def parse(fmt, data):
    """Parse export bytes in format `fmt` and return a list of Crivo record dicts."""
    if fmt not in FORMATS:
        raise ValueError(f'Unknown import format {fmt!r}; expected one of: {", ".join(FORMATS)}')
    text = decode(data)
    if not text.strip():
        raise ValueError('Import file is empty')
    return FORMATS[fmt](text)


def detect(data):
    """Best-effort format detection. Returns a FORMATS key or None."""
    try:
        text = decode(data).lstrip()
    except ValueError:
        return None
    first = text.split('\n', 1)[0].rstrip('\r')
    if text[:1] in ('[', '{'):
        return 'crivo-json'
    if re.match(r'TY  -', first):
        return 'ris'
    cells = [cell.strip() for cell in first.split('\t')]
    if len(cells) > 1 and 'TI' in cells and ('PT' in cells or 'UT' in cells):
        return 'wos-tab'
    if first.startswith(('FN ', 'PT ')):
        return 'wos-plain'
    try:
        header = {cell.strip().strip('"') for cell in next(csv.reader([first]), [])}
    except csv.Error:
        return None
    if {'Authors', 'Title'} <= header and header & {'EID', 'Source title'}:
        return 'scopus-csv'
    return None
