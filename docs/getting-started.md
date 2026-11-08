# Getting started

This walkthrough takes about ten minutes and uses fictional records, so you need
no API key and nothing leaves your computer.

## 1. Install and open the workspace

```sh
pipx install git+https://github.com/belisards/crivo   # or: uv tool install git+https://github.com/belisards/crivo
crivo serve
```

Or run it from a clone without installing anything: `python -m crivo serve`.
Open <http://127.0.0.1:8765>. Your workspace lives in `.workspace/crivo.sqlite`
in the current folder; use `crivo --db PATH ...` to keep it elsewhere.

## 2. Create a run

A **run** is one version of your review: question, eligibility criteria, search
queries and screening method, frozen when you create it. Click **Create a run**,
name it (e.g. *Pilot · November*) and paste [`examples/protocol.json`](../examples/protocol.json).

Changing your mind later is expected: use **Revise as a new run** on the
*Protocol & queries* page. The earlier run and all its decisions stay intact.

## 3. Bring in records

*Import records* → choose [`examples/records.json`](../examples/records.json) and
give the source a name. For a real search, add an OpenAlex query to your protocol
and use *Search OpenAlex* (see [OpenAlex](openalex.md)).

Every import keeps the original input, so you can always show exactly what a
source returned.

## 4. Link duplicates

*Deduplication* → **Preview matches**. Exact DOI matches, and exact title + year
without conflicting DOIs, can be linked; similar titles are only listed as
candidates for you to judge. Linking never deletes anything and can be undone.

## 5. Narrow with keyword filters (optional)

*Keyword filters* lets you keep only records that mention chosen terms, for
example `YouTube*`, `TikTok` and `Instagram*` in the title or abstract. **Preview**
shows what would be hidden before anything changes. Hidden records stay in the
run (choose *Hidden by keyword filters* in the queue to see them), records with a
missing abstract that mention no term stay in the queue as *unverifiable*, and a
filter can be switched off at any time.

## 6. Screen

*Screen & annotate* shows the queue on the left and the record on the right.
For each record, assess the criteria, choose a decision and write a rationale.
Exclusions need an exclusion code and a quote from the record. Use `j` and `k`
to move through the queue.

Saving a new decision never overwrites the old one: the full history is under
*Decision history*. If someone else (or an agent) decided in the meantime, Crivo
refuses the save and asks you to reload, so no judgment is lost silently.

## 7. Move to full text

Create a second run with `"active_stage": "full_text"` for the records you
advanced, and attach the texts you retrieve:

```sh
crivo attach RUN RECORD paper.pdf --source "publisher PDF"
```

The interface then counts full-text decisions separately, links each PDF, and
shows the title/abstract decision as context. Records without a file are a
retrieval gap, not an exclusion.

## 8. Export and back up

**Export this run** downloads everything: the frozen protocol, raw imports,
records, every decision and the audit log. For a restorable copy of the whole
workspace, run `crivo backup backups/2026-11-08.sqlite` (see
[Data and backups](data-and-backups.md)).

## Working with an AI agent

Crivo is designed so an agent can do the clerical work (drafting queries,
importing, flagging) while you keep the judgment. See [Working with agents](agents.md).
