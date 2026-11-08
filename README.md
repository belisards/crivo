# Review Loom

A local-first, modular literature review workspace for researchers and AI agents.
Named runs freeze questions, criteria, query definitions and method versions.
A browser interface supports screening, evidence quotes and annotation history.
The same operations are available through Python, a JSON CLI and HTTP.

Fresh implementation inspired by Adriano Belisario's scoping-review workflow.
MIT licensed. No runtime dependencies, telemetry, accounts or external services.
Python 3.11 or later is required.

## Start locally

```sh
python -m reviewloom serve
```

Open <http://127.0.0.1:8765>. Create a run, edit the JSON parameters, and import
`examples/records.json`. Example papers are synthetic, not research findings.
Data stays in `.workspace/reviewloom.sqlite`. To install the CLI:

```sh
python -m venv .venv
.venv/bin/pip install -e .
.venv/bin/reviewloom serve
```

## Capabilities

- Named, versioned runs with SHA-256 snapshots of question, criteria, PCC, source
  queries and complete method manifest. Revision creates a new run.
- The built-in scoping method uses `avancar`, `incerto`, `contexto`, `excluir`,
  and title/abstract and full-text stages. Installed methods appear in the UI.
- Criterion checks, reviewer, rationale, quote, page/section and notes. Exclusions
  require reason codes and evidence. Revisions append; stale writes fail.
- Conservative DOI or title/year deduplication, preview, reversible links and
  similar-title candidates. Original records and annotations remain intact.
- Agent-friendly stable IDs, JSON input/output, structured errors, concurrency
  checks and complete exports with raw source records.
- Entry points for methods, search and authentication, separate from the core.

## CLI workflow

```sh
python -m reviewloom create 'pilot-2026' examples/protocol.json
python -m reviewloom runs
# Replace RUN and RECORD with returned IDs:
python -m reviewloom import RUN examples/records.json --source synthetic-demo --query 'illustrative query'
python -m reviewloom dedupe RUN
python -m reviewloom dedupe RUN --apply
python -m reviewloom records RUN
python -m reviewloom annotate RUN RECORD examples/annotation.json
python -m reviewloom export RUN > export.json
```

Use `--db PATH` before the subcommand to select another workspace. Failures write
JSON to stderr and exit nonzero. There are no interactive prompts.

## Scope and limits

The scoping method is an adaptation, not a claim of JBI/PRISMA compliance.
Qualitative evidence is eligible; missing information is uncertainty; relevant
reviews remain context evidence. Avançar means proceed to full text, not final
inclusion. Counts describe screening activity, not a PRISMA flow diagram.
Full-text annotations use quotes/page references rather than a PDF viewer.
Agent judgments are labeled and need human review under your protocol.

Core imports JSON. RIS/BibTeX importers, search connectors, PDF viewers and
synthesis can be separate modules. Authentication is a tested extension hook,
not bundled account management. The example plugin is an offline demonstrator.
No paid searches or external retrieval occur automatically. Server is loopback
only, for a trusted workstation, not internet deployment. Deduplication is
quadratic and intended for small to medium collections. HTTP imports have a
10 MB limit. Back up SQLite with the app stopped; audit exports are portable
but are not currently a database-restore format.

## Develop

```sh
python -m unittest discover -s tests -v
```

See [extensions](docs/architecture.md), [API](docs/api.md),
[agent instructions](AGENTS.md) and [contributing](CONTRIBUTING.md).
CI runs on Python 3.11–3.14. The UI requires no build step.

Optional browser verification (isolated temporary database):

```sh
.venv/bin/pip install playwright
PYTHONPATH=. CHROMIUM=/usr/bin/chromium .venv/bin/python tests/browser_smoke.py
```

To try the extension contract locally:

```sh
.venv/bin/pip install -e examples/plugin
# Restart the app; Example evidence mapping appears as a method.
```
