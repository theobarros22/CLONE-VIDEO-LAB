import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from timeline_export import timeline_to_breakdown, timeline_to_srt


class TimelineExportTest(unittest.TestCase):
    def test_preserves_edited_frames_and_captions(self):
        edl = {'fps': 24, 'trilhas': [
            {'id': 'fundos', 'itens': [{'t0': 24, 't1': 60, 'param': {'shot_index': 2}}]},
            {'id': 'legendas', 'itens': [{'t0': 30, 't1': 48, 'param': {'texto': 'TESTE'}}]},
        ]}
        self.assertEqual(timeline_to_breakdown(edl)['shots'], [{'start': 1.0, 'end': 2.5}])
        self.assertIn('00:00:01,250 --> 00:00:02,000\nTESTE', timeline_to_srt(edl))


if __name__ == '__main__':
    unittest.main()
