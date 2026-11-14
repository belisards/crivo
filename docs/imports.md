# Importing database exports

Crivo can reproduce searches that used Scopus, Web of Science (WoS) or SciELO
Citation Index in addition to OpenAlex. Crivo has no connector for these
databases and never contacts them. You run the query on the database website,
export the results to a file, and import the file. The parsers in
`crivo.formats` work offline and only read the file you give them.

## Intended usage

```sh
crivo import RUN FILE --query NAME --format FMT \
  --reported-count N --executed-at DATE --interface TEXT
```

- `--query` is the protocol query that this export reproduces.
- `--format` is one of the format names below. Omit it to use automatic
  detection, which is best effort.
- `--reported-count` is the hit count that the database website showed for the
  query. Record it at import, so a reviewer can compare it with the number of
  imported records.
- `--executed-at` is the date when you ran the query on the website.
- `--interface` names the website and settings, for example
  `Scopus web, Advanced search, TITLE-ABS-KEY`.

The CLI flags are the intended interface. Check `python -m crivo import --help`
for the flags that your version supports.

## Formats

| Name | Source | How to export |
|---|---|---|
| `scopus-csv` | Scopus | Select all results, Export, CSV. Select all field groups, including *Abstract & keywords*. |
| `wos-tab` | Web of Science, SciELO Citation Index (on the WoS platform) | Export, *Tab delimited file*, Record content *Full Record*. |
| `wos-plain` | Web of Science, SciELO Citation Index | Export, *Plain text file*, Record content *Full Record*. |
| `ris` | Scopus, WoS, SciELO, reference managers | Export as RIS with abstracts. |
| `crivo-json` | Crivo or your own scripts | A JSON array of records, or an object with a `records` array. Records pass through unchanged. |

WoS exports at most 1,000 records (Tab delimited, Plain text) per file, and
Scopus limits CSV exports by size. Split large result sets into several exports
and import each file. Keep the original export files with your review data.

Files can be UTF-8 (with or without a byte order mark) or UTF-16 (WoS tab files
are sometimes UTF-16LE). Other encodings cause an error; export again as UTF-8.

## Strict parsing

Every row in the file must become a record. A row or record without a title
causes an error that names its row or record numbers. Crivo never skips it.
Other errors are malformed tag lines, RIS records without `ER`, rows with more
columns than the header, and invalid JSON. Nothing is imported when a parser
reports an error.

Missing abstracts stay empty. Scopus `[No abstract available]` becomes an empty
abstract. Crivo never invents field values.

## Field mapping

Each record also keeps `raw`: the original row or tag map as text, so no
exported field is lost. Multi-value RIS tags are joined with line breaks in
`raw`.

| Crivo field | RIS | Scopus CSV | WoS tab / plain text |
|---|---|---|---|
| `title` | `TI`, `T1` | `Title` | `TI` |
| `abstract` | `AB`, `N2` | `Abstract` | `AB` |
| `authors` | all `AU` and `A1`, joined with `; ` | `Authors` as given | `AF`, else `AU` |
| `year` | `PY`, `Y1`, `DA` (first 4 digits) | `Year` | `PY`, else `EA` |
| `doi` | `DO` | `DOI` | `DI` |
| `url` | `UR` | `Link` | (empty) |
| `venue` | `JO`, `JF`, `T2`, `JA`, `J2` | `Source title` | `SO` |
| `type` | `TY` | `Document Type` | `DT`, else `PT` |
| `language` | `LA` | `Language of Original Document` | `LA` |
| `keywords` | all `KW`, joined with `; ` | `Author Keywords` | `DE` |
| `source_id` | `ID`, `AN`, or the `eid=` value in a Scopus `UR` | `EID` (`2-s2.0-...`) | `UT` (`WOS:...`, `SCIELO:...`) |
| `source_database` | from `DB` / `DP`, or `scopus` for a Scopus EID | `scopus` | `wos` for `WOS:`, `scielo_ci` for `SCIELO:`, else empty |

DOIs are stored lowercase without a `https://doi.org/` prefix. Text fields have
runs of whitespace and line breaks collapsed into single spaces. In WoS plain
text, continuation lines of author and address tags are separate values;
continuation lines of other tags, such as `TI` and `AB`, join with a space.

## Python API

```python
from crivo.formats import FORMATS, detect, parse

fmt = detect(data) or 'ris'  # data is bytes
records = parse(fmt, data)  # list of dicts; raises ValueError
```
