import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import render_papercraft_mp4 as renderer


class RendererCapabilityTest(unittest.TestCase):
    def test_cdp_preserves_odd_frame_events_on_the_next_pose(self):
        timeline = {'fps': 24, 'trilhas': [{'id': 'performance', 'itens': [
            {'tipo': 'visema', 't0': 1, 't1': 2, 'param': {'cantor': 'john', 'visema': 'D'}},
            {'tipo': 'impacto', 't0': 1, 't1': 2, 'param': {'instrumento': 'bumbo', 'intensidade': 0.8}},
        ]}]}
        poses = renderer._prepare_cdp_performance(timeline, 24)
        self.assertEqual(poses[1], ({"john": 3, "paul": 0, "george": 0, "ringo": 0}, 0.8))

    def test_cdp_keeps_simultaneous_singers_separate(self):
        timeline = {'fps': 24, 'trilhas': [{'id': 'performance', 'itens': [
            {'tipo': 'visema', 't0': 2, 't1': 4, 'param': {'cantor': 'john', 'visema': 'D'}},
            {'tipo': 'visema', 't0': 2, 't1': 4, 'param': {'cantor': 'paul', 'visema': 'F'}},
        ]}]}
        mouths, _ = renderer._prepare_cdp_performance(timeline, 24)[1]
        self.assertEqual((mouths['john'], mouths['paul'], mouths['george']), (3, 4, 0))

    def test_fallback_does_not_silently_discard_performance(self):
        timeline = {'trilhas': [{'id': 'performance', 'itens': [
            {'tipo': 'visema', 't0': 0, 't1': 2, 'param': {'cantor': 'john', 'visema': 'D'}}
        ]}]}
        with patch.object(renderer, 'find_headless_browser', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'performance.*Chrome/Edge'):
                renderer.render_video(timeline=timeline)


if __name__ == '__main__':
    unittest.main()
