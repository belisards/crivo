# OpenAlex connector

Crivo searches the fixed HTTPS `/works` endpoint with the frozen query's `query`.
It supports explicit `filter` and `sort` strings, a `search_field`, plus
per_page (1–100), max_pages (1–100), and max_results (1–10,000) safety bounds.
Other provider parameters are rejected. No custom endpoint or embedded API key
is accepted. This is keyword search, not semantic search or bulk harvesting.

The connector sends an API key in an Authorization header. It uses a per-request
key when the caller supplies one, otherwise `OPENALEX_API_KEY` from the process
environment. The CLI and the local server use the environment only: set the
variable before starting them. Core never stores keys. A hosting application may
pass a per-request key (for example, one each user saves in their account) by
overriding the handler's `search_credentials()` method, which returns
`{'openalex': key}`; `Store.search(..., credentials=...)` accepts the same mapping.
A request key takes precedence over the environment. Keys are stripped of
surrounding whitespace; a key with control characters or line breaks is rejected.
Keys never enter provenance, raw pages, events, exports, request URLs or error
messages. Provenance records only `credential_source`: `request`, `environment`
or `none`. Respect your OpenAlex account's own plan/budget;
Crivo does not buy credits or enable a paid plan.

## Search fields

`parameters.search_field` selects where OpenAlex matches the query:

| Value | Request |
|---|---|
| `search` (default) | `search=<query>`, the previous behavior |
| `title_and_abstract` | `filter=title_and_abstract.search:<query>` and no `search` parameter |
| `title` | `filter=title.search:<query>` |
| `abstract` | `filter=abstract.search:<query>` |

For the three filter modes, the search filter is appended to the query's own
`filter` with a comma, for example
`from_publication_date:2020-01-01,title_and_abstract.search:a AND b`. OpenAlex
uses commas to separate filters, so a query text with a comma is rejected for
these modes before any request; write the boolean query with AND, OR and NOT.
Provenance records `search_field` and the effective `parameters` (including the
merged `filter`). The API key is never part of them.

```json
{"name": "oa-en", "source": "openalex", "language": "en",
 "query": "(recommendation OR ranking) AND political",
 "parameters": {"search_field": "title_and_abstract",
                "filter": "from_publication_date:2020-01-01,to_publication_date:2026-11-01"}}
```

## Count preview

`crivo search RUN openalex QUERY --count-only` (or `count_only: true` on
`POST /api/runs/RUN/search`) sends one request with `per_page=1` and returns
`{reported_count, parameters, search_field, checked}`. It creates no import and no
event, so it is safe for checking a strategy against limits before a run. The same
retry and authentication rules apply.

## Retrieval behavior

Start with cursor `*`, follow next_cursor, and compare the retrieved count with
the reported total. Stop with an explicit error on repeated cursors/IDs, changed
counts, early termination, limits or missing pagination credentials. Nothing is
imported unless the whole bounded retrieval succeeds. Successful zero-result
searches still have an import and provenance record. Failed retrievals may have
made API calls but create no import; retrying repeats those requests.

A successful export preserves raw response pages, cursor/request parameters,
timestamps, filters, limits, counts and normalized records. Abstracts are rebuilt
from inverted indexes; missing abstracts remain empty, never inferred.

Pagination is paced at one request/second. Transient 429/5xx responses receive at
most two retries; numeric Retry-After up to 30 seconds is honored. Longer waits
abort rather than ignoring the server's request. Other network/API failures are
reported without including request headers or credentials.

## Official API references checked 2026-11-08

[Authentication](https://help.openalex.org/api/authentication/) documents API-key
handling and the key requirement for later cursor pages.
[Pagination](https://help.openalex.org/api/paging/) specifies the supported
100-record page maximum. The connector uses that supported limit, not the
legacy 200-record behavior. Account quotas can change; consult these sources.

Tests mock pagination, normalization, rate limits, completeness, credential
redaction, search-field filters and count previews. A separate keyless live smoke retrieved one DOI-filtered work; it did
not use credentials or execute a research collection.
