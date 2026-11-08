# JSON API v0.1

Base: `http://127.0.0.1:8765`. POST requires `application/json`. Errors return
`{"error":"message"}` with non-2xx status. Cross-origin access is disallowed.

| Method | Route | Request / response |
|---|---|---|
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
Optional location and notes are retained. History is global per record; on
stale-write error review the intervening judgment before trying again.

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
