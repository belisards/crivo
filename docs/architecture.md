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

The selectable JBI scoping workflow is a software scaffold informed by JBI
guidance, not a certification of adherence. PRISMA-ScR and PRISMA-S are reporting
guidelines. Review-specific criteria and departures from guidance belong in the
frozen protocol. Legacy method definitions remain available to preserve history.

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

New runs accept the built-in JBI scoping methodology. Its versioned manifest
describes the authority, source, reporting guidelines and workflow components;
it does not certify compliance. Other method identifiers, including custom
extension methods, are rejected for new runs. Previously frozen method
manifests remain readable and continue to govern their existing runs. Manifests
specify stages, decisions, exclusion codes and criterion fields. `excluir`
requires an active code and quote. Assessments use meets/fails/uncertain.

Search callable: `(query_definition, config_snapshot) -> SearchResult` or a list
of record dictionaries for simple adapters. SearchResult includes `records`,
`provenance` and `raw_pages`; the three are persisted atomically. Providers must
raise on incomplete retrieval. The bundled OpenAlex connector enforces this.
No second connector ships.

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
