# Crivo core

**A local literature-review toolkit.** Run it on your own computer, with a
browser interface, a JSON CLI/API, and OpenAlex as the only built-in search
connector. Python 3.11+, MIT licensed, no runtime dependencies.

The repository is **private for now**. It contains the reusable core, not the
owner's hosted application or research data. [Leia em português](README.pt-BR.md).

## Start locally

```sh
python -m crivo serve
```

Open <http://127.0.0.1:8765>. The review workspace opens directly, without login.
The server binds only to `127.0.0.1`. It has no remote-host flag or account system.
Local data defaults to `.workspace/crivo.sqlite` and is ignored by Git.

Optional installation:

```sh
python -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/crivo serve
```

## What belongs in the core

- Named, versioned runs freezing questions, PCC, criteria, queries and methods.
- The scoping-review workflow: advance, uncertain, context and exclude; title/
  abstract and full-text stages, evidence quotes and preserved decision history.
- Conservative deduplication with preview, reversible links and source provenance.
- Local English/Portuguese annotation UI, JSON import, complete audit exports.
- OpenAlex search with explicit request limits, cursor pagination, raw responses
  and provenance. Incomplete retrievals never silently become imported datasets.
- Python API, JSON CLI/HTTP API and method/search extension contracts for agents
  and downstream applications. Credentials never belong in protocol snapshots.

**Outside the core:** user accounts, invitations, login providers, hosted landing
pages, deployment configuration, access-control policy, and private instance data.
Those belong in a separate application that depends on this package.

## OpenAlex

Create a run from `examples/openalex-protocol.json` or edit the parameters in the
UI. Use **Search OpenAlex** to execute its named query explicitly. Configure
`OPENALEX_API_KEY` in your local environment for pagination; never paste it into
the protocol, export or repository. You do not need a Crivo account.

```sh
python -m crivo create 'pilot' examples/openalex-protocol.json
# Substitute the returned ID for RUN:
python -m crivo search RUN openalex openalex-baseline-en
python -m crivo dedupe RUN
python -m crivo dedupe RUN --apply
python -m crivo records RUN
python -m crivo annotate RUN RECORD examples/annotation.json
python -m crivo export RUN > export.json
```

Default limits: 100 results/page, 10 pages, 1,000 results. Exceeding a frozen limit
fails before importing; narrow the query or create a revised run. This protects
against presenting a capped collection as a complete search. Retries are bounded.
See [connector behavior and API sources](docs/openalex.md).

To work offline, import `examples/records.json` (synthetic demonstration data):

```sh
python -m crivo import RUN examples/records.json --source synthetic-demo
```

Use `--db PATH` before the subcommand for another workspace. CLI failures return
JSON on stderr and a nonzero status. Search never starts merely by opening a run.

## Core versus application

| Crivo core, this repository | Separate private application |
|---|---|
| Runs on a local workstation | May later run as a hosted service |
| No accounts; localhost only | Authentication and invitation policy |
| Review domain, data and local UI | Instance homepage and account UI |
| OpenAlex built in | Additional instance-specific integrations |
| Method/search and HTTP extension contracts | Depends on core; no copied review engine |
| Generic examples and tests | Private configuration and deployment |

The dependency points one way: **application → core**. The core never imports
application code or creates account tables. See [architecture](docs/architecture.md).

## Development and limits

```sh
python -m unittest discover -s tests -v
```

Optional browser checks use Playwright with a locally installed Chromium:

```sh
.venv/bin/python -m pip install playwright
PYTHONPATH=. CHROMIUM=/usr/bin/chromium .venv/bin/python tests/browser_smoke.py
PYTHONPATH=. CHROMIUM=/usr/bin/chromium .venv/bin/python tests/search_browser.py
```

See [API](docs/api.md), [agent instructions](AGENTS.md), [contributing](CONTRIBUTING.md).
This is an adapted scoping workflow, not automatic JBI/PRISMA compliance. Missing
information is uncertainty, and advancing to full text is not final inclusion.
Annotations use quotes and page references, not a PDF viewer. Deduplication is
quadratic. HTTP imports are limited to 10 MB. Back up SQLite with the app stopped
or SQLite's backup API. Audit exports are not a database-restore format.
