"""Regression coverage for combining preserved workspace and feature branches."""

import copy
import tempfile
import unittest
from pathlib import Path

from crivo.core import Store
from crivo.errors import Conflict


class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / 'review.sqlite')
        self.config = {'version': '1', 'question': 'Q', 'criteria': {'scope': 'UGC'}, 'queries': [], 'method': 'scoping_ugc'}

    def test_revision_preserves_frozen_method_and_history_after_plugin_changes(self):
        parent = self.store.create_run('Original', self.config)
        self.store.import_records(parent['id'], 'fixture', '', [{'title': 'Context paper'}])
        record = self.store.records(parent['id'])[0]
        self.store.review_eligibility(
            parent['id'],
            record['id'],
            {
                'decision': 'context',
                'reviewer': 'agent/integration-test',
                'actor_type': 'agent',
                'rationale': 'Context fixture',
                'expected_previous': None,
            },
        )
        before = self.store.export(parent['id'])
        self.store.registry.methods['scoping_ugc'] = {**self.store.registry.methods['scoping_ugc'], 'exclusion_codes': {'E03': 'Changed'}}
        for i in range(2):
            if i:
                del self.store.registry.methods['scoping_ugc']
            latest = self.store.project(parent['project_id'])['latest_run_id']
            config = {**copy.deepcopy(parent['snapshot']), 'version': str(i + 2)}
            config.pop('method_snapshot')
            revision = self.store.create_run(
                f'Revision {i}', config, project_id=parent['project_id'], parent_run_id=parent['id'], expected_previous=latest
            )
            self.assertEqual(revision['snapshot']['method_snapshot'], parent['snapshot']['method_snapshot'])
            self.assertEqual(self.store.records(revision['id']), [])
            self.assertEqual(self.store.export(parent['id']), before)
            with self.assertRaises(Conflict):
                self.store.create_run(
                    'Stale', config, project_id=parent['project_id'], parent_run_id=parent['id'], expected_previous=latest
                )
        changed = self.store.create_run(
            'Explicit method change',
            {**self.config, 'method': 'jbi_scoping'},
            project_id=parent['project_id'],
            parent_run_id=parent['id'],
            expected_previous=revision['id'],
        )
        self.assertEqual(changed['snapshot']['method'], 'jbi_scoping')

    def test_search_only_connector_preview_has_no_side_effects(self):
        calls = []

        def connector(query, config):
            calls.append(query)
            return [{'title': 'Fixture result'}]

        self.store.registry.search['fixture'] = connector
        run = self.store.create_run('Search', {**self.config, 'queries': [{'name': 'q', 'source': 'fixture', 'query': 'exact'}]})
        before = self.store.export(run['id'])
        preview = self.store.search(run['id'], 'fixture', 'q', count_only=True)
        self.assertFalse(preview['supported'])
        self.assertIsNone(preview['reported_count'])
        self.assertEqual(calls, [])
        self.assertEqual(self.store.export(run['id']), before)
        self.assertEqual(self.store.search(run['id'], 'fixture', 'q')['received'], 1)
        self.assertEqual(len(calls), 1)
