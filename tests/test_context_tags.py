"""Versioned context decisions and article tags preserve old runs and coding gates."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from crivo.core import Store
from crivo.errors import Conflict, CrivoError


class ContextTags(unittest.TestCase):
    def test_context_history_conflict_and_run_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'review.sqlite')
            config = {'version': '0.16', 'question': 'Q', 'criteria': {'context': 'Video UGC'}, 'queries': [], 'active_stage': 'full_text'}
            # Simulate runs frozen by an earlier Crivo release.
            with patch('crivo.core.validate_config', side_effect=lambda cfg, reg: reg.method(cfg.get('method', 'scoping'))):
                old = store.create_run('Old', config)['id']
                new = store.create_run('New', {**config, 'method': 'scoping_video'})['id']
            for run in [old, new]:
                store.import_records(run, 'fixture', '', [{'title': 'Review of recommendations'}])
            old_record = store.records(old)[0]['id']
            record = store.records(new)[0]['id']
            note = {
                'decision': 'context',
                'reviewer': 'agent/test',
                'actor_type': 'agent',
                'rationale': 'Literature review kept separately',
                'tags': ['literature_review'],
                'expected_previous': None,
            }
            with self.assertRaises(CrivoError):
                store.review_eligibility(old, old_record, note)
            first = store.review_eligibility(new, record, note)
            with self.assertRaises(Conflict):
                store.review_eligibility(new, record, note)
            with self.assertRaises(CrivoError):
                store.annotate(
                    new,
                    record,
                    {
                        'stage': 'full_text',
                        'decision': 'avancar',
                        'reviewer': 'agent/test',
                        'actor_type': 'agent',
                        'rationale': 'Coding',
                        'expected_previous': None,
                        'expected_eligibility': first['id'],
                    },
                )
            with self.assertRaises(CrivoError):
                store.review_eligibility(new, record, {**note, 'expected_previous': first['id'], 'tags': ['invented']})
            store.review_eligibility(
                new, record, {**note, 'expected_previous': first['id'], 'tags': ['literature_review', 'systematic_review_meta_analysis']}
            )
            history = store.records(new)[0]['eligibility']
            self.assertEqual(len(history), 2)
            self.assertEqual(history[0]['data']['tags'], ['literature_review'])
            self.assertEqual(history[1]['data']['supersedes'], first['id'])
            self.assertEqual(store.records(old)[0]['eligibility'], [])
            self.assertEqual(store.run(old)['snapshot']['method_snapshot']['exclusion_codes']['E02'], 'Publication type/status')
            self.assertEqual(
                store.run(new)['snapshot']['method_snapshot']['exclusion_codes']['E02'], 'Proposed, simulated or offline system only'
            )

    def test_context_suggestion_preserves_exclusion_until_human_accepts(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'review.sqlite')
            config = {'version': '0.16', 'question': 'Q', 'criteria': {'context': 'Video UGC'}, 'queries': [], 'method': 'scoping_video'}
            with patch('crivo.core.validate_config', side_effect=lambda cfg, reg: reg.method(cfg['method'])):
                run = store.create_run('New', config)['id']
            store.import_records(run, 'fixture', '', [{'title': 'Review'}])
            record = store.records(run)[0]['id']
            old = store.review_eligibility(
                run,
                record,
                {
                    'decision': 'exclude',
                    'exclusion_code': 'E06',
                    'location': 'Methods',
                    'reviewer': 'ana',
                    'rationale': 'Review only',
                    'expected_previous': None,
                },
            )
            change = {
                'kind': 'change',
                'target': 'eligibility',
                'actor_type': 'agent',
                'reviewer': 'agent/test',
                'rationale': 'Keep review for context',
                'expected_previous': old['id'],
                'changes': {'decision': 'context', 'exclusion_code': '', 'tags': ['literature_review']},
            }
            with self.assertRaises(Conflict):
                store.suggest(run, record, {**change, 'expected_previous': None})
            suggestion = store.suggest(run, record, change)
            self.assertEqual(len(store.records(run)[0]['eligibility']), 1)
            store.resolve_suggestion(run, suggestion['id'], {'action': 'accept', 'reviewer': 'ana'})
            history = store.records(run)[0]['eligibility']
            self.assertEqual(history[0]['data']['decision'], 'exclude')
            self.assertEqual(history[-1]['data']['decision'], 'context')
            self.assertEqual(history[-1]['data']['tags'], ['literature_review'])
            self.assertEqual(history[-1]['data']['actor_type'], 'human')
