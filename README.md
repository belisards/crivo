# Crivo

**From a research question to a review you can follow.**

Find papers, organize your evidence, and keep track of why each study stays or
goes. Crivo is a literature-review workspace that runs on your computer, with
OpenAlex search and a built-in scoping-review workflow. Work in English or
Portuguese, on your own or alongside an AI agent.

## Start with this prompt

Open this project in your AI coding agent, replace **[YOUR TOPIC]**, and paste:

```text
Help me start a scoping review on [YOUR TOPIC] using Crivo.
Ask me the essential questions to define the scope, then help me draft
my research question, inclusion/exclusion criteria, and an OpenAlex query.
Create a named pilot run and open the local workspace so I can review
those choices before searching. Explain each step in plain language.
```

For example, your topic could be *how university students use generative AI for
writing*, *urban heat and public health*, or *political exposure on video platforms*.
A rough topic is enough to begin—you can refine it with your agent.

**Bring your own agent.** Crivo gives it structured tools and a record of the
work; it does not include an AI model or require a model subscription. You can
also use the browser interface without an agent. If you use an external AI
service, the material you share with that service follows its own data policy.

## A clearer path through the literature

| What you want to do | How Crivo helps |
|---|---|
| Turn a topic into a manageable review | Put your question, criteria and search into a named run. |
| Find a starting set of papers | Search OpenAlex, or import records you already have. |
| Spend less time on duplicate records | Preview possible duplicates and link exact matches reversibly. |
| Read and decide with context | Record decisions, notes, evidence quotes and uncertainty together. |
| Change your mind without losing your work | Keep earlier decisions and create new versions of your protocol. |
| Explain how you reached your results | Export records, source provenance and decision history. |

Your first goal is a **small, inspectable pilot**, not a finished review.
Try your query, read a few records, and refine the scope in a new run when needed.
Crivo keeps those versions separate so you can see what changed.

## Prefer to start yourself?

From this project folder, with Python 3.11 or later installed:

```sh
python -m crivo serve
```

Open **<http://127.0.0.1:8765>**. No Crivo account, installation step or runtime
packages are needed when running from the source folder.

1. **Create a run.** Give it a memorable name and describe your question and criteria.
2. **Bring in papers.** Use Search OpenAlex, or import a JSON file.
3. **Screen and annotate.** Review duplicates, read records and save your assessments.

Want to explore before doing a real search? Create a run and import
[`examples/records.json`](examples/records.json). It contains six **fictional**
records, including a duplicate, so you can try the workflow without an API key.

The protocol editor currently uses JSON. Your agent can help prepare it; the
[example protocol](examples/openalex-protocol.json) is another starting point.
Your workspace stays in `.workspace/crivo.sqlite`, outside Git. The server is
local-only. An OpenAlex API key is needed for pagination; see the search guide
below. Your search queries are sent to OpenAlex when you execute them.

**Project status:** MIT-licensed core, with repository access private for now.
The separate hosted application is developed independently. This repository is
the local toolkit; it has no login or invitation system.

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
python -m crivo attach RUN RECORD paper.pdf --source 'publisher PDF'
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
Full texts can be attached to records (`crivo attach`) and opened in the browser's
own viewer; annotations still cite quotes and page references. Deduplication is
quadratic. HTTP imports are limited to 10 MB. Back up SQLite with the app stopped
or SQLite's backup API. Audit exports are not a database-restore format.
