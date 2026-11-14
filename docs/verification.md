# Verification

What the automated checks guarantee, and how to run them.

| Check | Command | Covers |
|---|---|---|
| Unit and integration | `python -m unittest discover -s tests -v` | Frozen snapshots, append-only decisions and stale-write conflicts, run isolation, deduplication, imports, schema migrations, backups, full-text storage and hashing, keyword matching (case, accents, word boundaries, wildcards, phrases) and the unverifiable rule, HTTP status codes and security headers, CLI, OpenAlex pagination/retry/refusal of incomplete imports with fixture transports, search reproduction (`tests/test_search_reproduction.py`: structured query validation and legacy free-text runs, OpenAlex search-field filters and comma rejection, count previews that write nothing, file imports linked to queries with hash/provenance and count-mismatch warnings, search logs, search report statuses and source overlap after deduplication, read-only run comparison, run isolation and the new HTTP routes) |
| Lint and format | `ruff check . && ruff format --check .` | Style and common bug patterns |
| Browser | `tests/browser_smoke.py`, `tests/search_browser.py`, `tests/fulltext_browser.py`, `tests/filters_browser.py`, `tests/focus_browser.py`, `tests/eligibility_browser.py`, `tests/mobile_reader_browser.py`, `tests/routing_browser.py`, `tests/swipe_browser.py`, `tests/taxonomy_browser.py` | Create, import, screen, revise, dedupe and restore; named OpenAlex query; full-text stage counters, documents, filters, keyboard navigation; keyword filter preview, apply, hidden queue and switch-off; mobile read/decide controls, safe PDF text rendering and document switching, eligibility choices and shortcuts, coding gate, focus mode for both review stages, inline PDFs, unsaved navigation and failed-save protection, bilingual UI, deep links, back/forward with the unsaved-changes guard and next-unreviewed navigation, swiping, keys and stale cards in the Suggestions tab, taxonomy coding with exclusive missing values and history, no JS errors, responsive layout |
| Package | `python -m build && twine check dist/*` | The wheel installs and ships its static assets |

Protocol and collection browser checks (`tests/protocol_browser.py`,
`tests/search_browser.py`, `tests/protocol_search_navigation_browser.py`) cover
form/JSON round trips, custom fields, frozen-run preservation, search execution
provenance, zero-result searches, delayed responses during run switches, and
responsive layouts. All search transports in these checks use synthetic fixtures.

The task-navigation check (`PYTHONPATH=. python tests/navigation_browser.py`)
covers the four main destinations, resuming a paper and its filters after a
reload, conditional exclusion fields, uncertain decisions, the guided setup and
confirmation, preserved custom protocol fields and original judgments, English
and Portuguese labels, and desktop/tablet/mobile geometry. It writes disposable
screenshots to `/tmp/crivo-*.png` and checks for script and network errors.

CI runs one Linux job with Python 3.13: lint, formatting, the unit suite and CLI
smoke checks. Browser and package checks are available locally when relevant to a
change. Releases are manual; Dependabot checks GitHub Actions updates monthly.
No check uses credentials or calls a live API.

The core creates review tables only, exposes no login/admin routes and binds to
loopback. Downstream applications run their own integration suites against the
core's HTTP class and `Store` before upgrading their pinned version.
