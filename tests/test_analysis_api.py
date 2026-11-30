import http.client
import json
from unittest import mock
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

import studio_server as studio


class AnalysisAPITest(unittest.TestCase):
    def test_real_music_preserves_manual_cue_and_can_undo(self):
        source = Path(__file__).resolve().parents[1] / "docs/gallery/10_beatles_9x16_marionete_amostra_40s.mp4"
        old_root, old_db, old_edl = studio.WS_ROOT, studio.DB_PATH, studio.VOLLARE_EDL
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            studio.WS_ROOT, studio.DB_PATH, studio.VOLLARE_EDL = root, root / "jobs.db", None
            (root / "inbox").mkdir()
            shutil.copyfile(source, root / "inbox/song.mp4")
            blueprint = root / "out/test"
            blueprint.mkdir(parents=True)
            (blueprint / "breakdown.json").write_text(json.dumps({
                "video": {"duration": 8, "file": "song.mp4"},
                "shots": [{"start": 0, "end": 8}],
            }), encoding="utf-8")
            studio.init_db()
            server = studio.ThreadingHTTPServer(("127.0.0.1", 0), studio.CloneLabHandler)
            worker = threading.Thread(target=server.serve_forever)
            worker.start()

            def post(route, payload):
                conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=60)
                conn.request("POST", route, json.dumps(payload), {
                    "Origin": f"http://127.0.0.1:{server.server_port}", "Content-Type": "application/json",
                })
                response = conn.getresponse()
                result = response.status, json.loads(response.read())
                conn.close()
                return result

            try:
                status, inserted = post("/api/edl-op", {"blueprint": "test", "ops": [{
                    "op": "adicionar_cue", "tipo": "impacto", "t0": 0, "t1": 4,
                    "param": {"instrumento": "bumbo", "intensidade": .5},
                }]})
                self.assertEqual(status, 200)
                manual = next(t for t in inserted["edl"]["trilhas"] if t["id"] == "performance")["itens"][0]
                status, analyzed = post("/api/analyze-performance", {"blueprint": "test", "audio": "inbox/song.mp4"})
                self.assertEqual(status, 200, analyzed)
                self.assertEqual(analyzed["vocal_mode"], "sem_faixa_vocal")
                items = next(t for t in analyzed["edl"]["trilhas"] if t["id"] == "performance")["itens"]
                self.assertIn(manual, items)
                self.assertTrue(any(item["param"].get("metodo") == "ataque_espectral" for item in items))
                self.assertFalse(any(item["tipo"] == "visema" for item in items))
                status, undone = post("/api/edl-undo", {"blueprint": "test"})
                self.assertEqual(status, 200)
                self.assertEqual(next(t for t in undone["edl"]["trilhas"] if t["id"] == "performance")["itens"], [manual])
                with mock.patch.object(studio, "separate_vocals", return_value=root / "inbox/song.mp4") as separator, \
                     mock.patch.object(studio, "phonetic_cues", return_value=[{
                         "tipo": "visema", "t0": 24, "t1": 30,
                         "param": {"cantor": "john", "visema": "D", "manual": False},
                     }]):
                    status, separated = post("/api/analyze-performance", {
                        "blueprint": "test", "audio": "inbox/song.mp4", "separate": True,
                    })
                    self.assertEqual(status, 200, separated)
                    separator.assert_called_once()
                    self.assertEqual(separated["vocal_mode"], "rhubarb_fonetico")
                    self.assertTrue(any(cue["tipo"] == "visema" for track in separated["edl"]["trilhas"]
                                        if track["id"] == "performance" for cue in track["itens"]))
                    status, _ = post("/api/edl-undo", {"blueprint": "test"})
                    self.assertEqual(status, 200)
                if (Path(__file__).resolve().parents[1] / ".tools/rhubarb/rhubarb.exe").is_file():
                    status, voice_result = post("/api/analyze-performance", {
                        "blueprint": "test", "audio": "inbox/song.mp4", "vocals": "inbox/song.mp4", "singer": "john",
                    })
                    self.assertEqual(status, 200, voice_result)
                    self.assertEqual(voice_result["vocal_mode"], "rhubarb_fonetico")
                    voice_items = next(t for t in voice_result["edl"]["trilhas"] if t["id"] == "performance")["itens"]
                    self.assertTrue(any(cue["tipo"] == "visema" and cue["param"]["metodo"] == "rhubarb_fonetico" for cue in voice_items))
            finally:
                server.shutdown()
                server.server_close()
                worker.join()
                studio.WS_ROOT, studio.DB_PATH, studio.VOLLARE_EDL = old_root, old_db, old_edl
                studio.EDL_UNDO_STACK.pop("test", None)


if __name__ == "__main__":
    unittest.main()
