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
| GET | /api/runs | runs and snapshots |
| POST | /api/runs | `{name, config}` → run |
| GET | /api/runs/RUN/records | records, provenance and history |
| POST | /api/runs/RUN/import | `{source, query, records: [...]}` → counts |
| GET | /api/runs/RUN/dedupe | exact matches and candidates preview |
| POST | /api/runs/RUN/dedupe | `{}` → apply exact links |
| POST | /api/runs/RUN/restore | `{record_id}` → remove duplicate link |
| POST | /api/runs/RUN/annotate | `{record_id, annotation}` → judgment |
| POST | /api/runs/RUN/search | `{provider, query_name}` → connector import |
| GET | /api/runs/RUN/documents/DOC | attached full text; PDF inline, other types as plain text |
| GET | /api/runs/RUN/filters | keyword filters with definition and `active` |
| POST | /api/runs/RUN/filters/preview | `{filter}` → `{definition, counts, records}`; writes nothing |
| POST | /api/runs/RUN/filters | `{filter}` → saved, active filter |
| POST | /api/runs/RUN/filters/toggle | `{filter_id, active}` → switch a filter off or on |
| GET | /api/runs/RUN/export | schema_version, run, records, imports, events |

Config requires string `version`, `question`, nonempty `criteria` object and
`queries` array. Queries require `name`, `source`, `query`; additional filters,
languages and date limits are retained. Method defaults to `scoping`.
Optional `active_stage` (one of the method stages) makes the interface show
and filter decisions for that stage, e.g. `full_text` for a second-phase run.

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
