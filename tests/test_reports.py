import json
import tempfile
import unittest
from pathlib import Path

from crivo.core import Store
from crivo.errors import Conflict, NotFound


class Reports(unittest.TestCase):
    def test_history_conflicts_isolation_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / 'test.sqlite')
            config = json.loads((Path(__file__).resolve().parents[1] / 'examples/protocol.json').read_text())
            first = store.create_run('First', config)['id']
            second = store.create_run('Second', config)['id']
            self.assertEqual(store.report(first)['revision'], 0)
            store.save_report(first, 'Initial draft', 0)
            with self.assertRaises(Conflict):
                store.save_report(first, 'Stale overwrite', 0)
            store.save_report(first, 'Revised draft', 1)
            self.assertEqual(Store(store.path).report(first)['body'], 'Revised draft')
            self.assertEqual(store.report(second)['body'], '')
            self.assertEqual(store.export(first)['report']['revision'], 2)
            with store.connect() as db:
                rows = db.execute('SELECT body FROM reports WHERE run_id=? ORDER BY revision', (first,)).fetchall()
            self.assertEqual([row[0] for row in rows], ['Initial draft', 'Revised draft'])
            with self.assertRaises(NotFound):
                store.save_report('missing', '', 0)
            for body, revision in [(None, 2), ('x' * 1_000_001, 2), ('valid', True), ('valid', -1)]:
                with self.assertRaises(ValueError):
                    store.save_report(first, body, revision)
