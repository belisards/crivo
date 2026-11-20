"""Project grouping preserves all evidence and refuses stale changes."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from crivo.core import MIGRATIONS, Store
from crivo.errors import Conflict, CrivoError


class Projects(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'review.sqlite'
        self.store = Store(self.path)
        self.config = json.loads((Path(__file__).parents[1] / 'examples/protocol.json').read_text())

    def membership(self):
        return {r['id']: {'project_id': r['project_id'], 'position': r['position']} for r in self.store.runs()}

    def test_consolidation_and_rename_preserve_complete_history(self):
        first = self.store.create_run('original', self.config)
        second = self.store.create_run('revision', {**self.config, 'version': '2'})
        for run in (first, second):
            self.store.import_records(run['id'], 'fixture', 'exact query', [{'title': 'Same paper', 'abstract': 'Verbatim evidence.'}])
            record = self.store.records(run['id'])[0]
            self.store.annotate(
                run['id'],
                record['id'],
                {
                    'stage': 'title_abstract',
                    'decision': 'incerto',
                    'rationale': 'Uncertain evidence',
                    'reviewer': 'project-test',
                    'actor_type': 'agent',
                    'expected_previous': None,
                },
            )
        before = {r['id']: self.store.export(r['id']) for r in (first, second)}
        expected = self.membership()
        self.store.consolidate_projects(first['project_id'], expected)
        self.store.rename_project(first['project_id'], 'sistemarecomendacao', 'original')
        self.assertEqual(len(self.store.projects()), 1)
        self.assertEqual(self.store.project(first['project_id'])['name'], 'sistemarecomendacao')
        for rid, old in before.items():
            new = self.store.export(rid)
            for key in ('records', 'imports', 'filters', 'taxonomies'):
                self.assertEqual(new[key], old[key])
            for key in ('name', 'snapshot', 'hash', 'created'):
                self.assertEqual(new['run'][key], old['run'][key])
            self.assertEqual(new['events'][: len(old['events'])], old['events'])
        with self.assertRaises(Conflict):
            self.store.consolidate_projects(first['project_id'], expected)
        with self.assertRaises(Conflict):
            self.store.rename_project(first['project_id'], 'stale', 'original')

    def test_revision_conflict_and_run_isolation(self):
        first = self.store.create_run('original', self.config)
        self.store.import_records(first['id'], 'fixture', '', [{'title': 'Paper'}])
        new = self.store.create_run(
            'revision',
            {**self.config, 'version': '2'},
            project_id=first['project_id'],
            parent_run_id=first['id'],
            expected_previous=first['id'],
        )
        self.assertEqual(new['parent_run_id'], first['id'])
        self.assertEqual(new['position'], 2)
        self.assertEqual(self.store.records(new['id']), [])
        self.assertEqual(len(self.store.records(first['id'])), 1)
        with self.assertRaises(Conflict):
            self.store.create_run(
                'stale', self.config, project_id=first['project_id'], parent_run_id=first['id'], expected_previous=first['id']
            )
        with self.assertRaises(CrivoError):
            self.store.create_run(
                'bad parent', self.config, project_id=first['project_id'], parent_run_id='missing', expected_previous=new['id']
            )
        self.assertEqual(len(self.store.runs()), 2)

    def test_consolidation_refuses_new_or_missing_versions(self):
        first = self.store.create_run('one', self.config)
        second = self.store.create_run('two', self.config)
        expected = self.membership()
        self.store.create_run(
            'new', self.config, project_id=second['project_id'], parent_run_id=second['id'], expected_previous=second['id']
        )
        with self.assertRaises(Conflict):
            self.store.consolidate_projects(first['project_id'], expected)
        self.assertEqual(len(self.store.projects()), 2)

    def test_upgrade_preserves_legacy_runs(self):
        legacy = Path(self.tmp.name) / 'legacy.sqlite'
        with sqlite3.connect(legacy) as db:
            for script in MIGRATIONS[:-1]:
                db.executescript(script)
            db.execute(f'PRAGMA user_version={len(MIGRATIONS) - 1}')
            db.execute('INSERT INTO runs VALUES(?,?,?,?,?)', ('old', 'Legacy', '2026', json.dumps(self.config), 'frozen-hash'))
        upgraded = Store(legacy)
        run = upgraded.run('old')
        self.assertEqual(run['hash'], 'frozen-hash')
        self.assertEqual(run['snapshot'], self.config)
        self.assertEqual(run['project_name'], 'Legacy')
        self.assertEqual(run['position'], 1)
        self.assertEqual(len(Store(legacy).projects()), 1)
