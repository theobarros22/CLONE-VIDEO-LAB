import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import animate_raul_9x16 as raul


class RaulPerformanceTest(unittest.TestCase):
    def test_resolves_visemes_and_hits_with_manual_priority(self):
        edl = {
            "fps": 24,
            "trilhas": [
                {
                    "id": "performance",
                    "itens": [
                        {"tipo": "visema", "t0": 2, "t1": 6, "param": {"cantor": "raul", "visema": "D"}},
                        {"tipo": "impacto", "t0": 4, "t1": 6, "param": {"instrumento": "bumbo", "personagem": "raul", "intensidade": 0.4, "manual": True}},
                        {"tipo": "impacto", "t0": 4, "t1": 6, "param": {"instrumento": "bumbo", "personagem": "raul", "intensidade": 0.95, "manual": False}},
                    ],
                }
            ],
        }
        visemes, hits = raul.prepare_raul_performance(edl, 24)
        self.assertEqual(visemes[1]["raul"], "D")
        self.assertEqual(visemes[2]["raul"], "D")
        self.assertEqual(hits["bumbo:raul"][2], 0.4)

    def test_cutouts_pass_connected_component_and_edge_qc(self):
        master = Path(__file__).resolve().parents[1] / "assets/frames_aprovacao/raul_9x16_banda_de_papel_master.jpg"
        if not master.is_file():
            self.skipTest("Frame mestre do Raul Seixas não disponível")
        rig = raul.build_raul_marionette_rig(master)
        for name, metrics in rig["qc_report"].items():
            self.assertEqual(metrics["components"], 1, name)
            self.assertEqual(metrics["detached_pixels"], 0, name)
            self.assertFalse(metrics["touches_edge"], name)

    def test_frame_applies_edl_viseme_and_chord_hit(self):
        master = Path(__file__).resolve().parents[1] / "assets/frames_aprovacao/raul_9x16_banda_de_papel_master.jpg"
        if not master.is_file():
            self.skipTest("Frame mestre do Raul Seixas não disponível")
        rig = raul.build_raul_marionette_rig(master)
        perf = ({3: {"raul": "D"}}, {"cordas:raul": {3: 0.8}})
        with patch.object(raul, "render_raul_head_with_viseme") as head_fn:
            out = raul.render_raul_frame_12fps(
                3, 0.25, rig, {}, 0.0, 0.0, 0.0, [(0.0, 4.0, "master_full", "cut")], show_banners=False, performance=perf
            )
        self.assertEqual(out.shape, (1920, 1080, 3))
        self.assertEqual(head_fn.call_args.args[4], "D")


if __name__ == "__main__":
    unittest.main()
