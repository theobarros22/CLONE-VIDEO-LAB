import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from scripts import animate_marionette_9x16 as engine


class MarionettePerformanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.master_path = Path(__file__).resolve().parents[1] / "docs/gallery/07_frame_mestre_vertical_9x16_beatles.jpg"
        cls.rig = engine.prepare_marionette_rig_assets(cv2.imread(str(cls.master_path)))

    def test_viseme_and_hits_follow_saved_timeline(self):
        timeline = {"fps": 24, "trilhas": [{"id": "performance", "itens": [
            {"t0": 8, "t1": 12, "tipo": "visema", "param": {"cantor": "john", "visema": "F"}},
            {"t0": 8, "t1": 9, "tipo": "impacto", "param": {"instrumento": "cordas", "intensidade": 0.7}},
            {"t0": 8, "t1": 9, "tipo": "impacto", "param": {"instrumento": "caixa", "intensidade": 0.8}},
            {"t0": 10, "t1": 11, "tipo": "impacto", "param": {"instrumento": "bumbo", "intensidade": 0.9}},
        ]}]}

        with (
            patch.object(engine, "draw_supersampled_mouth_9x16") as mouths,
            patch.object(engine, "draw_marionette_strumming_arm") as arms,
            patch.object(engine, "draw_marionette_ringo_stick") as stick,
            patch.object(engine, "paste_rotated_rgba_with_paper_shadow") as boots,
        ):
            engine.render_marionette_frame_12fps(4, 8 / 24, self.rig, {}, 0.0, 0.0, 0.0, [],
                                                show_banners=False, timeline=timeline)
            self.assertEqual({c.args[1]: c.args[2] for c in mouths.call_args_list},
                             {"paul": "X", "george": "X", "ringo": "X", "john": "F"})
            self.assertAlmostEqual(stick.call_args.args[1], 16.0 * 0.8)
            self.assertAlmostEqual(arms.call_args.args[2], 15.5 * 0.7)
            self.assertGreater(boots.call_args.args[4], 0.0)

            mouths.reset_mock()
            boots.reset_mock()
            engine.render_marionette_frame_12fps(5, 10 / 24, self.rig, {}, 0.0, 0.0, 0.0, [],
                                                show_banners=False, timeline=timeline)
            self.assertTrue(all(c.args[4] == 0.0 for c in boots.call_args_list))

            mouths.reset_mock()
            engine.render_marionette_frame_12fps(6, 12 / 24, self.rig, {}, 0.0, 1.0, 0.0, [],
                                                show_banners=False, timeline=timeline)
            self.assertTrue(all(c.args[2] == "X" for c in mouths.call_args_list))

    def test_caption_renders_on_the_odd_frame_in_a_close_up(self):
        timeline = {"fps": 24, "trilhas": [{"id": "legendas", "itens": [
            {"t0": 9, "t1": 12, "param": {"texto": "Minha legenda"}},
        ]}]}
        with patch.object(engine, "draw_hanging_banners_1080x1920", side_effect=lambda frame, *args, **kwargs: frame) as draw:
            engine.render_marionette_frame_12fps(4, 8 / 24, self.rig, {}, 0.0, 0.0, 0.0,
                                                [(9 / 24, 1.0, "john_vertical")], timeline=timeline,
                                                edit_frame=9)
            self.assertEqual(draw.call_args.args[2], "Minha legenda")
            self.assertFalse(draw.call_args.kwargs["show_plaque"])

    def test_targeted_string_and_kick_only_move_named_character(self):
        timeline = {"fps": 24, "trilhas": [{"id": "performance", "itens": [
            {"t0": 8, "t1": 10, "tipo": "impacto", "param": {"instrumento": "cordas", "intensidade": 0.8, "personagem": "john"}},
            {"t0": 10, "t1": 12, "tipo": "impacto", "param": {"instrumento": "bumbo", "intensidade": 0.9, "personagem": "paul"}},
        ]}]}
        with patch.object(engine, "draw_marionette_strumming_arm") as arms, \
             patch.object(engine, "paste_rotated_rgba_with_paper_shadow") as boots:
            engine.render_marionette_frame_12fps(4, 8 / 24, self.rig, {}, 0, 0, 0, [], show_banners=False, timeline=timeline)
            angles = {call.args[1]: call.args[2] for call in arms.call_args_list}
            self.assertEqual(angles["paul"], 0)
            self.assertEqual(angles["george"], 0)
            self.assertGreater(angles["john"], 0)
            self.assertGreater(boots.call_args_list[0].args[4], 0)
            self.assertEqual(boots.call_args_list[1].args[4], 0)
            self.assertEqual(boots.call_args_list[2].args[4], 0)

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requer FFmpeg")
    def test_mp4_keeps_close_subtitle_transition_at_frame_nine(self):
        timeline = {"fps": 24, "trilhas": [
            {"id": "fundos", "itens": [
                {"t0": 0, "t1": 24, "param": {"camera": "john_vertical"}},
            ]},
            {"id": "legendas", "itens": [
                {"t0": 9, "t1": 13, "param": {"texto": "Minha legenda"}},
            ]},
        ]}
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "silence.wav"
            with wave.open(str(audio), "wb") as wav:
                wav.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
                wav.writeframes(b"\0\0" * 24000)
            output = Path(tmp) / "render.mp4"
            engine.render_marionette_video_9x16(self.master_path, audio, output, duration=1, timeline=timeline)
            result = subprocess.run(
                ["ffmpeg", "-v", "error", "-i", str(output),
                 "-vf", r"select=eq(n\,8)+eq(n\,9),crop=150:32:160:221", "-fps_mode", "passthrough",
                 "-an", "-f", "rawvideo", "-pix_fmt", "bgr24", "pipe:1"],
                capture_output=True, check=True, timeout=30,
            )
            frames = np.frombuffer(result.stdout, dtype=np.uint8).reshape(-1, 32, 150, 3)
            self.assertEqual(len(frames), 2)
            difference = np.abs(frames[0].astype(np.int16) - frames[1])
            self.assertGreater(float(difference.mean()), 12.0)

    def test_last_odd_frame_cue_uses_the_last_rendered_pose(self):
        timeline = {"fps": 24, "trilhas": [{"id": "performance", "itens": [
            {"t0": 23, "t1": 24, "tipo": "visema", "param": {"cantor": "john", "visema": "F"}},
            {"t0": 23, "t1": 24, "tipo": "impacto", "param": {"instrumento": "bumbo", "intensidade": 0.9}},
            {"t0": 24, "t1": 25, "tipo": "impacto", "param": {"instrumento": "caixa", "intensidade": 0.7}},
        ]}]}
        visemes, hits = engine._prepare_performance(timeline, 24)
        self.assertEqual(visemes, {11: {"john": "F"}})
        self.assertEqual(hits["bumbo"], {11: 0.9})
        self.assertEqual(hits["caixa"], {})

    def test_conflicts_prefer_manual_and_strongest_equal_priority(self):
        cues = [
            {"t0": 2, "t1": 4, "tipo": "visema", "param": {"cantor": "john", "visema": "D", "manual": True}},
            {"t0": 2, "t1": 4, "tipo": "visema", "param": {"cantor": "john", "visema": "F", "manual": False}},
            {"t0": 2, "t1": 4, "tipo": "impacto", "param": {"instrumento": "bumbo", "intensidade": 0.8}},
            {"t0": 2, "t1": 4, "tipo": "impacto", "param": {"instrumento": "bumbo", "intensidade": 0.2}},
        ]
        visemes, hits = engine._prepare_performance({"fps": 24, "trilhas": [{"id": "performance", "itens": cues}]}, 24)
        self.assertEqual(visemes[1]["john"], "D")
        self.assertEqual(hits["bumbo"][1], 0.8)
