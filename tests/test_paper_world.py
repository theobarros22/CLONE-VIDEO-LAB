import unittest
import json
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

import studio_server as studio
from studio_server import _fallback_aplicar, _fallback_desfazer
from paper_world import apply_opening, apply_paper_effects, opening_frames, paper_effects, timeline_opening, validate_opening
from paper_world_flap import PaperFlap
from paper_scenes import group_layers
from paper_motion import fold_progress


class PaperWorldTest(unittest.TestCase):
    master = Path(__file__).resolve().parents[1] / "docs/gallery/07_frame_mestre_vertical_9x16_beatles.jpg"
    hands = [[a / 767, b / 1375, c / 767, d / 1375] for a, b, c, d in [
        (78, 803, 62, 789), (270, 897, 285, 907), (355, 690, 375, 694), (549, 850, 570, 858),
    ]]

    def test_fold_has_half_frame_motion_and_settles_at_both_ends(self):
        self.assertEqual(fold_progress(-1, 0, 12), 0)
        self.assertEqual(fold_progress(14, 0, 12), 1)
        self.assertAlmostEqual(fold_progress(6, 0, 12), .5)
        self.assertLess(fold_progress(.5, 0, 12), .001)
        self.assertLess(fold_progress(5.5, 0, 12), fold_progress(6, 0, 12))
        self.assertGreater(fold_progress(11.5, 0, 12), .999)

    def test_cover_entrance_grows_the_stage_when_there_is_no_insert(self):
        from paper_scenes import cover_entrance

        book = np.full((1920, 1080, 3), (25, 45, 60), dtype=np.uint8)
        stage = np.full_like(book, (160, 110, 40))
        self.assertTrue(np.array_equal(cover_entrance(book, stage, 0), book))
        mid = cover_entrance(book, stage, .55)
        self.assertTrue(np.array_equal(mid[0, 0], book[0, 0]))
        self.assertTrue(np.array_equal(mid[1000, 540], stage[1000, 540]))
        self.assertTrue(np.array_equal(cover_entrance(book, stage, 1), stage))

    def test_cover_entrance_refocuses_from_insert_without_a_strip_wipe(self):
        from paper_scenes import cover_entrance

        book = np.full((1920, 1080, 3), (25, 45, 60), dtype=np.uint8)
        insert = np.full_like(book, (30, 160, 70))
        stage = np.full_like(book, (160, 110, 40))
        mid = cover_entrance(book, stage, .75, insert=insert)
        self.assertGreater(int(mid[900, 20, 0]), int(insert[900, 20, 0]))
        self.assertLess(int(mid[900, 20, 0]), int(stage[900, 20, 0]))
        self.assertLess(float(mid[::32, ::32].std(axis=(0, 1)).max()), 1)
        self.assertTrue(np.array_equal(cover_entrance(book, stage, 1, insert=insert), stage))

    def test_opening_is_a_single_undoable_timeline_item(self):
        edl = {"fps": 24, "duracao_quadros": 260, "trilhas": [], "historico": []}
        param = {"arte": "assets/grupo.png", "maos": [[.1, .6, .12, .62]], "batida": None}
        operation = {"op": "adicionar_cue", "tipo": "mundo_de_papel", "t0": 0, "t1": 210, "param": param}
        updated, log = _fallback_aplicar(edl, [operation])
        cue = timeline_opening(updated)
        self.assertEqual(opening_frames(cue["t1"], updated["fps"]), 105)
        self.assertIsNone(timeline_opening(_fallback_desfazer(updated, log)))
        with self.assertRaisesRegex(ValueError, "Já existe"):
            _fallback_aplicar(updated, [operation])
        with self.assertRaisesRegex(ValueError, "quadro zero"):
            _fallback_aplicar(updated, [{"op": "mover", "alvo": cue["id"], "dt": 1}])
        with self.assertRaisesRegex(ValueError, "pontos distintos"):
            validate_opening(0, 210, {**param, "maos": [[.1, .6, .1, .6]]}, edl)

    def test_four_calibrated_hands_render_on_a_different_master(self):
        image = cv2.imread(str(self.master))
        rig = PaperFlap.from_points(cv2.resize(image, (941, 1672)), self.hands)
        self.assertEqual(len(rig.hands), 4)
        idle = rig.render(1, 46, 53)
        pulling = rig.render(46, 46, 53)
        for _, _, _, (x, y), _, _ in rig.hands:
            self.assertTrue((idle[y:y + 40, x - 10:x + 10] != pulling[y:y + 40, x - 10:x + 10]).any())

    def test_record_cover_and_midclip_turn_share_the_effect_lane(self):
        edl = {"fps": 24, "duracao_quadros": 360, "trilhas": [], "historico": []}
        cover = {"op": "adicionar_cue", "tipo": "mundo_de_papel", "t0": 0, "t1": 144,
                 "param": {"variante": "capa_disco", "arte": "assets/banda.jpg",
                           "banda": "The Beatles", "faixa": "Don't Let Me Down"}}
        turn = {"op": "adicionar_cue", "tipo": "mundo_de_papel", "t0": 246, "t1": 282,
                "param": {"variante": "virada"}}
        saved, _ = _fallback_aplicar(edl, [cover, turn])
        self.assertEqual([cue["t0"] for cue in paper_effects(saved)], [0, 246])
        with self.assertRaisesRegex(ValueError, "intervalos separados"):
            _fallback_aplicar(edl, [cover, {**turn, "t0": 120, "t1": 168}])
        with self.assertRaisesRegex(ValueError, "intervalos separados"):
            _fallback_aplicar(saved, [{"op": "ajustar_param", "alvo": paper_effects(saved)[1]["id"],
                                      "t0": 120, "t1": 168, "param": {}}])

    def test_two_effects_render_to_one_file_with_identical_audio(self):
        source = self.master.with_name("10_beatles_9x16_marionete_amostra_40s.mp4")
        edl = {"fps": 24, "duracao_quadros": 360}
        cover = {"id": "capa", "t0": 0, "t1": 144, "param": {"variante": "capa_disco",
                 "arte": "assets/beatles.jpg", "encarte": "assets/abbey.png",
                 "banda": "The Beatles", "faixa": "Don't Let Me Down"}}
        turn = {"t0": 246, "t1": 282, "param": {"variante": "virada"}}
        layers = group_layers(cv2.imread(str(self.master)), calibrated=True)
        self.assertEqual(len(layers), 4)
        self.assertTrue(all(cv2.countNonZero(image[..., 3]) > 1000 for image, *_ in layers))
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            video = temp / "render.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-t", "15",
                            "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", str(video)], check=True)
            def probe(path):
                return json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=nb_frames", "-of", "json", str(path)]))["streams"][0]["nb_frames"]
            def audio_hash(path):
                return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0",
                                                "-c:a", "pcm_s16le", "-f", "hash", "-"])
            from paper_world import preview_frame

            expected = probe(video), audio_hash(video)
            expected_stage = cv2.resize(preview_frame(video, 6), (180, 320), interpolation=cv2.INTER_AREA)
            insert = self.master.parents[2] / "docs/examples/mundo-de-papel/beatles-abbey-art/04-abbey-road.png"
            beats = apply_paper_effects(video, temp, [(cover, self.master), (turn, None)], edl,
                                       inserts={"capa": insert})
            self.assertEqual(beats, [52 / 12, 10.25 + 13 / 12])
            self.assertEqual((probe(video), audio_hash(video)), expected)
            self.assertEqual(probe(temp / "mundo-1.mp4"), "144")
            for second in (143 / 24, 6):
                actual = cv2.resize(preview_frame(video, second), (180, 320), interpolation=cv2.INTER_AREA)
                self.assertLess(cv2.absdiff(actual, expected_stage).mean(), 3.5)
            subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"], check=True)

    def test_exporting_edl_preserves_saved_opening_without_external_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            blueprint = root / "out" / "band"
            blueprint.mkdir(parents=True)
            (blueprint / "breakdown.json").write_text(json.dumps({
                "video": {"duration": 12}, "shots": [{"start": 0, "end": 12}],
            }), encoding="utf-8")
            with patch.object(studio, "WS_ROOT", root), patch.object(studio, "VOLLARE_EDL", None):
                path, edl = studio.build_vollare_edl_from_blueprint("band", "Teste", "Teste")
                saved, _ = _fallback_aplicar(edl, [{"op": "adicionar_cue", "tipo": "mundo_de_papel",
                    "t0": 0, "t1": 210, "param": {"arte": "assets/grupo.jpg", "maos": self.hands}}])
                path.write_text(json.dumps(saved), encoding="utf-8")
                _, exported = studio.build_vollare_edl_from_blueprint("band", "Teste", "Teste")
                self.assertEqual(timeline_opening(exported), timeline_opening(saved))

    def test_real_music_and_full_frame_count_survive_opening_composite(self):
        source = self.master.with_name("10_beatles_9x16_marionete_amostra_40s.mp4")
        edl = {"fps": 24, "duracao_quadros": 252, "trilhas": [], "historico": []}
        edl, _ = _fallback_aplicar(edl, [{"op": "adicionar_cue", "tipo": "mundo_de_papel",
            "t0": 0, "t1": 210, "param": {"arte": "assets/beatles.jpg", "maos": self.hands}}])

        def audio_hash(path):
            return subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(path),
                "-map", "0:a:0", "-c:a", "pcm_s16le", "-f", "hash", "-"])

        def video_count(path):
            capture = cv2.VideoCapture(str(path))
            try:
                return int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            finally:
                capture.release()

        def boundary_frames(path, cut):
            capture = cv2.VideoCapture(str(path))
            try:
                capture.set(cv2.CAP_PROP_POS_FRAMES, cut - 1)
                frames = []
                for _ in range(2):
                    ok, frame = capture.read()
                    self.assertTrue(ok)
                    frames.append(cv2.resize(frame, (180, 320)))
                return frames
            finally:
                capture.release()

        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            video = temp / "render.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-t", "10.5",
                            "-map", "0:v:0", "-map", "0:a:0", "-c", "copy", str(video)], check=True)
            original_audio, original_frames = audio_hash(video), video_count(video)
            before = boundary_frames(video, 210)
            selected = apply_opening(video, temp, self.master, timeline_opening(edl), edl)
            self.assertEqual(selected, 91 / 12)
            self.assertEqual(audio_hash(video), original_audio)
            self.assertEqual(video_count(video), original_frames)
            last_intro, first_clip = boundary_frames(video, 210)
            self.assertGreater(cv2.absdiff(last_intro, before[0]).mean(), 3)
            self.assertLess(cv2.absdiff(first_clip, before[1]).mean(), 2)
            subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"], check=True)
