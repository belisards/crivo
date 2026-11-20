# Changelog

All notable changes to Crivo are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/). Until 1.0, minor versions may change
the JSON API; stored review data is always migrated forward, never rewritten.

## [0.5.0] - Unreleased

### Changed
- Integrate preserved workspace, project versioning, search reproduction and
  connector work. Keep JSON import previews, pagination, country grouping,
  configurable chart dimensions and exact chart-to-Library selections.
- Preserve a parent version's frozen methodology when revising its parameters;
  retain legacy and extension methods rather than silently replacing them.
- Support search-only connectors with explicit confirmation when no count preview
  is available. Previews never execute a full search or create an import.
- Replace the protocol's primary JSON editor with a structured form for the
  question, scope, criteria and named search strategies, preserving custom
  configuration fields. Connect the frozen research plan to search terms,
  execution history and retrieved papers; show manual imports separately.
- Reduce the workspace header to Overview, Review and a collapsible Tools menu.
  Keep preparation and export actions together, with full-text review steps in
  the review toolbar. Downstream applications can register their own UI routes.
- Simplify CI to one Linux/Python 3.13 job for lint, formatting, unit tests and CLI
  smoke checks. Browser and package checks remain available locally. Remove
  automated release publishing; keep monthly Dependabot updates for GitHub Actions.

### Added
- Per-request search credentials. `Store.search(..., credentials={'openalex': key})` passes a key to
  connectors that declare `accepts_credentials = True`; the core handler gains a `search_credentials()`
  hook (default empty) that hosting applications override to supply each user's OpenAlex API key. A
  request key takes precedence over `OPENALEX_API_KEY`. Keys are never stored, logged or exported;
  OpenAlex provenance records only `credential_source` (`request`, `environment` or `none`). Keys with
  control characters are rejected. The CLI still reads the environment only.
  The pagination and authentication errors now point to the account settings or `OPENALEX_API_KEY`.
- Search reproduction for multi-database, multi-language strategies. Queries accept optional `language`,
  `interface` and `parameters` fields; `KNOWN_SOURCES` lists the structured source ids (openalex, scopus,
  wos, scielo_ci, manual). Old runs with free-text sources still load unchanged.
- OpenAlex `search_field` parameter (`search`, `title_and_abstract`, `title`, `abstract`); the filter modes send
  `<field>.search:` merged into `filter` and reject queries with commas. Count-only previews
  (`crivo search --count-only`, `count_only: true`) report the count without creating an import or event.
- Export files linked to a frozen query: `crivo import RUN FILE --query NAME [--format] [--reported-count]
  [--executed-at] [--interface]` and the matching `POST /api/runs/RUN/import` fields. The import stores the file
  hash, size, base name, format, counts and raw text, and warns when the database count differs from the file.
- `crivo search-log` / `POST /api/runs/RUN/search-log` record executed (with count) or not executed (with reason)
  queries as zero-record imports.
- `crivo search-report` / `GET /api/runs/RUN/search-report`: per-query status and executions, per-source counts and
  source overlap after deduplication. The export includes it as `search_report` (no schema change).
- `crivo compare` / `GET /api/runs/RUN/compare?other=RUN2`: read-only comparison of two runs (found again, new,
  missing, possible matches) that never copies judgments.
- Review method `scoping_ugc` 0.17.0: like `scoping_video`, but any user-generated content (videos, channels/accounts,
  comments, posts) is in scope; E03 now means an object outside UGC. Frozen `scoping_video` runs keep their meaning.
- Article taxonomy (schema migration 7): versioned, append-only taxonomies per run with single-choice,
  multiple-choice and text fields, plus *not reported* / *unclear* on every choice field. Detailed coding
  shows the taxonomy as chips with an optional quote and page per field and records whether it was coded
  from the full text or the abstract. Codings keep a full history. `crivo taxonomy-add`, `crivo code`.
- Suggestions tab (schema migration 6): agents queue *change suggestions* that replace a judgment's
  decision, exclusion code or criterion checks. Reviewers go through them one card at a time and swipe
  (or press →/←/↓) to accept, reject or skip. Accepting saves a new human judgment; nothing is overwritten,
  and a suggestion whose record changed can only be rejected. `POST /api/runs/RUN/resolve`,
  `crivo suggest-many` and `crivo resolve`.
- Agent suggestions (schema migration 5): append-only eligibility advice from an agent (`actor_type=agent`),
  stored beside and never replacing human decisions. `Store.suggest`, `POST /api/runs/RUN/suggest`
  and `crivo suggest`. The eligibility form shows the AI note with its quote, and a *To re-check* queue lists
  papers whose latest human decision, saved before the suggestion, disagrees with it.
- The review as a visible flow. The menu is a numbered stepper (Protocol → Collect → Deduplicate →
  Filter → Screen, or Eligibility → Coding for full-text runs) that shows each step's status
  (done, up next, available, waiting) and count. A new Overview (`/runs/RUN/overview`) shows the
  next action, a card per step, the record flow from import to the current stage, the decision and
  exclusion-reason breakdown, and decisions per reviewer. Each step's page opens with its place in
  the flow and links to the neighbouring steps. A `crivo:ready` event tells downstream apps that
  the initial view is in place, and `EXTRA_PT_PATTERNS` extends pattern translations.
- Deep-linkable interface URLs (`/runs/RUN/screen/RECORD`, `/runs/RUN/protocol`, …) with
  browser back/forward. The queue opens on the first unreviewed record and *Save & next*
  jumps to the next unreviewed one.
- Post-search keyword filters: preview, apply and switch off filters that keep or hide
  records mentioning chosen terms (case/accent-insensitive, word boundaries, `*` prefix
  wildcards, phrases). Records with missing text stay in the queue as unverifiable.
  Available in the interface, the API (`/api/runs/RUN/filters`) and the CLI
  (`crivo filter`, `crivo filters`, `crivo filter-toggle`). Schema migration 3.
- Phone layout: a one-line application bar whose sections and tools fold into a menu, a slim
  run header, the paper edge to edge, and a single-row thumb dock (queue, previous, Read /
  Decide, Save & next, next) on every phone review, not only full-text focus mode.
- The full-text reader opens on the original PDF on desktops and on readable text on phones;
  the reviewer's choice carries over to the next paper.
- `crivo backup DEST` writes a consistent copy of the database and full-text files while Crivo runs.
- `crivo --version`; `/health` reports the running version.
- Numbered schema migrations (`PRAGMA user_version`). Older databases upgrade on open;
  newer ones are refused instead of being misread.
- Indexes on records, annotations, provenance, imports and events; records load in
  four queries instead of three per record.
- Typed domain errors: the API answers 404 for missing runs/records/documents,
  409 for stale writes and 500 (logged) for unexpected failures, instead of 400 for everything.
- Keyboard navigation (`j`/`k`) through the screening queue.
- Full-text stage counters ("Title/abstract screened", "Awaiting full-text review")
  and earlier-stage decisions shown on each record.
- CI on Linux, macOS and Windows for Python 3.11–3.14, lint, browser and packaging jobs;
  tagged releases attach the wheel and sdist to a GitHub release.
- `EXTRA_PT` translation hook for downstream applications.

### Changed
- Interface layout: a compact top bar replaces the side menu, the review queue is the only
  side panel (collapsible, remembered; a drawer on phones), the run summary shrinks to
  stat chips and one sticky toolbar sits above the paper. From 1200px the decision form
  stays beside the paper. The paper title links to its DOI or URL.
- The browser interface, stylesheet and translations are readable, commented source
  rather than minified one-liners. Behaviour and the extension globals are unchanged.
- Duplicate candidate search skips most pairs with cheap similarity bounds; results are identical.
- The OpenAlex User-Agent reports the installed version.
- Example plugin package renamed to `crivo_example_plugin`.

## [0.4.0] - 2026-11-08

### Added
- Full-text documents: `crivo attach` links PDF, XML, HTML or text files to records,
  stored by SHA-256 beside the database and verified on read.
- `GET /api/runs/RUN/documents/DOC` serves PDFs inline and other formats as plain text.
- Optional `active_stage` in a run config makes the interface work on that stage.
- Scoping method 1.1.0 adds `E09 · Full-text language`. Existing runs keep their frozen method.
- Filters for records with and without full text.

## [0.3.0] - 2026-11-08

### Added
- Built-in OpenAlex connector with bounded, all-or-nothing cursor pagination and full provenance.
- Separation between the local core and downstream applications (HTTP and Store extension contracts).

## [0.2.0] - 2026-11-08

### Added
- Bilingual (English/Portuguese) interface and agent-oriented onboarding.

## [0.1.0] - 2026-11-08

### Added
- Local-first review workspace: frozen runs, JSON imports with provenance,
  conservative reversible deduplication, append-only annotations with conflict
  detection, audit exports, CLI and JSON API.

[0.5.0]: https://github.com/belisards/crivo/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/belisards/crivo/releases/tag/v0.4.0
[0.3.0]: https://github.com/belisards/crivo/releases/tag/v0.3.0
[0.2.0]: https://github.com/belisards/crivo/releases/tag/v0.2.0
[0.1.0]: https://github.com/belisards/crivo/releases/tag/v0.1.0
