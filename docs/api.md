# JSON API

Base: `http://127.0.0.1:8765`. POST requires `application/json` (at most 10 MB).
Cross-origin requests and unexpected `Host` headers are rejected. Errors return
`{"error": "message"}`:

| Status | Meaning |
|---|---|
| 400 | Invalid input, including a missing field (`Missing field: name`) |
| 403 | Wrong `Host` or cross-origin `Origin` |
| 404 | Unknown route, run, record, named query or document |
| 409 | Stale write: another judgment was saved since you read the record |
| 413 / 415 | Body too large / not JSON |
| 500 | Unexpected failure; details are logged by the server, not returned |

| Method | Route | Request / response |
|---|---|---|
| GET | /health | `{status, version}` |
| GET | /api/methods | installed manifests |
| GET | /api/providers | installed search providers (OpenAlex by default) |
| GET | /api/projects | Project identities and version counts |
| GET | /api/projects/PROJECT | Project metadata, ordered runs, and latest_run_id |
| POST | /api/projects/PROJECT/rename | `{name, expected_previous: current_name}`; stale names return 409 |
| POST | /api/projects/PROJECT/consolidate | `{expected_previous: {RUN: {project_id, position}, ...}}`; all versions of every participating project must be included |
| GET | /api/runs | runs and snapshots |
| POST | /api/runs | `{name, config}` → first run in a new project; add `project_id`, `parent_run_id`, and `expected_previous` (observed latest run ID) to create a version |
| GET | /api/runs/RUN/records | records, provenance and history |
| POST | /api/runs/RUN/import | `{source, query, records: [...]}` → counts. Add `query_name`, `format`, `content` (export file text) or `records`, `filename`, `reported_count`, `executed_at`, `interface` for a file import linked to a frozen query (see below) |
| POST | /api/runs/RUN/search-log | `{query_name, status: executed\|not_executed, count, executed_at, interface, reason}` → zero-record import with the outcome |
| GET | /api/runs/RUN/search-report | per-query status and executions, per-source counts, source overlap and totals |
| GET | /api/runs/RUN/compare?other=RUN2 | read-only record comparison with another run |
| GET | /api/runs/RUN/imports | Collection history: import IDs, source, exact query, timestamp, received/added counts, record IDs and safe search execution metadata |
| GET | /api/runs/RUN/dedupe | exact matches and candidates preview |
| POST | /api/runs/RUN/dedupe | `{}` → apply exact links |
| POST | /api/runs/RUN/restore | `{record_id}` → remove duplicate link |
| POST | /api/runs/RUN/related-records | `{record_id, other_run_id}` → possible matches and their source-run histories; read-only |
| POST | /api/runs/RUN/annotate | `{record_id, annotation}` → judgment |
| POST | /api/runs/RUN/search | `{provider, query_name}` → connector import (201); add `count_only: true` for a count preview (200) that imports nothing |
| GET | /api/runs/RUN/documents/DOC | attached full text; PDF inline, other types as plain text |
| GET | /api/runs/RUN/filters | keyword filters with definition and `active` |
| POST | /api/runs/RUN/filters/preview | `{filter}` → `{definition, counts, records}`; writes nothing |
| POST | /api/runs/RUN/filters | `{filter}` → saved, active filter |
| POST | /api/runs/RUN/filters/toggle | `{filter_id, active}` → switch a filter off or on |
| GET | /api/runs/RUN/export | schema_version, run, records, filters, taxonomies, imports, events, search_report |

Interface paths (`/`, `/app`, `/search`, `/runs/RUN[/SECTION[/RECORD]]`, see
[Getting started](getting-started.md#6-screen)) return the HTML app for GET only;
any other path outside `/api/` returns a JSON 404.

Config requires string `version`, `question`, nonempty `criteria` object and
`queries` array. Queries require `name`, `source`, `query`; additional filters,
languages and date limits are retained. Optional `language` and `interface` must
be text and `parameters` must be an object. New structured queries should use a
known source id: `openalex`, `scopus`, `wos`, `scielo_ci` or `manual`. Older runs
with free-text sources still load unchanged, but `search` with OpenAlex, linked
file imports and search logs refuse such queries with a clear error: create a new
run version with structured queries instead. Method defaults to `jbi_scoping`.
`ai_assistance` defaults to `copilot`: human and agent judgments share the same
versioned history with their own reviewer and actor type. `peer_review` is reserved
for future independent review and is currently rejected. Older frozen runs without
this field continue to use copilot behavior without modifying their snapshots.
Optional `active_stage` (one of the method stages) makes the interface show
and filter decisions for that stage, e.g. `full_text` for a second-phase run.

Collection history is read-only and scoped to the requested run. Successful
empty searches remain visible. `added` is null for legacy imports without a
recorded count. Raw payloads, raw pages and transport parameters remain in the
full export rather than the lightweight history response.

Annotation requires stage, decision, reviewer and rationale. `expected_previous`
is null on first write, otherwise the latest annotation ID. `actor_type` is
human (default) or agent. `checks` optionally maps criterion IDs to meets,
fails or uncertain. Exclusion requires active exclusion_code and nonempty quote.
Optional location and notes are retained. History is global per record; on a
409 stale-write error, reload the record and review the intervening judgment
before trying again. Never retry blindly.

Example agent annotation:

```json
{"stage":"title_abstract","decision":"incerto","reviewer":"agent/model-version",
 "actor_type":"agent","rationale":"Publication status needs verification.",
 "checks":{"publication":"uncertain"},"expected_previous":null}
```

Records list attached `documents` (id, filename, media_type, size, sha256,
source, note). Full texts are attached with the CLI, not over HTTP:
`python -m crivo attach RUN RECORD paper.pdf --source "publisher PDF"`.
PDF, XML, HTML and plain text up to 100 MB are accepted; files are stored by
SHA-256 beside the database (`crivo.sqlite.documents/`) and verified on read.
Attaching the same file twice to a record is a no-op.

The core has no session, login, invitation or administration endpoints. `/` and
`/app` serve the local review workspace. Search imports include `search` metadata
and `raw_pages` in exports when supplied by a provider.

## Keyword filters

A filter is `{"name", "terms", "fields", "mode"}`. `terms` are matched case- and
accent-insensitively on word boundaries; whitespace inside a phrase matches any
whitespace, and a trailing `*` matches word beginnings (`YouTube*` finds
"YouTubers"). `fields` defaults to `["title", "abstract"]`. `mode` is `keep`
(keep records that mention a term) or `drop` (hide them).

Each record lists `filters` (outcome per active filter: `kept`, `filtered_out` or
`unverifiable`, with `mentions` and `missing` fields) and `filtered_out`. A record
that mentions no term while a searched field is empty is `unverifiable` and stays
in the queue. Filters are evaluated from the stored record data on every read, so
records imported later are filtered too. Nothing is deleted: switching a filter
off restores its records, and every change is an audit event. Exports include
the filter definitions.

```sh
crivo filter RUN --name 'Video platforms' --term 'YouTube*' --term TikTok --term 'Instagram*'          # preview
crivo filter RUN --name 'Video platforms' --term 'YouTube*' --term TikTok --term 'Instagram*' --apply
crivo filters RUN
crivo filter-toggle RUN FILTER off
```

## Command line

Every API operation has a JSON CLI equivalent (`crivo --help`). Output is JSON on
stdout; failures print `{"error": ...}` on stderr and exit with status 1.
`crivo backup DEST` and `crivo attach` are CLI-only.

## Full-text eligibility

`POST /api/runs/RUN/eligibility` accepts `{record_id, review}`. A review requires
`decision` (`retain`, `exclude`, or `uncertain`), `reviewer`, `rationale`, and
`expected_previous` (null for the first eligibility judgment, otherwise the
latest eligibility review ID). `actor_type` defaults to `human`; agents must
supply `agent` and an informative reviewer. Exclusion also requires a valid
`exclusion_code` and a nonempty `quote` or `location` (page/section reference).
Optional `notes` are preserved. Hosted applications apply their authenticated
reviewer identity through the same adapter hook used for annotations.

Records and exports include an `eligibility` history, separate from `annotations`.
Nothing in existing screening/coding history is converted into eligibility.
The method must support `full_text`. The CLI equivalent is
`crivo eligibility RUN RECORD review.json`.

A new `full_text` annotation requires the latest eligibility decision to be
`retain`, plus `expected_eligibility` set to that review's ID. The existing
`expected_previous` still refers to annotation history. Both checks occur in
the annotation transaction: a concurrent eligibility revision cannot silently
allow stale coding. Excluded or uncertain papers cannot receive new full-text
coding, but their prior coding remains available in history and exports.

## Change suggestions

`POST /api/runs/RUN/suggest` with `suggestion.kind = "change"` queues an agent's
proposed category replacement; see [Working with AI agents](agents.md#change-suggestions).
The stored suggestion adds `based_on` (the latest judgment ID of its target history)
and `current` (the values being replaced). Records list suggestions with a
`resolution` (null while waiting).

`POST /api/runs/RUN/resolve` accepts `{suggestion_id, resolution}` where the
resolution has `action` (`accept` or `reject`), `reviewer` and an optional `note`.
Accepting appends a human judgment with `suggestion_id`, using the normal
annotation or eligibility checks, and returns 409 if the record changed after the
suggestion. A suggestion is resolved once. CLI: `crivo resolve RUN SUGGESTION file.json`.
Hosted applications apply the authenticated reviewer through the annotation hook.

## Article taxonomy

A run can carry an article-level taxonomy for papers retained at full text. It is
versioned and append-only: `POST /api/runs/RUN/taxonomies` with `{taxonomy}` adds a
version and `GET /api/runs/RUN/taxonomies` lists them, oldest first; the latest is
the one the interface uses. Earlier versions and their codings never change.

A definition has `version`, `name` and `fields`. Each field has `id`, `label`,
`type` (`single`, `multi` or `text`) and optional `help`. Choice fields list
`values` as ordered `[id, label]` pairs. Every choice field also accepts
`not_reported` and `unclear`, which cannot be combined with other values. See
`examples/taxonomy.json`.

`POST /api/runs/RUN/code` accepts `{record_id, coding}`. A coding has
`taxonomy_id`, `basis` (`full_text` or `abstract`), `values` (field ID →
`{value}`, `{values: [...]}` or `{text}`, each with optional `quote`, `location`
and `note`), optional `summary`, `reviewer`, `actor_type` and `expected_previous`
(the latest coding ID, or null). Unanswered fields are allowed, but at least one
field must be answered. Only papers whose latest eligibility decision is `retain`
can be coded. Records list a `codings` history; exports include `taxonomies`.
CLI: `crivo taxonomy-add RUN file.json`, `crivo taxonomies RUN`,
`crivo code RUN RECORD coding.json`. In detailed coding, the taxonomy form replaces
the screening sheet once the run has a taxonomy.

## Readable PDF text

`GET /api/runs/RUN/documents/DOC/text` verifies the document belongs to the run
and matches its stored SHA-256, then returns `{source_sha256, extractor, status,
pages: [{number, text}]}`. Pages are numbered from 1 using the PDF's page order.
`status` is `ready` or `no_text`; the latter can indicate a scanned PDF.

This optional adapter runs local Poppler `pdftotext` with a 30-second timeout,
a 4 MB text limit, serialized extraction, and an eight-document memory cache.
It accepts only PDFs, never writes extracted text to review history, and returns
an explicit error if Poppler is unavailable or conversion fails. Private-instance
authentication applies to this endpoint just as it does to document downloads.

## Search reproduction

A search strategy usually runs the same question in several databases and
languages. Only OpenAlex has a built-in connector. Other databases (Scopus, Web of
Science, SciELO Citation Index) are reproduced by importing the export files the
user downloads from them (formats: [Imports](imports.md)).

### Linked file imports

`POST /api/runs/RUN/import` with `query_name` links the import to a frozen query.
The import takes the query's source and exact query text; a different `source`
returns 400. Send the export file as `content` (text) with an optional `format`
(`auto` by default) and `filename`, or a parsed `records` list. Optional
`reported_count` (the count the database showed), `executed_at` (ISO 8601) and
`interface` describe the execution. The import stores search provenance:

```json
{"provider": "file", "query_name": "scopus-en", "format": "scopus-csv",
 "filename": "scopus.csv", "file_sha256": "...", "file_bytes": 52011,
 "reported_count": 2400, "retrieved_count": 2000, "complete": false,
 "executed_at": "2026-11-10", "interface": "Scopus advanced search"}
```

The raw file is kept in the export's `raw_pages` as `{"file", "encoding"}`
(`utf-8`, or `base64` for bytes that are not UTF-8). Only the file's base name is
stored. When `reported_count` differs from the number of records in the file,
the response includes a `warnings` entry (for example a database export cap);
nothing is truncated or excluded. The server's 10 MB body limit applies; use the
CLI for larger files (up to 50 MB). Without any of the new fields, the request
behaves exactly as before.

CLI: `crivo import RUN FILE [--source S] [--query NAME] [--format FMT|auto]
[--reported-count N] [--executed-at ISO] [--interface TEXT]`. `--query` links the
named frozen query. For compatibility, a JSON import with a `--query` that is not
a query name keeps it as free text and adds a warning; with any of the new options
an unknown name is an error.

### Search logs

`POST /api/runs/RUN/search-log` (CLI `crivo search-log RUN QUERY --status
executed|not_executed [--count N] [--executed-at ISO] [--interface TEXT]
[--reason TEXT]`) records an outcome without records, for example a search that
returned zero results or a database the team could not access. `executed`
requires `count`; `not_executed` requires `reason` and takes no count. The log is
an import with zero records and `search.provider = "log"`, so it appears in the
collection history.

### Count preview

`POST /api/runs/RUN/search` with `count_only: true` (CLI `crivo search RUN
openalex QUERY --count-only`) asks the provider for the reported count with one
single-record request. It returns `{count_only, reported_count, parameters,
search_field, credential_source, checked}` with status 200 and creates no import or
event. A connector without a count method returns
`{count_only: true, supported: false, reported_count: null, run_id}` without
calling the connector. The interface asks for confirmation before executing
such a search; an unavailable count is never treated as zero.

The search route reads no key from the request body. It uses the handler's
`search_credentials()` (empty in core, so `OPENALEX_API_KEY` applies) and records
only `credential_source` (`request`, `environment` or `none`), never the key.

### Search report

`GET /api/runs/RUN/search-report` (CLI `crivo search-report RUN`; also the
`search_report` key of the export) returns:

- `queries`: one row per frozen query with `name`, `source`, `language`, `query`,
  `parameters`, `interface`, `status` (`not_recorded`, `executed` or
  `not_executed`) and `executions` (`import_id`, `provider`, `status`,
  `executed_at`, `reported_count`, `retrieved_count`, `added`, `format`,
  `file_sha256`, `complete`). Imports without a `query_name` link to a query only
  when their source and query text match exactly one query.
- `unlinked_imports`: imports that match no frozen query.
- `sources`: per source, `retrieved` (record occurrences) and `unique_records`
  (distinct records after duplicate links).
- `overlap`: canonical record counts per exact combination of sources, and
  `pairwise_overlap` per pair of sources. Linked duplicates (see `dedupe`) count
  as one record.
- `totals`: query statuses, `retrieved`, `records`, `duplicates_linked`,
  `unique_records` and the sum of documented `prior_deduplication`.

### Compare runs

`GET /api/runs/RUN/compare?other=RUN2` (CLI `crivo compare RUN RUN2`) compares the
canonical records of RUN with those of RUN2 using the deduplication rules. Exact
DOI or exact title and year are matches: `found_again` (in both), `new` (only in
RUN) and `missing` (only in RUN2). Similar titles are listed in `possible` and are
never treated as matches; those records also stay in `new` and `missing`. Each
item gives `record_id`, `title`, `doi`, `year` and its `sources`; `by_source`
counts found, new and missing records per source. The comparison is read-only:
it never copies annotations, decisions or records between runs.
