"""Bounded OpenAlex Works search. Never silently imports an incomplete retrieval."""

import json
import os
import time
from datetime import UTC, datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import __version__
from .search import SearchResult

ENDPOINT = 'https://api.openalex.org/works'
PARAMETERS = {'filter', 'sort', 'search_field', 'per_page', 'max_pages', 'max_results'}
# search_field -> OpenAlex filter name; 'search' uses the plain full-text `search` parameter.
SEARCH_FIELDS = {
    'search': None,
    'title_and_abstract': 'title_and_abstract.search',
    'title': 'title.search',
    'abstract': 'abstract.search',
}


def abstract_text(index):
    if not isinstance(index, dict):
        return ''
    words = {}
    for word, positions in index.items():
        if not isinstance(word, str) or not isinstance(positions, list):
            raise ValueError('OpenAlex returned a malformed abstract index')
        for position in positions:
            if not isinstance(position, int) or not 0 <= position <= 100000:
                raise ValueError('OpenAlex returned an invalid abstract position')
            words[position] = word
    return ' '.join(words[p] for p in sorted(words))


def normalize(work):
    if not isinstance(work, dict) or not isinstance(work.get('id'), str):
        raise ValueError('OpenAlex returned a record without an ID')
    return {
        'title': work.get('title') or work.get('display_name') or '[Untitled OpenAlex work]',
        'abstract': abstract_text(work.get('abstract_inverted_index')),
        'authors': '; '.join(a.get('author', {}).get('display_name') or '' for a in work.get('authorships', []) if isinstance(a, dict)),
        'year': work.get('publication_year') or '',
        'doi': work.get('doi') or '',
        'url': work['id'],
        'openalex_id': work['id'],
        'publication_date': work.get('publication_date'),
        'type': work.get('type'),
        'language': work.get('language'),
    }


def resolve_key(credentials=None):
    """Return (key, source). A request credential wins over OPENALEX_API_KEY. Never logs or returns the key in errors."""
    if credentials is not None and not isinstance(credentials, dict):
        raise ValueError('Search credentials must be a mapping of provider to key')
    supplied = (credentials or {}).get('openalex')
    if isinstance(supplied, str) and supplied.strip():
        key, source = supplied.strip(), 'request'
    else:
        key = os.environ.get('OPENALEX_API_KEY', '').strip()
        source = 'environment' if key else 'none'
    if any(ord(char) < 32 or ord(char) == 127 for char in key):
        raise ValueError('The OpenAlex API key contains control characters or line breaks; nothing was requested.')
    return key, source


class OpenAlex:
    # Store.search passes per-request credentials only to connectors that declare this.
    accepts_credentials = True

    def __init__(self, fetch=None, sleep=time.sleep):
        self.fetch = fetch or self.fetch_json
        self.sleep = sleep

    @staticmethod
    def fetch_json(url, headers):
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            return json.load(response)

    def request(self, url, headers):
        for attempt in range(3):
            try:
                return self.fetch(url, headers)
            except HTTPError as exc:
                code = exc.code
                retry = exc.headers.get('Retry-After', '2') if exc.headers else '2'
                exc.close()
                if code in (429, 500, 502, 503, 504) and attempt < 2:
                    try:
                        delay = max(1, float(retry))
                    except ValueError:
                        delay = 2 ** (attempt + 1)
                    if delay <= 30:
                        self.sleep(delay)
                        continue
                if code in (401, 403):
                    raise ValueError(
                        'OpenAlex authentication failed. Check the OpenAlex API key in your account settings '
                        'or OPENALEX_API_KEY; nothing was imported.'
                    ) from None
                if code == 429:
                    raise ValueError('OpenAlex rate/budget limit reached. Wait before retrying; nothing was imported.') from None
                raise ValueError(f'OpenAlex request failed (HTTP {code}); nothing was imported.') from None
            except (URLError, TimeoutError, OSError, json.JSONDecodeError):
                raise ValueError('OpenAlex connection or response error; nothing was imported.') from None

    def prepare(self, query):
        """Validate a frozen query and build request parameters. Never touches the network."""
        if query.get('source') != 'openalex':
            raise ValueError('The OpenAlex connector requires query source=openalex')
        text = query.get('query')
        if not isinstance(text, str) or not text.strip():
            raise ValueError('OpenAlex query must be non-empty text')
        options = query.get('parameters', {})
        if not isinstance(options, dict) or set(options) - PARAMETERS:
            raise ValueError('OpenAlex supports filter, sort, search_field, per_page, max_pages and max_results parameters only')
        limits = {'per_page': (100, 100), 'max_pages': (10, 100), 'max_results': (1000, 10000)}
        parsed = {}
        for name, (default, upper) in limits.items():
            value = options.get(name, default)
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= upper:
                raise ValueError(f'{name} must be an integer between 1 and {upper}')
            parsed[name] = value
        for name in ('filter', 'sort'):
            if name in options and not isinstance(options[name], str):
                raise ValueError(f'OpenAlex {name} must be text')
        field = options.get('search_field', 'search')
        if field not in SEARCH_FIELDS:
            raise ValueError('search_field must be one of: ' + ', '.join(SEARCH_FIELDS))
        params = {'per_page': parsed['per_page']}
        user_filter = (options.get('filter') or '').strip()
        if field == 'search':
            params['search'] = text
            if user_filter:
                params['filter'] = user_filter
        else:
            if ',' in text:
                raise ValueError(
                    f'OpenAlex filter values use commas to separate filters, so a {field} query cannot contain a comma. '
                    'Use AND, OR and NOT in the boolean query instead.'
                )
            params['filter'] = ','.join(part for part in (user_filter, f'{SEARCH_FIELDS[field]}:{text.strip()}') if part)
        if options.get('sort'):
            params['sort'] = options['sort']
        return params, parsed, field

    def headers(self, credentials=None):
        key, source = resolve_key(credentials)
        headers = {'User-Agent': f'Crivo/{__version__} (local literature review)', 'Accept': 'application/json'}
        if key:
            headers['Authorization'] = 'Bearer ' + key
        return headers, source

    @staticmethod
    def reported(data):
        if not isinstance(data, dict) or not isinstance(data.get('results'), list) or not isinstance(data.get('meta'), dict):
            raise ValueError('OpenAlex returned malformed results; nothing was imported.')
        count = data['meta'].get('count')
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise ValueError('OpenAlex returned an invalid result count')
        return count

    def count(self, query, config, credentials=None):
        """Preview the reported result count with one single-record request. Imports nothing."""
        params, _, field = self.prepare(query)
        headers, source = self.headers(credentials)
        request_params = {**params, 'per_page': 1}
        count = self.reported(self.request(ENDPOINT + '?' + urlencode(request_params), headers))
        return {
            'provider': 'openalex',
            'query_name': query.get('name'),
            'search_field': field,
            'parameters': request_params,
            'reported_count': count,
            'credential_source': source,
            'checked': datetime.now(UTC).isoformat(),
        }

    def __call__(self, query, config, credentials=None):
        params, parsed, field = self.prepare(query)
        headers, source = self.headers(credentials)
        cursor, seen_cursors, seen_ids = '*', set(), set()
        records, pages = [], []
        total = None
        started = datetime.now(UTC).isoformat()
        for _ in range(parsed['max_pages']):
            if cursor in seen_cursors:
                raise ValueError('OpenAlex repeated a cursor; nothing was imported.')
            seen_cursors.add(cursor)
            request_params = {**params, 'cursor': cursor}
            url = ENDPOINT + '?' + urlencode(request_params)
            data = self.request(url, headers)
            count = self.reported(data)
            if total is None:
                total = count
            if count != total:
                raise ValueError('OpenAlex result count changed during retrieval. Retry in a new execution.')
            if total > parsed['max_results'] or total > parsed['per_page'] * parsed['max_pages']:
                raise ValueError(
                    f'OpenAlex reports {total} results, exceeding the frozen retrieval limits. '
                    'Narrow the query or create a run with higher limits; nothing was imported.'
                )
            pages.append({'request': request_params, 'response': data})
            for raw in data['results']:
                record = normalize(raw)
                if record['openalex_id'] in seen_ids:
                    raise ValueError('OpenAlex repeated a work across pages; nothing was imported.')
                seen_ids.add(record['openalex_id'])
                records.append(record)
            if len(records) > total:
                raise ValueError('OpenAlex returned more records than its declared count')
            if len(records) == total:
                return SearchResult(
                    records,
                    {
                        'provider': 'openalex',
                        'endpoint': ENDPOINT,
                        'query_name': query['name'],
                        'search_field': field,
                        'parameters': params,
                        'limits': parsed,
                        'started': started,
                        'finished': datetime.now(UTC).isoformat(),
                        'pages': len(pages),
                        'reported_count': total,
                        'retrieved_count': len(records),
                        'complete': True,
                        'credential_source': source,
                    },
                    pages,
                )
            cursor = data['meta'].get('next_cursor')
            if not cursor or not data['results']:
                raise ValueError('OpenAlex ended before all records were retrieved; nothing was imported.')
            if source == 'none':
                raise ValueError(
                    'OpenAlex cursor pagination requires an API key. Add your OpenAlex API key in your account settings, '
                    'or set OPENALEX_API_KEY locally; nothing was imported.'
                )
            self.sleep(1)
        raise ValueError('OpenAlex page limit reached; nothing was imported.')
