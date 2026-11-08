# Colmeia

A local-first, modular literature review workspace for researchers and AI agents.
Named runs freeze questions, criteria, query definitions and method versions.
A browser interface supports screening, evidence quotes and annotation history.
The same operations are available through Python, a JSON CLI and HTTP.

Fresh implementation inspired by Adriano Belisario's scoping-review workflow.
MIT licensed. No runtime dependencies or telemetry. Optional invite-only accounts.
Python 3.11 or later is required.

## Start locally

```sh
python -m colmeia serve
```

Open <http://127.0.0.1:8765> for the bilingual homepage, then enter the workspace
at `/app`. Create a run, edit the JSON parameters, and import
`examples/records.json`. Example papers are synthetic, not research findings.
Data stays in `.workspace/colmeia.sqlite`. To install the CLI:

```sh
python -m venv .venv
.venv/bin/pip install -e .
.venv/bin/colmeia serve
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
- English and Portuguese interface, homepage and account flows. Research text is preserved verbatim.
- Invite-only accounts, administrator invitations, member revocation and secure sessions.
- Entry points for methods, search and authentication, separate from the core.

## CLI workflow

```sh
python -m colmeia create 'pilot-2026' examples/protocol.json
python -m colmeia runs
# Replace RUN and RECORD with returned IDs:
python -m colmeia import RUN examples/records.json --source synthetic-demo --query 'illustrative query'
python -m colmeia dedupe RUN
python -m colmeia dedupe RUN --apply
python -m colmeia records RUN
python -m colmeia annotate RUN RECORD examples/annotation.json
python -m colmeia export RUN > export.json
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
synthesis can be separate modules. The example plugin is an offline demonstrator.
No paid searches or external retrieval occur automatically. Local mode binds to
loopback. The included Docker deployment uses invite-only mode behind HTTPS.
Invited users share the same workspace; there is no per-project access control.
Deduplication is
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

## Private hosting

See [deployment and account administration](docs/deployment.md). The public
homepage and open-source code are separate from private runtime data. The hosted
instance starts empty; no sample papers or researcher data are published.

- Public source: <https://github.com/belisards/colmeia>
- Hosted homepage: <https://colmeia.omeu.website>
- Private workspace: <https://colmeia.omeu.website/app>
- [Leia em português](README.pt-BR.md)

```sh
PYTHONPATH=. CHROMIUM=/usr/bin/chromium .venv/bin/python tests/private_browser.py
```
