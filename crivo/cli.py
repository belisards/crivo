"""JSON command-line adapter. Output is JSON on stdout; failures are JSON on stderr with exit status 1."""

import argparse
import json
import sqlite3
import sys

from . import __version__
from .core import Store
from .errors import NotFound
from .server import serve


def read(path):
    with open(path, encoding='utf-8') as file:
        return json.load(file)


def import_file(store, args):
    with open(args.file, 'rb') as file:
        content = file.read()
    names = {q['name'] for q in store.run(args.run)['snapshot']['queries']}
    linked = args.query in names
    extra = args.format != 'auto' or any(v is not None for v in (args.reported_count, args.executed_at, args.interface))
    warnings = []
    if args.query and not linked:
        if extra:
            raise NotFound(f'Named query not found: {args.query}')
        warnings.append(f'{args.query!r} is not a named query of this run; it is stored as free text without a link.')
    result = store.import_export(
        args.run,
        content=content,
        filename=args.file,
        fmt=args.format,
        query_name=args.query if linked else None,
        source=args.source,
        query=None if linked else args.query,
        reported_count=args.reported_count,
        executed_at=args.executed_at,
        interface=args.interface,
    )
    return {**result, 'warnings': warnings + result['warnings']}


def parser():
    root = argparse.ArgumentParser(prog='crivo', description='Crivo: local-first, auditable literature reviews.')
    root.add_argument('--version', action='version', version=f'crivo {__version__}')
    root.add_argument('--db', default='.workspace/crivo.sqlite', help='workspace database (default: %(default)s)')
    sub = root.add_subparsers(dest='command', required=True, metavar='COMMAND')

    def command(name, help_text, *, run=False):
        p = sub.add_parser(name, help=help_text, description=help_text)
        if run:
            p.add_argument('run', help='run ID')
        return p

    command('serve', 'Open the local review workspace in the browser').add_argument('--port', type=int, default=8765)
    command('methods', 'List installed review methods')
    command('projects', 'List projects')
    p = command('project', 'Show a project and its frozen versions')
    p.add_argument('project')
    p = command('rename-project', 'Rename a project without changing its frozen runs')
    p.add_argument('project')
    p.add_argument('name')
    p.add_argument('--expected-previous', required=True, help='current project name')
    p = command('consolidate', 'Consolidate reviewed project histories without changing runs')
    p.add_argument('project')
    p.add_argument('membership', help='JSON file mapping run IDs to expected project_id and position')
    command('runs', 'List runs with their frozen snapshots')
    p = command('create', 'Create a named run from a protocol JSON file')
    p.add_argument('name')
    p.add_argument('config', help='protocol JSON file')
    p.add_argument('--project')
    p.add_argument('--parent-run')
    p.add_argument('--expected-previous', help='latest run ID observed in the project')
    command('records', 'List records, provenance, documents and decision history', run=True)
    command('export', 'Export a run with imports, records and audit events', run=True)
    command('dedupe', 'Preview (or --apply) exact duplicate links', run=True).add_argument('--apply', action='store_true')
    p = command('import', 'Import a JSON array of records or a database export file', run=True)
    p.add_argument('file')
    p.add_argument('--source', help='source id; defaults to the source of the linked --query')
    p.add_argument('--query', default='', help='name of a frozen query to link (free text is kept for legacy JSON imports)')
    p.add_argument('--format', default='auto', help='auto (default), ris, scopus-csv, wos-tab, wos-plain or crivo-json')
    p.add_argument('--reported-count', type=int, help='result count shown by the database for this query')
    p.add_argument('--executed-at', help='ISO 8601 date or date-time when the search ran')
    p.add_argument('--interface', help='database interface used, for example "Scopus advanced search"')
    p = command('search-log', 'Record a query outcome without records (executed with a count, or not executed)', run=True)
    p.add_argument('query_name')
    p.add_argument('--status', choices=['executed', 'not_executed'], required=True)
    p.add_argument('--count', type=int, help='reported result count (required when executed)')
    p.add_argument('--executed-at', help='ISO 8601 date or date-time')
    p.add_argument('--interface')
    p.add_argument('--reason', help='why the query was not executed (required when not_executed)')
    command('search-report', 'Report query execution status, per-source counts and overlap', run=True)
    p = command('compare', 'Compare the records of two runs (read-only; never copies decisions)', run=True)
    p.add_argument('other_run')
    p = command('annotate', 'Save a judgment from an annotation JSON file', run=True)
    p.add_argument('record')
    p.add_argument('file')
    p = command('eligibility', 'Save a full-text eligibility review from a JSON file', run=True)
    p.add_argument('record')
    p.add_argument('file')
    p = command('suggest', 'Add an agent eligibility suggestion from a JSON file (never a decision)', run=True)
    p.add_argument('record')
    p.add_argument('file')
    p = command('suggest-many', 'Queue agent suggestions from a JSON list of {record_id, suggestion} (never decisions)', run=True)
    p.add_argument('file')
    p = command('taxonomy-add', 'Add a version of the article taxonomy from a JSON file', run=True)
    p.add_argument('file')
    command('taxonomies', 'List the article taxonomy versions', run=True)
    p = command('code', 'Save an article-level coding from a JSON file', run=True)
    p.add_argument('record')
    p.add_argument('file')
    p = command('resolve', 'Accept or reject a change suggestion from a JSON file with action and reviewer', run=True)
    p.add_argument('suggestion')
    p.add_argument('file')
    command('restore', 'Remove a duplicate link', run=True).add_argument('record')
    p = command('search', 'Execute a named query with an installed provider', run=True)
    p.add_argument('provider')
    p.add_argument('query_name')
    p.add_argument('--count-only', action='store_true', help='only report the provider count; import nothing')
    p = command('attach', 'Attach a full-text file (PDF, XML, HTML, TXT) to a record', run=True)
    p.add_argument('record')
    p.add_argument('file')
    p.add_argument('--source', required=True)
    p.add_argument('--note', default='')
    p = command('prior-dedupe', 'Document deduplication done before an import (never links records)', run=True)
    p.add_argument('import_id')
    p.add_argument('--before', type=int, required=True, help='source records before deduplication')
    p.add_argument('--after', type=int, required=True, help='unique records after deduplication')
    p.add_argument('--method', default='', help='how duplicates were identified')
    command('filters', 'List keyword filters of a run', run=True)
    p = command('filter', 'Preview (or --apply) a post-search keyword filter', run=True)
    p.add_argument('--name', required=True)
    p.add_argument('--term', action='append', required=True, help='repeatable; end with * for prefix match (YouTube*)')
    p.add_argument('--field', action='append', help='record field to search, repeatable (default: title and abstract)')
    p.add_argument('--mode', choices=['keep', 'drop'], default='keep', help='keep or drop records that mention a term')
    p.add_argument('--apply', action='store_true')
    p = command('filter-toggle', 'Switch a keyword filter off or back on', run=True)
    p.add_argument('filter')
    p.add_argument('state', choices=['on', 'off'])
    command('backup', 'Write a consistent copy of the workspace and its full texts').add_argument('destination')
    return root


def execute(store, args):
    match args.command:
        case 'methods':
            return list(store.registry.methods.values())
        case 'projects':
            return store.projects()
        case 'project':
            return store.project(args.project)
        case 'rename-project':
            return store.rename_project(args.project, args.name, args.expected_previous)
        case 'consolidate':
            return store.consolidate_projects(args.project, read(args.membership))
        case 'runs':
            return store.runs()
        case 'create':
            return store.create_run(
                args.name,
                read(args.config),
                project_id=args.project,
                parent_run_id=args.parent_run,
                expected_previous=args.expected_previous,
            )
        case 'records':
            return store.records(args.run)
        case 'export':
            return store.export(args.run)
        case 'dedupe':
            return store.deduplicate(args.run, args.apply)
        case 'restore':
            return store.restore(args.run, args.record)
        case 'import':
            return import_file(store, args)
        case 'search-log':
            return store.search_log(
                args.run,
                args.query_name,
                args.status,
                reported_count=args.count,
                executed_at=args.executed_at,
                interface=args.interface,
                reason=args.reason,
            )
        case 'search-report':
            return store.search_report(args.run)
        case 'compare':
            return store.compare_runs(args.run, args.other_run)
        case 'eligibility':
            return store.review_eligibility(args.run, args.record, read(args.file))
        case 'annotate':
            return store.annotate(args.run, args.record, read(args.file))
        case 'suggest':
            return store.suggest(args.run, args.record, read(args.file))
        case 'suggest-many':
            return [store.suggest(args.run, item['record_id'], item['suggestion']) for item in read(args.file)]
        case 'taxonomy-add':
            return store.add_taxonomy(args.run, read(args.file))
        case 'taxonomies':
            return store.taxonomies(args.run)
        case 'code':
            return store.code(args.run, args.record, read(args.file))
        case 'resolve':
            return store.resolve_suggestion(args.run, args.suggestion, read(args.file))
        case 'search':
            return store.search(args.run, args.provider, args.query_name, count_only=args.count_only)
        case 'attach':
            with open(args.file, 'rb') as file:
                return store.attach_document(args.run, args.record, args.file, file.read(), args.source, args.note)
        case 'prior-dedupe':
            prior = {'before': args.before, 'after': args.after, 'method': args.method}
            return store.record_prior_deduplication(args.run, args.import_id, prior)
        case 'filters':
            return store.filters(args.run)
        case 'filter':
            definition = {'name': args.name, 'terms': args.term, 'fields': args.field or ['title', 'abstract'], 'mode': args.mode}
            if args.apply:
                return store.add_filter(args.run, definition)
            preview = store.preview_filter(args.run, definition)
            return {**preview, 'records': [r for r in preview['records'] if r['outcome'] != 'kept']}
        case 'filter-toggle':
            return store.set_filter_active(args.run, args.filter, args.state == 'on')
        case 'backup':
            return store.backup(args.destination)


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        store = Store(args.db)
        if args.command == 'serve':
            serve(store, args.port)
            return
        print(json.dumps(execute(store, args), ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
