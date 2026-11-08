<div align="center">

# Crivo

**Literature reviews where every decision stays on the record.**

Search, deduplicate, screen and read full texts on your own computer, alone,
with a team or with your AI agent, and always be able to show why each study
stayed or went.

[![CI](https://github.com/belisards/crivo/actions/workflows/ci.yml/badge.svg)](https://github.com/belisards/crivo/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-2b6a5a)
![No dependencies](https://img.shields.io/badge/dependencies-none-2b6a5a)
[![License: MIT](https://img.shields.io/badge/license-MIT-2b6a5a)](LICENSE)

![The Crivo screening workspace](docs/assets/screenshot.png)

</div>

## Why Crivo

Spreadsheets and screening tools make it easy to lose track of *why* a paper was
excluded, which version of the criteria applied, or what a search actually
returned. Crivo is built around a different promise:

- **Frozen protocols.** A run freezes its question, criteria, queries and method.
  Changing your mind means a new run, so you can compare versions instead of
  rewriting history.
- **Nothing is overwritten.** Imports keep the raw input; decisions are
  append-only, with reviewer, rationale, evidence quote and page; duplicate
  links are reversible.
- **Honest searches.** The built-in OpenAlex connector imports all results or
  none, with the raw responses saved as provenance. No silent truncation.
- **Reversible keyword filters.** Keep only records that mention, say,
  `YouTube*`, `TikTok` or `Instagram*`. Preview first; hidden records are never
  deleted, records with missing abstracts are never silently dropped, and a
  filter can be switched off at any time.
- **Full texts in context.** Attach PDFs to records and screen at the full-text
  stage with the title/abstract decision alongside.
- **Agent-ready, human-led.** A JSON CLI and API let an AI agent do the clerical
  work. Its judgments are labelled as agent work, and conflicts are refused, not
  overwritten.
- **Local and lightweight.** One Python package, zero dependencies, a SQLite
  file. English and Portuguese interface.

## Quick start

With Python 3.11 or later:

```sh
pipx install git+https://github.com/belisards/crivo   # or: uv tool install git+https://github.com/belisards/crivo
crivo serve
```

Open <http://127.0.0.1:8765>, create a run from
[`examples/protocol.json`](examples/protocol.json) and import
[`examples/records.json`](examples/records.json) (six fictional records,
including a duplicate). The [ten-minute walkthrough](docs/getting-started.md)
covers the rest.

No install needed if you clone the repository: `python -m crivo serve`.

## Start with your AI agent

Open this repository in your coding agent, replace **[YOUR TOPIC]** and paste:

```text
Help me start a scoping review on [YOUR TOPIC] using Crivo.
Ask me the essential questions to define the scope, then help me draft
my research question, inclusion/exclusion criteria, and an OpenAlex query.
Create a named pilot run and open the local workspace so I can review
those choices before searching. Explain each step in plain language.
```

Crivo does not include or require a model. If you use an external AI service,
what you share with it follows that service's data policy. See
[working with agents](docs/agents.md).

## The command line

Every operation is scriptable and returns JSON:

```sh
crivo create 'pilot' examples/openalex-protocol.json      # prints the run ID
crivo search RUN openalex openalex-baseline-en            # needs OPENALEX_API_KEY for >1 page
crivo dedupe RUN --apply
crivo filter RUN --name 'Video platforms' --term 'YouTube*' --term TikTok --apply
crivo annotate RUN RECORD examples/annotation.json
crivo attach RUN RECORD paper.pdf --source 'publisher PDF'
crivo export RUN > audit.json
crivo backup backups/review.sqlite
```

Run `crivo --help` for everything, and see the [API reference](docs/api.md).

## Documentation

| | |
|---|---|
| [Getting started](docs/getting-started.md) | From an empty folder to a screened, exported pilot |
| [Working with agents](docs/agents.md) | What an agent may do and the rules Crivo enforces |
| [OpenAlex](docs/openalex.md) | Query parameters, limits, pagination and provenance |
| [Data and backups](docs/data-and-backups.md) | Where data lives, backups, restores and upgrades |
| [API](docs/api.md) | HTTP routes, status codes and annotation format |
| [Architecture](docs/architecture.md) | Data model, migrations and extension contracts |
| [Verification](docs/verification.md) | What the test suites guarantee |

## Scope and limits

Crivo supports an adapted scoping-review workflow; it does not make a review
JBI- or PRISMA-compliant by itself. Missing information is treated as
uncertainty, and advancing to full text is not inclusion. The core is a
single-user local tool with no accounts: to host it for a team, put an
application layer with authentication in front of it (see
[architecture](docs/architecture.md) and [security](SECURITY.md)).
Deduplication compares every pair of records, which is fine for thousands of
records but not for millions.

## Contributing

Issues and pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md)
for setup, checks and the data-safety rules, and [CHANGELOG.md](CHANGELOG.md) for
what changed. If Crivo helps your research, please cite it ([CITATION.cff](CITATION.cff))
and consider starring the repository.

*Crivo* is Portuguese for a sieve: examine evidence carefully, without losing
what matters. Released under the [MIT License](LICENSE).
