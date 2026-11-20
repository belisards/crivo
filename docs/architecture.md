# Local core and downstream applications

This package owns the review domain and local adapters. It has no account model,
login routes, invitation management, promotional website, production deployment
or application-specific imports. The only built-in provider is OpenAlex.

- `core.py`: SQLite transactions, frozen runs, provenance and annotation history.
- `dedupe.py`: conservative matching, without destructive record deletion.
- `plugins.py`: methods and search registry, with explicit installed extensions.
- `search.py`: provider-neutral SearchResult carrying records and retrieval evidence.
- `openalex.py`: bounded Works queries, normalization and cursor pagination.
- `server.py`, `cli.py`: local browser/API and JSON command adapters.
- `static/`: bilingual local review interface, without accounts or landing pages.

## Data model

Runs freeze full configs/method manifests; imports preserve normalized/raw input;
records have stable IDs and reversible links; provenance links every source
occurrence; annotations preserve superseded judgments; events audit operations.
`documents` link full-text files to records; contents live in a content-addressed
directory beside the database, so back it up together with the SQLite file.
`filters` stores keyword filter definitions and their active state; outcomes
are computed on read (`filters.py`), never stored, so they cannot drift from the data.
`search_details` adds request parameters, raw response pages and completeness to
search imports. This additive table opens existing schema-1 review databases
without rewriting records, criteria or decisions. Old imports remain readable.

No account tables are created by the core. Existing unrelated tables in a reused
database are neither used nor dropped. Prefer distinct database files per product.
The schema is versioned with SQLite's `user_version`. `MIGRATIONS` in `core.py`
is an append-only list; opening a database applies the missing steps in order and
refuses a database written by a newer Crivo. The database uses WAL mode, so keep
the `-wal`/`-shm` files with it, or use `crivo backup` for a consistent copy.

Domain errors (`crivo.errors`) subclass `ValueError`: `NotFound` maps to HTTP 404,
`Conflict` to 409, other `CrivoError`s to 400.

Direct database access can bypass application immutability; hashes are not signed
attestations. Local reviewer/actor fields are declared identities.

## Python extension contract

Install trusted Python packages exposing `crivo.plugins` entry points whose
callable accepts a Registry. Register unique method IDs or search provider IDs.
The core never downloads or installs code based on a review config.

Method manifests specify id/version/name/description/guidance, stages, decisions,
exclusion_codes and criterion fields. `excluir` requires an active code and quote.
Assessments use meets/fails/uncertain. Runs freeze their manifests.

Search callable: `(query_definition, config_snapshot) -> SearchResult` or a list
of record dictionaries for simple adapters. SearchResult includes `records`,
`provenance` and `raw_pages`; the three are persisted atomically. Providers must
raise on incomplete retrieval. The bundled OpenAlex connector enforces this.
The example plugin demonstrates a custom method only; no second connector ships.

## HTTP composition contract

`handler(store)` returns a request-handler class. A downstream application may
subclass it to override `before_request(path)`, `get_extra(path)`,
`post_extra(path, data)`, `allowed_hosts()`, `allowed_origins()`,
`annotation_data(data)` and `static(filename)`. Extra handlers return True when
they have sent a response. `before_request` returns False when access is denied.
Origin/JSON checks happen before POST extension routes are called.

The browser interface is plain JavaScript with no build step. Downstream pages may
call the globals `$`, `esc`, `api`, `safe`, `view` and `notice`, and may define
`EXTRA_PT` (a string map) before `i18n.js` loads to add Portuguese translations.
For application-owned pages, define `window.crivoApplyRoute(initial)` to handle
the current URL and return true when handled. The core calls this hook before
restoring its review routes. The `crivo:view` window event exposes the active
section in `event.detail.section` so applications can keep their navigation in
sync without competing browser-history handlers.

The local `serve()` always binds to 127.0.0.1. A downstream service owns any other
binding, authentication, sessions, proxy trust and deployment policy. The private
application consumes these adapters and Store; it must not fork the review engine.
Core changes should be checked against that application's integration suite
before upgrading its pinned core dependency.

## Workspace startup and rendering

The browser loads method definitions and `GET /api/workspace[/RUN_ID]` concurrently.
The workspace HTTP adapter composes existing store reads for runs, the selected
run, records, filters, imports and taxonomies. It preserves complete review
histories and does not mutate storage. These reads are not a transactional
snapshot; writes continue to use the existing conflict checks. Existing granular
API endpoints remain available for integrations. A missing run selects the first
available run, matching the workspace's previous fallback behavior.

A loading shell stays visible until the initial route and language are ready.
Failed startup shows an error and reload action instead of exposing a partial
workspace. Protocol, duplicate and filter panels render when opened; translation
observes changed DOM subtrees rather than walking the entire page on each update.

Static assets use content-based ETags and `private, no-cache`: browsers must
revalidate, and unchanged assets receive a bodyless 304 response. HTML and API
responses retain `no-store`. The instance package calls the same asset helper
for its own styles and scripts. Authentication runs before asset revalidation;
there is no shared cache of authenticated pages or workspace data.

The workspace response still contains the selected run's complete record history.
Pagination and record-detail fetching remain future work for very large reviews;
they must preserve cross-record counts, exports and conflict semantics.
