# Data and backups

## Where your data lives

| Path | Contents |
|---|---|
| `.workspace/crivo.sqlite` | Runs, imports, records, judgments and the audit log (SQLite, WAL mode) |
| `.workspace/crivo.sqlite-wal`, `-shm` | SQLite write-ahead files; keep them with the database |
| `.workspace/crivo.sqlite.documents/` | Attached full texts, named by SHA-256 |

`.workspace/` is ignored by Git. Nothing is sent anywhere except the queries you
explicitly run against OpenAlex.

## Back up

```sh
crivo backup backups/review-2026-11-08.sqlite
```

This uses SQLite's online backup API, so it is safe while the server is running,
and copies the full-text folder next to the backup. Store backups on encrypted
media if your records are confidential. Do not copy a live `.sqlite` file on its
own: without its WAL file the copy can be incomplete.

## Restore

Stop Crivo, then point it at the backup (or move it into place):

```sh
crivo --db backups/review-2026-11-08.sqlite serve
```

Keep the `.documents` folder next to the database file.

## Exports are not backups

`Export this run` produces an audit-friendly JSON of one run (protocol, raw
imports, records, judgments, events). It is meant for reporting, sharing and
archiving alongside a paper, not for restoring a workspace.

## Upgrades

Crivo upgrades the database schema automatically when a newer version opens it.
Upgrades only add tables and indexes; existing records and judgments are never
rewritten. An older Crivo refuses to open a database from a newer one. Back up
before upgrading.
