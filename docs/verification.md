# Verification

What the automated checks guarantee, and how to run them.

| Check | Command | Covers |
|---|---|---|
| Unit and integration | `python -m unittest discover -s tests -v` | Frozen snapshots, append-only decisions and stale-write conflicts, run isolation, deduplication, imports, schema migrations, backups, full-text storage and hashing, keyword matching (case, accents, word boundaries, wildcards, phrases) and the unverifiable rule, HTTP status codes and security headers, CLI, OpenAlex pagination/retry/refusal of incomplete imports with fixture transports |
| Lint and format | `ruff check . && ruff format --check .` | Style and common bug patterns |
| Browser | `tests/browser_smoke.py`, `tests/search_browser.py`, `tests/fulltext_browser.py`, `tests/filters_browser.py` | Create, import, screen, revise, dedupe and restore; named OpenAlex query; full-text stage counters, documents, filters, keyboard navigation; keyword filter preview, apply, hidden queue and switch-off; bilingual UI, no JS errors, responsive layout |
| Package | `python -m build && twine check dist/*` | The wheel installs and ships its static assets |

CI runs the unit suite on Linux, macOS and Windows for Python 3.11–3.14, and the
browser and package checks on Linux. No check uses credentials or calls a live API.

The core creates review tables only, exposes no login/admin routes and binds to
loopback. Downstream applications run their own integration suites against the
core's HTTP class and `Store` before upgrading their pinned version.
