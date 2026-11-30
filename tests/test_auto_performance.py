import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from auto_performance import analyze_samples, phonetic_cues


class AutoPerformanceTest(unittest.TestCase):
    def test_singer_is_not_limited_to_a_specific_band(self):
        vocals = np.zeros(16000, dtype=np.float32)
        vocals[8000:] = .2
        cues = analyze_samples(np.zeros_like(vocals), 16000, 24, "integrante_6", vocals)
        self.assertTrue(cues)
        self.assertTrue(all(cue["param"]["cantor"] == "integrante_6" for cue in cues))

    def test_silence_produces_no_false_events(self):
        result = analyze_samples(np.zeros(32000, dtype=np.float32), 16000, 24, "john")
        self.assertEqual(result, [])

    def test_low_frequency_burst_is_timed(self):
        sr = 16000
        samples = np.zeros(sr * 2, dtype=np.float32)
        t = np.arange(800) / sr
        samples[8000:8800] = np.sin(2 * np.pi * 90 * t)
        cues = analyze_samples(samples, sr, 24, "john")
        kicks = [cue for cue in cues if cue["tipo"] == "impacto" and cue["param"]["instrumento"] == "bumbo"]
        self.assertTrue(any(abs(cue["t0"] / 24 - .5) < .12 for cue in kicks))
        self.assertFalse(any(cue["tipo"] == "visema" for cue in cues))

    def test_vocal_estimate_requires_separate_track(self):
        sr = 16000
        music = np.zeros(sr * 2, dtype=np.float32)
        vocals = np.zeros_like(music)
        t = np.arange(sr // 2) / sr
        vocals[8000:16000] = .2 * np.sin(2 * np.pi * 300 * t)
        cues = analyze_samples(music, sr, 24, "john", vocals)
        mouths = [cue for cue in cues if cue["tipo"] == "visema"]
        self.assertTrue(mouths)
        self.assertTrue(all(cue["param"]["metodo"] == "energia_vocal" for cue in mouths))
        self.assertTrue(all(12 <= cue["t0"] < 24 for cue in mouths))

    def test_local_phonetic_engine_accepts_audio(self):
        root = Path(__file__).resolve().parents[1]
        if not (root / ".tools/rhubarb/rhubarb.exe").is_file():
            self.skipTest("Rhubarb não está instalado neste checkout")
        audio = root / "docs/gallery/10_beatles_9x16_marionete_amostra_40s.mp4"
        cues = phonetic_cues(audio, 8, 24, "john")
        self.assertTrue(cues)
        self.assertTrue(all(cue["param"]["metodo"] == "rhubarb_fonetico" for cue in cues))
        self.assertTrue(all(0 <= cue["t0"] < cue["t1"] <= 192 for cue in cues))


if __name__ == "__main__":
    unittest.main()
