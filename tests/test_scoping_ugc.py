"""Method 0.17 widens the recommended object to any UGC while frozen 0.16 runs keep their meaning."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from crivo.core import Store
from crivo.plugins import SCOPING_UGC, SCOPING_VIDEO


class ScopingUGC(unittest.TestCase):
    def test_runs_freeze_their_own_object_rule(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / 'review.sqlite')
            config = {'version': '1', 'question': 'Q', 'criteria': {'context': 'UGC'}, 'queries': [], 'active_stage': 'full_text'}
            with patch('crivo.core.validate_config', side_effect=lambda cfg, reg: reg.method(cfg['method'])):
                video = store.create_run('v0.16', {**config, 'method': 'scoping_video'})
                ugc = store.create_run('v0.17', {**config, 'method': 'scoping_ugc'})
            self.assertIn('video', video['snapshot']['method_snapshot']['exclusion_codes']['E03'])
            self.assertNotIn('video', ugc['snapshot']['method_snapshot']['exclusion_codes']['E03'])
            self.assertEqual(ugc['snapshot']['method_snapshot']['version'], '0.17.0')
            self.assertEqual(SCOPING_UGC['eligibility_decisions'], SCOPING_VIDEO['eligibility_decisions'])
            self.assertEqual(set(SCOPING_UGC['exclusion_codes']), set(SCOPING_VIDEO['exclusion_codes']))


if __name__ == '__main__':
    unittest.main()
