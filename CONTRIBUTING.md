# Contributing to Crivo

Thanks for helping make literature reviews more transparent. Contributions of
code, documentation, translations and methodological feedback are all welcome.

## Set up

Crivo has no runtime dependencies. You need Python 3.11+.

```sh
git clone https://github.com/belisards/crivo && cd crivo
python -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
python -m playwright install chromium   # only for browser checks
```

## Before opening a pull request

```sh
python -m unittest discover -s tests -v
ruff check . && ruff format --check .
# If you touched the interface:
python tests/browser_smoke.py && python tests/search_browser.py && python tests/fulltext_browser.py && python tests/filters_browser.py
```

Set `CHROMIUM=/path/to/chromium` if the browser is not at `/usr/bin/chromium`.

## Ground rules

- **Never lose research data.** Snapshots, imports and judgments are append-only.
  Schema changes go in a new entry at the end of `MIGRATIONS` in `crivo/core.py`;
  never edit an existing one. Add a test that opens an older database.
- **No silent methodological shortcuts.** Missing information stays uncertainty;
  advancing to full text is not inclusion; failed searches import nothing.
- **Keep the core dependency-free and local-only.** Accounts, hosting and extra
  connectors belong in separate packages that use the extension contracts in
  [docs/architecture.md](docs/architecture.md).
- **Use synthetic fixtures.** Never commit review databases, credentials or
  unpublished records, including in issues.
- **Documentation is in English.** The interface is bilingual; add Portuguese
  strings to `crivo/static/i18n.js` for any new interface text.
- Explain the behaviour change and how you verified it, and add an entry under
  *Unreleased* in `CHANGELOG.md`.

## Releasing (maintainers)

1. Move *Unreleased* entries to a new version section in `CHANGELOG.md`.
2. Bump `__version__` in `crivo/__init__.py`.
3. If a distribution is needed, run `python -m build` and
   `python -m twine check --strict dist/*` locally. Releases are manual; pushing a
   tag does not publish anything.

By contributing you agree that your contributions are licensed under the MIT License.
