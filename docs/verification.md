# Local verification — 2026-11-08

- Nine unittest cases pass on Python 3.14: snapshots and names, lossless import
  provenance, dedupe and restore, DOI conflicts, annotation evidence/history,
  stale writes, run isolation, invalid import atomicity, HTTP behavior, auth
  guard, custom methods/search, empty-result provenance and query validation.
- Browser smoke passes in isolated Chromium at 1440px and 390px widths:
  create run, import JSON, annotate, reload, preview/apply/restore duplicates,
  revise protocol without changing the original, no horizontal overflow or
  JavaScript errors. Desktop and mobile screenshots visually inspected.
- Installed example entry point loads a second method, executes a synthetic
  search and exposes a deny-all auth hook.
- Wheel builds successfully, including the static UI assets. JavaScript syntax
  check passes. CI is configured for Python 3.11–3.14; remote CI has not run.

The delivered workspace contains only synthetic demonstration papers. The
original research project's collections and credentials were not copied.
The local repository has no hosting remote. Production auth and live search
providers are extension points, not claims of implemented integrations.
