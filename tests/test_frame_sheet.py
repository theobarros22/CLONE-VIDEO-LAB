import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from frame_sheet import (
    StateFrameCache,
    coupled_gaze_and_head,
    frame_csv_to_performance_cues,
    frame_csv_to_state_plan,
    lyrics_to_phonetic_visemes,
    timeline_to_frame_csv,
)


class FrameSheetTest(unittest.TestCase):
    def test_csv_roundtrip_preserves_visemes_impacts_and_real_blinks(self):
        edl = {
            "fps": 24,
            "duracao_quadros": 6,
            "trilhas": [
                {"id": "fundos", "itens": [{"id": "fun_1", "t0": 0, "t1": 6, "param": {"rotulo": "SH_01"}}]},
                {"id": "legendas", "itens": [{"id": "leg_1", "t0": 0, "t1": 6, "param": {"texto": "Sangue latino"}}]},
                {
                    "id": "performance",
                    "itens": [
                        {"tipo": "visema", "t0": 1, "t1": 4, "param": {"cantor": "ney", "visema": "D"}},
                        {"tipo": "visema", "t0": 2, "t1": 5, "param": {"cantor": "joao", "visema": "C"}},
                        {"tipo": "impacto", "t0": 2, "t1": 4, "param": {"instrumento": "cordas", "personagem": "joao", "intensidade": 0.8}},
                    ],
                },
            ],
        }
        csv_text = timeline_to_frame_csv(
            edl,
            characters=["joao", "ney", "gerson"],
            positions_x={"joao": 227.0, "ney": 543.0, "gerson": 866.0},
        )
        plan = frame_csv_to_state_plan(csv_text)
        # Frame 1: only Ney sings -> Joao looks R, Gerson looks L, head coupled to gaze!
        self.assertEqual(plan[1]["joao"]["gaze"], "R")
        self.assertEqual(plan[1]["joao"]["head_dir"], "R")
        self.assertEqual(plan[1]["gerson"]["gaze"], "L")
        self.assertIsInstance(plan[0]["joao"]["blink"], bool)
        self.assertTrue(plan[0]["joao"]["blink"])

        cues = frame_csv_to_performance_cues(csv_text)
        self.assertIn({"tipo": "visema", "t0": 1, "t1": 4, "param": {"cantor": "ney", "visema": "D", "manual": True}}, cues)
        self.assertIn({"tipo": "visema", "t0": 2, "t1": 5, "param": {"cantor": "joao", "visema": "C", "manual": True}}, cues)
        self.assertIn(
            {"tipo": "impacto", "t0": 2, "t1": 4, "param": {"instrumento": "cordas", "personagem": "joao", "intensidade": 0.8, "manual": True}},
            cues,
        )

    def test_coupled_gaze_never_disagrees_with_head_direction(self):
        pos = {"joao": 200.0, "ney": 540.0, "gerson": 880.0}
        self.assertEqual(coupled_gaze_and_head("joao", {"ney"}, pos), ("R", "R"))
        self.assertEqual(coupled_gaze_and_head("gerson", {"ney"}, pos), ("L", "L"))
        self.assertEqual(coupled_gaze_and_head("ney", {"ney"}, pos), ("M", "M"))

    def test_portuguese_and_english_lyrics_produce_distinct_visemes(self):
        caps = [
            {"t0": 0, "t1": 16, "param": {"texto": "Meu sangue latino"}},
            {"t0": 18, "t1": 32, "param": {"texto": "Out on the wiley windy moors"}},
        ]
        cues = lyrics_to_phonetic_visemes(caps, fps=24, singer="ney", total_frames=36)
        shapes = {c["param"]["visema"] for c in cues}
        self.assertIn("A", shapes)  # bilabial 'M'
        self.assertIn("D", shapes)  # open vowel 'a'
        self.assertTrue(len(shapes) >= 3)

    def test_state_frame_cache_memoizes_repeated_poses(self):
        cache = StateFrameCache(max_entries=4)
        calls = 0

        def render():
            nonlocal calls
            calls += 1
            return [1, 2, 3]

        a = cache.get_or_render(("SH_01", "D", 0), render)
        b = cache.get_or_render(("SH_01", "D", 0), render)
        a.append(99)
        self.assertEqual(calls, 1)
        self.assertEqual(cache.hits, 1)
        self.assertEqual(b, [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
