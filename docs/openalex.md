# OpenAlex connector

Crivo searches the fixed HTTPS `/works` endpoint with the frozen query's `query`
as OpenAlex `search`. It supports explicit `filter` and `sort` strings, plus
per_page (1–100), max_pages (1–100), and max_results (1–10,000) safety bounds.
Other provider parameters are rejected. No custom endpoint or embedded API key
is accepted. This is keyword search, not semantic search or bulk harvesting.

The connector reads `OPENALEX_API_KEY` only from the process environment and sends
it in an Authorization header. Keys never enter provenance, request URLs or error
messages. Set the variable before starting the local server. The application
has no form that stores the key. Respect your OpenAlex account's own plan/budget;
Crivo does not buy credits or enable a paid plan.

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

Tests mock pagination, normalization, rate limits, completeness and credential
redaction. A separate keyless live smoke retrieved one DOI-filtered work; it did
not use credentials or execute a research collection.
