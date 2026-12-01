import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import animate_secos_9x16 as secos


class SecosPerformanceTest(unittest.TestCase):
    def test_resolves_voice_and_targeted_movement_at_12fps(self):
        edl = {"fps": 24, "trilhas": [{"id": "performance", "itens": [
            {"tipo": "visema", "t0": 2, "t1": 4, "param": {"cantor": "ney", "visema": "D"}},
            {"tipo": "visema", "t0": 2, "t1": 4, "param": {"cantor": "joao", "visema": "C"}},
            {"tipo": "visema", "t0": 2, "t1": 4, "param": {"cantor": "gerson", "visema": "E"}},
            {"tipo": "impacto", "t0": 2, "t1": 4, "param": {"instrumento": "cordas", "personagem": "joao", "intensidade": .8}},
            {"tipo": "impacto", "t0": 4, "t1": 6, "param": {"instrumento": "bumbo", "personagem": "ney", "intensidade": .9}},
        ]}]}
        visemes, hits = secos.prepare_secos_performance(edl, 24)
        self.assertEqual(visemes[1]["ney"], "D")
        self.assertEqual(visemes[1]["joao"], "C")
        self.assertEqual(visemes[1]["gerson"], "E")
        self.assertEqual(hits["cordas:joao"][1], .8)
        self.assertEqual(hits["bumbo:ney"][2], .9)
        self.assertNotIn("cordas:gerson", hits)

    def test_frame_applies_trio_visemes_and_joao_stroke(self):
        master = Path(__file__).resolve().parents[1] / "assets/frames_aprovacao/secos_9x16_banda_de_papel_master.jpg"
        if not master.is_file():
            self.skipTest("Frame mestre Secos não disponível")
        rig = secos.build_secos_marionette_rig(master)
        performance = ({4: {"ney": "D", "joao": "C", "gerson": "F"}}, {"cordas:joao": {4: .8}})
        with patch.object(secos, "render_ney_kabuki_head_with_viseme") as mouth_ney, \
             patch.object(secos, "render_side_musician_mouth") as mouth_side, \
             patch.object(secos, "draw_secos_strumming_arm_fk") as arms:
            secos.render_secos_frame_12fps(4, 4 / 12, rig, {}, 0, 0, 0, [(0, 4, "master_full", "cut")], show_banners=False, performance=performance)
        self.assertEqual(mouth_ney.call_args.args[3], "D")
        side_calls = {call.args[1]: call.args[2] for call in mouth_side.call_args_list}
        self.assertEqual(side_calls, {"joao": "C", "gerson": "F"})
        angles = {call.args[1]: call.args[2] for call in arms.call_args_list}
        self.assertAlmostEqual(angles["joao"], 11.2)
        self.assertEqual(angles["gerson"], 0)

    def test_manual_hit_has_priority_over_automatic_collision(self):
        edl = {"fps": 24, "trilhas": [{"id": "performance", "itens": [
            {"tipo": "impacto", "t0": 2, "t1": 4, "param": {"instrumento": "cordas", "personagem": "joao", "intensidade": .3, "manual": True}},
            {"tipo": "impacto", "t0": 2, "t1": 4, "param": {"instrumento": "cordas", "personagem": "joao", "intensidade": .9, "manual": False}},
        ]}]}
        _, hits = secos.prepare_secos_performance(edl, 24)
        self.assertEqual(hits["cordas:joao"][1], .3)
        edl["trilhas"][0]["itens"] = [
            {"tipo": "impacto", "t0": 2, "t1": 4, "param": {"instrumento": "cordas", "personagem": "joao", "intensidade": .9}},
            {"tipo": "impacto", "t0": 2, "t1": 4, "param": {"instrumento": "cordas", "personagem": "joao", "intensidade": .2}},
        ]
        _, hits = secos.prepare_secos_performance(edl, 24)
        self.assertEqual(hits["cordas:joao"][1], .9)

    def test_frame_applies_ney_viseme_and_joao_stroke(self):
        master = Path(__file__).resolve().parents[1] / '.tools/secos-validation/master.jpg'
        if not master.is_file():
            self.skipTest('Frame mestre local não disponível')
        rig = secos.build_secos_marionette_rig(master)
        performance = ({4: {'ney': 'D'}}, {'cordas:joao': {4: .8}})
        with patch.object(secos, 'render_ney_kabuki_head_with_viseme') as mouth, \
             patch.object(secos, 'draw_secos_strumming_arm_fk') as arms:
            secos.render_secos_frame_12fps(4, 4 / 12, rig, {}, 0, 0, 0, [(0, 4, 'master_full', 'cut')], show_banners=False, performance=performance)
        self.assertEqual(mouth.call_args.args[3], 'D')
        angles = {call.args[1]: call.args[2] for call in arms.call_args_list}
        self.assertAlmostEqual(angles['joao'], 11.2)
        self.assertEqual(angles['gerson'], 0)


if __name__ == "__main__":
    unittest.main()
