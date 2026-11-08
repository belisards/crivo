import argparse
import json
import sqlite3
import sys
from .core import Store
from .server import serve

def read(path):
    with open(path, encoding='utf-8') as file:
        return json.load(file)

def main():
    parser = argparse.ArgumentParser(description='Colmeia — JSON in/out; no interactive prompts')
    parser.add_argument('--db', default='.workspace/colmeia.sqlite')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('bootstrap-owner')
    sub.add_parser('methods')
    sub.add_parser('runs')
    create = sub.add_parser('create')
    create.add_argument('name')
    create.add_argument('config')
    for command in ['records', 'export', 'dedupe', 'import', 'annotate', 'restore', 'search']:
        p = sub.add_parser(command)
        p.add_argument('run')
        if command == 'dedupe':
            p.add_argument('--apply', action='store_true')
        if command == 'import':
            p.add_argument('file')
            p.add_argument('--source', required=True)
            p.add_argument('--query', default='')
        if command == 'annotate':
            p.add_argument('record')
            p.add_argument('file')
        if command == 'restore':
            p.add_argument('record')
        if command == 'search':
            p.add_argument('provider')
            p.add_argument('query_name')
    p = sub.add_parser('serve')
    p.add_argument('--port', type=int, default=8765)
    p.add_argument('--auth-provider')
    p.add_argument('--private', action='store_true')
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--public-url')
    args = parser.parse_args()
    try:
        store = Store(args.db)
        command = args.command
        if command == 'serve':
            serve(store, args.port, args.auth_provider, args.host, args.private, args.public_url)
            return
        if command == 'bootstrap-owner':
            from .accounts import Accounts
            result = {'invite_token': Accounts(store).bootstrap(), 'expires_in_hours': 24}
        elif command == 'methods': result = list(store.registry.methods.values())
        elif command == 'runs': result = store.runs()
        elif command == 'create': result = store.create_run(args.name, read(args.config))
        elif command == 'records': result = store.records(args.run)
        elif command == 'export': result = store.export(args.run)
        elif command == 'dedupe': result = store.deduplicate(args.run, args.apply)
        elif command == 'restore': result = store.restore(args.run, args.record)
        elif command == 'import': result = store.import_records(args.run, args.source, args.query, read(args.file))
        elif command == 'annotate': result = store.annotate(args.run, args.record, read(args.file))
        elif command == 'search': result = store.search(args.run, args.provider, args.query_name)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError, sqlite3.IntegrityError) as exc:
        print(json.dumps({'error': str(exc)}), file=sys.stderr)
        sys.exit(1)
