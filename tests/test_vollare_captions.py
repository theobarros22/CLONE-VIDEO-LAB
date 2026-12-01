import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import vollare_dispatch as dispatch


class FrameSink:
    def __init__(self):
        self.stdin = self
        self.frame = 0

    def write(self, data):
        self.frame += 1

    def close(self):
        pass

    def wait(self):
        return 0


class VollareCaptionTest(unittest.TestCase):
    def test_timed_captions_and_independent_mouth_in_each_engine(self):
        timeline = {"fps": 24, "trilhas": [{"id": "legendas", "itens": [
            {"t0": 3, "t1": 7, "param": {"texto": "Letra editada"}},
            {"t0": 7, "t1": 9, "oculto": True, "param": {"texto": "Oculta"}},
            {"t0": 9, "t1": 11, "param": {"texto": "Outra linha"}},
        ]}]}
        expected = [(n, "Letra editada") for n in range(3, 7)]
        expected += [(n, "Outra linha") for n in range(9, 11)]

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            photo = folder / "source.png"
            Image.new("RGB", (8, 12)).save(photo)

            def make_head(_source, destination, **_options):
                Image.new("RGBA", (48, 48), (230, 202, 160, 255)).save(destination)
                return destination, {}

            def make_layers(_source, output_dir, *, target_w, target_h):
                path = output_dir / "backdrop.png"
                Image.new("RGB", (target_w, target_h)).save(path)
                return {"bg_path": path, "fg_path": None, "mouth_xy": (540, 760), "mouth_w": 54}

            for engine, mouth_fill in (
                (dispatch.render_clone_impacto, None),
                (dispatch.render_tinta_e_pino, (33, 22, 17)),
                (dispatch.render_foto_real_papercraft, (122, 24, 24)),
            ):
                with self.subTest(engine=engine.__name__):
                    sink = FrameSink()
                    captions = []
                    mouth_open = set()
                    words = [{"word": "voz", "line": 0, "start": 0.0, "end": 1.0, "mouth": "AH"}]

                    def draw_caption(_draw, text, *_args, **_options):
                        captions.append((sink.frame, text))

                    def draw_ellipse(_draw, _bounds, fill=None, **_options):
                        if mouth_fill is not None and fill == mouth_fill:
                            mouth_open.add(sink.frame)

                    with (
                        patch.object(dispatch.subprocess, "Popen", return_value=sink),
                        patch.object(dispatch, "_mux_audio_or_groove"),
                        patch.object(dispatch, "photo_to_papercraft", side_effect=make_head),
                        patch.object(dispatch, "extract_full_photo_papercraft_layers", side_effect=make_layers),
                        patch.object(dispatch, "_retro_finish_cbcr", side_effect=lambda frame, _: frame),
                        patch.object(dispatch, "align_phonetic_lipsync", return_value=words) as align,
                        patch.object(dispatch, "_draw_edited_caption", create=True, side_effect=draw_caption),
                        patch.object(dispatch.ImageDraw.ImageDraw, "ellipse", autospec=True, side_effect=draw_ellipse),
                    ):
                        engine(
                            photo_path=photo,
                            output_mp4=folder / "out.mp4",
                            audio_path=None,
                            duration=1.0,
                            title="Teste",
                            lyrics=["voz"],
                            timeline=timeline,
                        )
                    self.assertEqual(captions, expected)
                    self.assertEqual(sink.frame, 24)
                    if mouth_fill is not None:
                        align.assert_called_once_with(None, ["voz"], 1.0)
                        self.assertTrue({0, 4, 8, 12}.issubset(mouth_open))

    def test_maps_timeline_rate_to_output_frames_and_keeps_silence(self):
        timeline = {"fps": 48, "trilhas": [{"id": "legendas", "itens": [
            {"t0": 3, "t1": 7, "param": {"texto": "Em 48 fps"}},
            {"t0": 6, "t1": 9, "param": {"texto": "Sobreposta"}},
        ]}]}
        spans = dispatch._caption_intervals(timeline, 24)
        self.assertIsNone(dispatch._caption_intervals(None, 24))
        self.assertEqual(dispatch._edited_caption_at(spans, 1), "")
        self.assertEqual(dispatch._edited_caption_at(spans, 2), "Em 48 fps")
        self.assertEqual(dispatch._edited_caption_at(spans, 3), "Em 48 fps\nSobreposta")
        self.assertEqual(dispatch._edited_caption_at(spans, 4), "Sobreposta")
        self.assertEqual(dispatch._edited_caption_at(spans, 5), "")
