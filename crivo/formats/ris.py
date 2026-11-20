"""RIS tagged format (exported by Scopus, Web of Science, SciELO and reference managers)."""

import re

from .common import record, require_titles

TAG = re.compile(r'^([A-Z][A-Z0-9])  -(?: (.*))?$')


def first(tags, *names):
    return next((tags[name][0] for name in names if tags.get(name) and tags[name][0].strip()), '')


def database(tags, source_id):
    db = first(tags, 'DB', 'DP').lower()
    for needle, name in (('scopus', 'scopus'), ('scielo', 'scielo_ci'), ('web of science', 'wos')):
        if needle in db:
            return name
    return 'scopus' if source_id.startswith('2-s2.0-') else ''


def convert(tags):
    url = first(tags, 'UR', 'L2')
    eid = re.search(r'eid=(2-s2\.0-\d+)', url)
    source_id = first(tags, 'ID', 'AN') or (eid.group(1) if eid else '')
    return record(
        {tag: '\n'.join(values) for tag, values in tags.items()},
        title=first(tags, 'TI', 'T1', 'CT', 'BT'),
        abstract=first(tags, 'AB', 'N2'),
        authors='; '.join(v.strip() for tag in ('AU', 'A1') for v in tags.get(tag, []) if v.strip()),
        year=first(tags, 'PY', 'Y1', 'DA'),
        doi=first(tags, 'DO'),
        url=url,
        venue=first(tags, 'JO', 'JF', 'T2', 'JA', 'J2'),
        language=first(tags, 'LA'),
        type=first(tags, 'TY'),
        keywords='; '.join(v.strip() for v in tags.get('KW', []) if v.strip()),
        source_id=source_id,
        source_database=database(tags, source_id),
    )


def parse(text):
    out, tags, last, start = [], None, None, 0
    for number, line in enumerate(text.split('\n'), 1):
        line = line.rstrip('\r')
        match = TAG.match(line)
        if not match:
            if not line.strip():
                continue
            if tags is None or last is None:
                raise ValueError(f'RIS line {number} is outside a record or is not a valid tag line')
            tags[last][-1] = f'{tags[last][-1]} {line.strip()}'.strip()
            continue
        tag, value = match.group(1), (match.group(2) or '').strip()
        if tag == 'TY':
            if tags is not None:
                raise ValueError(f'RIS record starting at line {start} has no ER line before line {number}')
            tags, last, start = {'TY': [value]}, 'TY', number
        elif tags is None:
            raise ValueError(f'RIS line {number} has tag {tag} before any TY line')
        elif tag == 'ER':
            out.append((len(out) + 1, convert(tags)))
            tags, last = None, None
        else:
            tags.setdefault(tag, []).append(value)
            last = tag
    if tags is not None:
        raise ValueError(f'RIS record starting at line {start} has no ER line')
    if not out:
        raise ValueError('RIS input has no records')
    return require_titles(out, 'RIS records')
