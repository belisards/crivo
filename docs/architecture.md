# Architecture and extensions

`core.py` owns transactions, run snapshots, provenance and append-only judgments.
`dedupe.py` matches conservatively; `plugins.py` owns extension registration.
`server.py` and `cli.py` adapt the same Store operations. `static/` is the UI.
SQLite uses foreign keys and opaque UUID IDs. Imports are atomic.

Tables: runs (frozen config and hash), imports (raw input, source and executed
query), records (metadata and reversible duplicate links), provenance (every
source occurrence), annotations (history with supersedes links), events (audit).
Identical raw records within a run share an ID but preserve all source
occurrences. Dedupe never combines conflicting decisions. Restore a duplicate
to review its history in the UI, or inspect the full export.

Application writes enforce immutability; direct SQLite edits can bypass it.
Hashes are not signed attestations. In local mode, reviewer/actor fields are declared identity. In private mode,
reviewer and authenticated_user_id are bound to the signed-in account.
actor_type remains declared attribution. HTTPS deployment uses accounts.py.

## Plugin contracts

Plugins are trusted installed Python code, never fetched from review configs.
Register an entry point:

```toml
[project.entry-points."colmeia.plugins"]
my_extension = "my_extension:register"
```

```python
def register(registry):
    registry.methods['my-method'] = manifest
    registry.search['my-source'] = search
    registry.auth['my-auth'] = authenticate
```

Method manifest requires `id`, `version`, `name`, `description`, `guidance`,
`stages` (list), `decisions` (list), `exclusion_codes` (code → label), `fields`
(list of criterion IDs). Reserved `excluir` requires code/quote. Assessments use
`meets`, `fails`, `uncertain`. Existing runs keep their frozen manifest after
plugin changes. The UI renders its fields and options. Use unique method IDs.

Search callable: `(query_definition: dict, config_snapshot: dict) -> list[dict]`.
Records require title; authors, abstract, DOI and URL are text; year is integer
or text. Extra metadata is retained. Providers enforce syntax, quotas and
pagination and must fail on incomplete retrieval. Core stores the response and
query. Execute explicitly with `colmeia search RUN PROVIDER QUERY_NAME`.
Keep credentials outside snapshots and exports.

Auth callable: `(headers: dict) -> bool`. Select using
`colmeia serve --auth-provider NAME`. It guards static assets and API routes.
It does not implement roles, login forms, sessions or attribution binding.
External binding requires built-in invite-only mode plus an HTTPS public URL.
An optional authentication hook adds another guard; it does not replace accounts.

`examples/plugin/` is an installable offline example with a second method,
synthetic search and deny-all auth. Install into a virtual environment and
restart. Its method appears in the selector. Uninstalling does not invalidate
snapshots. Future schema changes must ship explicit migrations; this release
uses schema version 1.
