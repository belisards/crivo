"""Web of Science exports: "Tab delimited file" and "Plain text file" (also used by SciELO Citation Index)."""

import re

from .common import record, require_titles

PLAIN_TAG = re.compile(r'^([A-Z][A-Z0-9])(?: (.*))?$')
LIST_TAGS = {'AU', 'AF', 'BA', 'BF', 'CA', 'GP', 'BE', 'CR', 'C1', 'C3', 'EM', 'RI', 'OI'}


def convert(fields):
    f = {tag: value.strip() for tag, value in fields.items()}
    return record(
        fields,
        title=f.get('TI', ''),
        abstract=f.get('AB', ''),
        authors=f.get('AF', '') or f.get('AU', ''),
        year=f.get('PY', '') or f.get('EA', ''),
        doi=f.get('DI', ''),
        url='',
        venue=f.get('SO', ''),
        type=f.get('DT', '') or f.get('PT', ''),
        language=f.get('LA', ''),
        keywords=f.get('DE', ''),
        source_id=f.get('UT', ''),
    )


def parse_tab(text):
    lines = text.split('\n')
    header = [cell.strip() for cell in lines[0].rstrip('\r').split('\t')]
    while header and not header[-1]:
        header.pop()
    if 'TI' not in header or not all(re.fullmatch(r'[A-Z][A-Z0-9]', cell) for cell in header):
        raise ValueError('Web of Science tab file must start with a header of two-letter field tags including TI')
    out = []
    for number, line in enumerate(lines[1:], 2):
        line = line.rstrip('\r')
        if not line.strip():
            continue
        cells = line.split('\t')
        if any(cell.strip() for cell in cells[len(header) :]):
            raise ValueError(f'Web of Science tab row {number} has {len(cells)} columns but the header has {len(header)}')
        cells += [''] * (len(header) - len(cells))
        out.append((number, convert(dict(zip(header, cells, strict=False)))))
    if not out:
        raise ValueError('Web of Science tab file has no records')
    return require_titles(out, 'Web of Science tab rows')


def finish(tags):
    return {tag: ('; ' if tag in LIST_TAGS else ' ').join(v for v in values if v) for tag, values in tags.items()}


def parse_plain(text):
    out, tags, last, start = [], None, None, 0
    for number, line in enumerate(text.split('\n'), 1):
        line = line.rstrip('\r')
        if not line.strip():
            continue
        if line.startswith('   '):
            if tags is None or last is None:
                raise ValueError(f'Web of Science plain text line {number} is a continuation outside a record')
            tags[last].append(line.strip())
            continue
        match = PLAIN_TAG.match(line)
        if not match:
            raise ValueError(f'Web of Science plain text line {number} is not a valid tag line')
        tag, value = match.group(1), (match.group(2) or '').strip()
        if tag == 'EF':
            break
        if tags is None:
            if tag in ('FN', 'VR'):
                continue
            if tag == 'ER':
                raise ValueError(f'Web of Science plain text line {number} has ER outside a record')
            tags, start = {}, number
        if tag == 'ER':
            out.append((len(out) + 1, convert(finish(tags))))
            tags, last = None, None
            continue
        tags.setdefault(tag, []).append(value)
        last = tag
    if tags is not None:
        raise ValueError(f'Web of Science plain text record starting at line {start} has no ER line')
    if not out:
        raise ValueError('Web of Science plain text file has no records')
    return require_titles(out, 'Web of Science plain text records')
