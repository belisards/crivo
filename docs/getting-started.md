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

The header has four destinations: **Home** for progress and the research plan,
**Library** for collecting and organizing papers, **Review** for decisions and
AI suggestions, and **Findings** for synthesis and exports. On a phone, open the menu to reach these destinations.

## 2. Create a run

A **run** is one version of your review: question, eligibility criteria, search
queries and screening method, frozen when you create it. Open **Project → Create a project**,
name it (e.g. *Pilot · November*) and follow the steps: question and scope,
eligibility criteria, then search strategies. Review the confirmation before
creating the frozen project. Each strategy keeps its source, language and exact query
text. OpenAlex collection options have their own fields. **Advanced JSON
configuration** is available on the confirmation step for custom settings or to paste
[`examples/protocol.json`](../examples/protocol.json); revisions preserve fields
that the form does not expose.

Changing your mind later is expected: use **Create a new version** under
**Home → Research plan**. The earlier run and all its decisions stay intact. The project selector keeps one
name; the version selector shows the protocol version, stage, and run number.
New versions start with an empty queue: import the records to assess under the
new criteria. Prior judgments are never treated as decisions in the new version.

## Consolidate existing work

Upgrading preserves every existing run as its own project until you explicitly
group related histories. Inspect `crivo projects` and `crivo runs`, then prepare
a JSON membership map containing each selected run's `project_id` and `position`.
Include every version of each participating project and the target project.

```sh
crivo consolidate TARGET_PROJECT membership.json
crivo rename-project TARGET_PROJECT 'My review' --expected-previous 'Old name'
```

Consolidation changes only project membership. Original run IDs, names, frozen
snapshots, records, documents and judgments remain intact. Historical runs do not
acquire invented parent relationships. The audit trail records grouping and
renaming. Stale membership or an intervening version causes a conflict; inspect
it before retrying. Back up the workspace before consolidating.

## 3. Bring in records

**Library → Add papers → Import file** → choose [`examples/records.json`](../examples/records.json) and
give the source a name. For a real search, add an OpenAlex strategy to your plan
and use **Library → Add papers** (see [OpenAlex](openalex.md)). The plan and results
screens link directly to one another: choose a strategy to see its exact terms,
then explicitly run it. Selecting a strategy never starts a search.

Saved executions show retrieved and newly added counts, including successful
zero-result searches. Choose an execution to inspect its papers and open a paper
for review. File imports appear separately unless stored search provenance links
them to a named strategy; matching query text alone is not proof of that link.

Every import keeps the original input, so you can always show exactly what a
source returned.

## 4. Link duplicates

Exact DOI matches are linked automatically as records are imported. In
**Library → Organize → Duplicates** → **Preview matches**, exact title + year matches without
conflicting DOIs can be linked; similar titles are only listed as
candidates for you to judge. Linking never deletes anything and can be undone.

## 5. Narrow with keyword filters (optional)

**Library → Organize → Keyword filters** lets you keep only records that mention chosen terms, for
example `YouTube*`, `TikTok` and `Instagram*` in the title or abstract. **Preview**
shows what would be hidden before anything changes. Hidden records stay in the
run (choose *Hidden by keyword filters* in the queue to see them), records with a
missing abstract that mention no term stay in the queue as *unverifiable*, and a
filter can be switched off at any time.

## 6. Screen

**Review** starts with the paper and decision form, under one toolbar with the review steps, position, *Previous*/*Next* and
*Focus mode*. The ☰ button in that toolbar opens or collapses the queue (the browser remembers
the choice); on a phone it opens the queue as a drawer. On wide screens the decision
form stays beside the paper while you read.
For each record, assess the criteria, choose a decision and write a rationale.
Exclusions need an exclusion code and a quote from the record. Use `j` and `k`
to move through the queue. The queue resumes your last paper and filters within the browser tab; a fresh
queue opens on the first record still awaiting a decision, and *Save & next* jumps to the next such record (wrapping around),
skipping ones already decided.

Every view has its own address, so you can bookmark or share a paper and use the
browser's back and forward buttons:

| Path | Opens |
|---|---|
| `/runs/RUN/screen` | Screening queue at the saved position, or first unreviewed record |
| `/runs/RUN/screen/RECORD` | A specific record (`eligibility` or `coding` instead of `screen` in full-text runs) |
| `/runs/RUN/protocol`, `/duplicates`, `/filters`, `/import`, `/search` | The other sections of that run |

`/`, `/app`, and `/runs/RUN` open Home. Home highlights the next action;
**Continue reviewing** resumes work in the relevant stage. An unknown run or record shows a notice and
falls back to the queue.

Saving a new decision never overwrites the old one: the full history is under
**History & provenance → Decision history**. If someone else (or an agent) decided in the meantime, Crivo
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

**Findings → Export this project** downloads everything: the frozen protocol, raw imports,
records, every decision and the audit log. For a restorable copy of the whole
workspace, run `crivo backup backups/2026-11-08.sqlite` (see
[Data and backups](data-and-backups.md)).

## Working with an AI agent

Crivo is designed so an agent can do the clerical work (drafting queries,
importing, flagging) while you keep the judgment. See [Working with agents](agents.md).

## Focused review

In **Review**, choose **Focus mode** to hide the application bar,
run summary and record queue. On wide screens, the paper and assessment appear
side by side. Use **Previous** and **Next** (or `k` and `j` outside form fields)
to move through the current filtered queue. **Exit focus mode** restores the
workspace without clearing the assessment.

For title/abstract screening, the abstract starts expanded. In a full-text run,
an attached PDF opens in an inline reader and the abstract can be expanded for
reference. The original file links remain available when a browser cannot show
PDFs. Missing full text remains a retrieval gap, never an automatic exclusion.

**Save assessment** keeps the current paper open; **Save & next** moves to the
next paper only after a successful save. Navigation warns before discarding an
unsaved assessment. A failed or conflicting save retains the entered assessment
and does not advance. Drafts are not persisted across reloads; the browser warns
before leaving with unsaved changes. Existing stage-specific counters and
append-only decision history are unchanged.

## Full-text eligibility before coding

Full-text runs now start at **1. Full-text eligibility**. Read the paper and
choose **Retain for coding**, **Exclude**, or **Unsure / revisit**. Retention
opens the paper for **2. Detailed coding**; it does not create a coding judgment
or establish final inclusion. Exclusion requires an exclusion code from the
run's frozen method, a rationale, and a supporting quote or page/section
reference. Unsure papers remain in the unreviewed queue. Missing files or
missing information are retrieval/verification gaps, not exclusion reasons.

Eligibility reviews have their own append-only history. Existing coding and
screening judgments remain unchanged, as do the frozen criteria. Papers excluded
at eligibility are retained in the first-step queue and exports; no deletion
occurs. Revising eligibility away from retention removes the paper from the
coding queue while preserving any earlier coding.

In focus mode, `R`, `E`, and `U` select retain, exclude, and unsure. When exclusion
is selected, number keys `1`–`9` select the corresponding displayed reason.
`Ctrl+Enter` (or `Cmd+Enter`) saves and advances; `J`/`K` navigate; `F` toggles
focus mode. Letter/number shortcuts do not run while typing in a form field,
and selecting a decision never saves it automatically. Click outside an embedded
PDF before using review shortcuts, since the PDF viewer handles its own keys.

### Reading on a phone

In focus mode, **Read** and **Decide** at the bottom switch between the paper and
its assessment. The bottom controls also navigate papers and expose **Save & next**
while deciding. Switching between reading and deciding keeps the draft and reading
position; advancing to another paper starts its reading view.

**Readable text** extracts text locally from the selected PDF and reflows it for
small screens. Use **A− / A+** to adjust the font. Page numbers refer to PDF pages,
which may differ from the article's printed pagination. The document selector
also supports supplementary PDFs. **Original PDF** and its open-in-new-tab link
remain available for figures, tables, quotations and complex layouts. Extraction
can change reading order, so verify evidence against the original before saving.

The optional text reader requires Poppler's `pdftotext` executable on the server
or local computer. The private application image includes it; the core keeps
zero required Python dependencies. Extraction uses no external service and does
not alter the PDF or store an automatic judgment. Scanned PDFs with no text layer
show an explicit fallback to the original; this reader does not perform OCR.
