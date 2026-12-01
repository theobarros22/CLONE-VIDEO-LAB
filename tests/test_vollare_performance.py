import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import vollare_dispatch as dispatch


class FrameSink:
    def __init__(self):
        self.stdin = self
        self.index = 0
        self.digests = {}

    def write(self, data):
        if 4 <= self.index <= 8:
            self.digests[self.index] = hashlib.sha256(data).digest()
        self.index += 1

    def close(self):
        pass

    def wait(self):
        return 0


def timeline_for(cues):
    return {"fps": 24, "trilhas": [{"id": "performance", "itens": cues}]}


def make_head(_source, destination, **_options):
    Image.new("RGBA", (400, 400), (218, 168, 117, 255)).save(destination)
    return destination, {}


def make_layers(_source, output_dir, *, target_w, target_h):
    path = output_dir / "backdrop.png"
    scene = Image.new("RGB", (target_w, target_h), (205, 180, 125))
    draw = ImageDraw.Draw(scene)
    draw.rectangle((410, 430, 670, 830), fill=(225, 184, 138))
    draw.ellipse((531, 727, 559, 752), fill=(100, 30, 33))
    draw.line((0, 0, target_w, target_h), fill=(100, 130, 115), width=19)
    scene.save(path)
    return {"bg_path": path, "fg_path": None, "mouth_xy": (545, 740), "mouth_w": 38}


class VollarePerformanceTest(unittest.TestCase):
    def render_to_sink(self, engine, folder, photo, cues):
        sink = FrameSink()
        visemes = []
        actual_draw = getattr(dispatch, "_draw_paper_viseme", lambda *args, **kwargs: None)

        def record_mouth(canvas, draw, x, y, width, viseme, *args, **kwargs):
            visemes.append((sink.index, viseme))
            return actual_draw(canvas, draw, x, y, width, viseme, *args, **kwargs)

        with (
            patch.object(dispatch.subprocess, "Popen", return_value=sink),
            patch.object(dispatch, "_mux_audio_or_groove"),
            patch.object(dispatch, "photo_to_papercraft", side_effect=make_head),
            patch.object(dispatch, "extract_full_photo_papercraft_layers", side_effect=make_layers),
            patch.object(dispatch, "align_phonetic_lipsync", return_value=[]) as align,
            patch.object(dispatch, "_draw_paper_viseme", create=True, side_effect=record_mouth),
        ):
            engine(
                photo_path=photo, output_mp4=folder / "output.mp4", audio_path=None,
                duration=1.0, title="Teste", lyrics=["voz"], timeline=timeline_for(cues),
            )
        return sink.digests, dict(visemes), align.call_count

    def test_paired_renders_apply_impact_only_in_its_frames(self):
        lips = [
            {"tipo": "visema", "t0": 3, "t1": 7, "param": {"cantor": "john", "visema": "D"}},
            {"tipo": "visema", "t0": 6, "t1": 9, "param": {"cantor": "paul", "visema": "F", "manual": True}},
            {"tipo": "visema", "t0": 9, "t1": 10, "oculto": True, "param": {"cantor": "john", "visema": "E"}},
            {"tipo": "visema", "t0": 10, "t1": 11, "param": {"cantor": "john", "visema": "A"}},
        ]
        percussion = [
            {"tipo": "impacto", "t0": 5, "t1": 8, "param": {"instrumento": name, "intensidade": 0.8}}
            for name in ("bumbo", "caixa", "cordas")
        ]
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            photo = folder / "source.png"
            original = Image.new("RGB", (120, 210), (179, 154, 146))
            draw = ImageDraw.Draw(original)
            draw.rectangle((7, 19, 51, 163), fill=(230, 83, 60))
            draw.line((14, 20, 96, 192), fill=(27, 48, 82), width=7)
            original.save(photo)
            for engine in (dispatch.render_clone_impacto, dispatch.render_tinta_e_pino, dispatch.render_foto_real_papercraft):
                with self.subTest(engine=engine.__name__):
                    engine_lips = [] if engine is dispatch.render_clone_impacto else lips
                    baseline, _, _ = self.render_to_sink(engine, folder, photo, engine_lips)
                    edited, visemes, alignment_calls = self.render_to_sink(engine, folder, photo, engine_lips + percussion)
                    self.assertEqual({k for k in baseline if baseline[k] != edited[k]}, {5, 6, 7})
                    self.assertEqual(alignment_calls, 0)
                    if engine is not dispatch.render_clone_impacto:
                        self.assertEqual(
                            [visemes[frame] for frame in range(12)],
                            ["X", "X", "X", "D", "D", "D", "F", "F", "F", "X", "A", "X"],
                        )

    def test_impact_without_visemes_retains_legacy_lipsync(self):
        impact = {"tipo": "impacto", "t0": 2, "t1": 4, "param": {"instrumento": "bumbo", "intensidade": 0.7}}
        unavailable = {"tipo": "visema", "t0": 2, "t1": 4, "oculto": True, "param": {"cantor": "john", "visema": "D"}}
        visemes, impacts = dispatch._performance_intervals(timeline_for([impact]), 24)
        self.assertIsNone(dispatch._active_viseme(visemes, 2))
        self.assertEqual(dispatch._active_impacts(impacts, 2), (0.7, 0.0, 0.0))
        self.assertEqual(dispatch._active_impacts(impacts, 4), (0.0, 0.0, 0.0))
        hidden_visemes, _ = dispatch._performance_intervals(timeline_for([unavailable]), 24)
        self.assertEqual(dispatch._active_viseme(hidden_visemes, 2), "X")

    def test_manual_impact_wins_over_stronger_generated_overlap(self):
        items = [
            {"tipo": "impacto", "t0": 2, "t1": 5, "param": {"instrumento": "bumbo", "intensidade": .9, "manual": False}},
            {"tipo": "impacto", "t0": 2, "t1": 5, "param": {"instrumento": "bumbo", "intensidade": .3, "manual": True}},
        ]
        _, impacts = dispatch._performance_intervals(timeline_for(items), 24)
        self.assertEqual(dispatch._active_impacts(impacts, 3), (.3, 0.0, 0.0))

    def test_simultaneous_visemes_are_resolved_per_singer(self):
        items = [
            {"tipo": "visema", "t0": 2, "t1": 5, "param": {"cantor": "john", "visema": "D"}},
            {"tipo": "visema", "t0": 2, "t1": 5, "param": {"cantor": "paul", "visema": "F", "manual": True}},
        ]
        visemes, _ = dispatch._performance_intervals(timeline_for(items), 24)
        self.assertEqual(dispatch._active_viseme(visemes, 3, "john"), "D")
        self.assertEqual(dispatch._active_viseme(visemes, 3, "paul"), "F")
        self.assertEqual(dispatch._active_viseme(visemes, 3, "ringo"), "X")

    def test_explicit_face_map_requires_unique_valid_indices(self):
        faces = [{"mouth": (100, 200), "mouth_w": 20}, {"mouth": (300, 200), "mouth_w": 25}]
        mapped = dispatch._mapped_face_mouths(faces, {"john": 1, "paul": 0})
        self.assertEqual(mapped["john"][0], (300, 200))
        self.assertEqual(mapped["paul"][0], (100, 200))
        with self.assertRaises(ValueError):
            dispatch._mapped_face_mouths(faces, {"john": 0, "paul": 0})
        with self.assertRaises(ValueError):
            dispatch._mapped_face_mouths(faces, {"john": 2})

    def test_photo_render_routes_simultaneous_visemes_to_mapped_faces(self):
        cues = [
            {"tipo": "visema", "t0": 0, "t1": 24, "param": {"cantor": "john", "visema": "D"}},
            {"tipo": "visema", "t0": 0, "t1": 24, "param": {"cantor": "paul", "visema": "F"}},
        ]
        timeline = timeline_for(cues)
        timeline["mapa_personagens"] = {"john": 1, "paul": 0}
        calls = []
        def layers(source, folder, *, target_w, target_h):
            result = make_layers(source, folder, target_w=target_w, target_h=target_h)
            result["faces"] = [{"mouth": (200, 400), "mouth_w": 30}, {"mouth": (800, 400), "mouth_w": 30}]
            return result
        def record(_canvas, _draw, x, _y, _width, shape, _ink):
            calls.append((x, shape))
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            with patch.object(dispatch.subprocess, "Popen", return_value=FrameSink()), \
                 patch.object(dispatch, "_mux_audio_or_groove"), \
                 patch.object(dispatch, "extract_full_photo_papercraft_layers", side_effect=layers), \
                 patch.object(dispatch, "_draw_paper_viseme", side_effect=record):
                dispatch.render_foto_real_papercraft(photo_path=folder / "unused", output_mp4=folder / "out.mp4",
                    audio_path=None, duration=1, title="", lyrics=[], timeline=timeline)
        self.assertEqual(calls[:2], [(800, "D"), (200, "F")])

    def test_tinta_can_target_one_singer_without_merging_other_cues(self):
        cues = [
            {"tipo": "visema", "t0": 0, "t1": 24, "param": {"cantor": "john", "visema": "D"}},
            {"tipo": "visema", "t0": 0, "t1": 24, "param": {"cantor": "paul", "visema": "F", "manual": True}},
        ]
        timeline = timeline_for(cues)
        timeline["personagem_tinta"] = "john"
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            photo = folder / "photo.png"
            Image.new("RGB", (120, 210), (179, 154, 146)).save(photo)
            with patch(__name__ + ".timeline_for", return_value=timeline):
                _, visemes, _ = self.render_to_sink(dispatch.render_tinta_e_pino, folder, photo, cues)
        self.assertEqual(visemes[0], "D")

    def test_impact_engine_rejects_visible_visemes_instead_of_discarding_them(self):
        cue = {"tipo": "visema", "t0": 0, "t1": 4, "param": {"cantor": "john", "visema": "D"}}
        with self.assertRaisesRegex(ValueError, "não suporta visemas"):
            dispatch.render_clone_impacto(photo_path=Path("unused"), output_mp4=Path("unused"), audio_path=None,
                                          duration=1, title="", lyrics=[], timeline=timeline_for([cue]))

    def test_impact_routes_approved_vertical_master_to_the_paper_rig(self):
        cue = {"tipo": "visema", "t0": 0, "t1": 4, "param": {"cantor": "john", "visema": "D"}}
        master = Path(dispatch.__file__).resolve().parents[1] / 'docs/gallery/07_frame_mestre_vertical_9x16_beatles.jpg'
        with tempfile.TemporaryDirectory() as scratch, patch.object(dispatch, 'render_marionette_video_9x16') as rig, \
             patch.object(dispatch.subprocess, 'run'):
            dispatch.render_clone_impacto(photo_path=master, output_mp4=Path(scratch) / 'out.mp4', audio_path=Path('music.wav'),
                                          duration=1, title='', lyrics=[], timeline=timeline_for([cue]))
            self.assertEqual(rig.call_args.kwargs['master_9x16'], master)
            self.assertEqual(rig.call_args.kwargs['timeline'], timeline_for([cue]))
            self.assertFalse(rig.call_args.kwargs['show_banners'])
