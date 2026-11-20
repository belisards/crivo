"""Scopus CSV export ("CSV" with citation, bibliographic and abstract fields)."""

import csv
import io

from .common import record, require_titles

NO_ABSTRACT = '[no abstract available]'


def parse(text):
    try:
        reader = csv.reader(io.StringIO(text, newline=''))
        header = [cell.strip().lstrip('﻿').strip('"').strip() for cell in next(reader, [])]
        if 'Title' not in header:
            raise ValueError('Scopus CSV header must contain a Title column')
        out = []
        for number, cells in enumerate(reader, 2):
            if not any(cell.strip() for cell in cells):
                continue
            if any(cell.strip() for cell in cells[len(header) :]):
                raise ValueError(f'Scopus CSV row {number} has {len(cells)} columns but the header has {len(header)}')
            row = dict(zip(header, cells + [''] * (len(header) - len(cells)), strict=False))
            get = row.get
            abstract = get('Abstract', '').strip()
            out.append(
                (
                    number,
                    record(
                        row,
                        title=get('Title'),
                        abstract='' if abstract.lower() == NO_ABSTRACT else abstract,
                        authors=get('Authors'),
                        year=get('Year'),
                        doi=get('DOI'),
                        url=get('Link'),
                        venue=get('Source title'),
                        type=get('Document Type'),
                        language=get('Language of Original Document'),
                        keywords=get('Author Keywords'),
                        source_id=get('EID'),
                        source_database='scopus',
                    ),
                )
            )
    except csv.Error as exc:
        raise ValueError(f'Malformed Scopus CSV: {exc}') from None
    if not out:
        raise ValueError('Scopus CSV has no records')
    return require_titles(out, 'Scopus CSV rows')
