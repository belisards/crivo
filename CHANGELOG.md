# Changelog

All notable changes to Crivo are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/). Until 1.0, minor versions may change
the JSON API; stored review data is always migrated forward, never rewritten.

## [0.5.0] - Unreleased

### Added
- Post-search keyword filters: preview, apply and switch off filters that keep or hide
  records mentioning chosen terms (case/accent-insensitive, word boundaries, `*` prefix
  wildcards, phrases). Records with missing text stay in the queue as unverifiable.
  Available in the interface, the API (`/api/runs/RUN/filters`) and the CLI
  (`crivo filter`, `crivo filters`, `crivo filter-toggle`). Schema migration 3.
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
