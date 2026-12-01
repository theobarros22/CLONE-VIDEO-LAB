"""Produce editable, explicitly estimated musical cues from local audio."""
from __future__ import annotations

import subprocess
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")
import numpy as np


def separate_vocals(audio: Path, duration: float, directory: Path) -> Path:
    root = Path(__file__).resolve().parent.parent
    configured = os.environ.get("REA_VIDEO_EXE")
    location = root / ".tools" / "rea-video-location.txt"
    local = root / ".venv" / "Scripts" / "rea-video.exe"
    executable = configured or (location.read_text(encoding="utf-8").strip() if location.is_file() else None)
    executable = executable or (str(local) if local.is_file() else shutil.which("rea-video"))
    if not executable or not Path(executable).is_file():
        raise FileNotFoundError("Separador rea-video indisponível. Configure REA_VIDEO_EXE ou instale rea-video no ambiente do projeto.")
    clipped = directory / "input.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(audio), "-map", "0:a:0",
         "-t", str(duration), "-ac", "2", "-ar", "44100", str(clipped)],
        capture_output=True, check=True, timeout=180,
    )
    voice = directory / "stems" / "vocals.wav"
    python = Path(executable).with_name("python.exe")
    if python.is_file():
        # The CLI also runs a separate effects model; lip sync only needs vocals.
        code = ("import sys; from pathlib import Path; "
                "from rea_video.stems import load_stereo, separate, save_wav; "
                "mix=load_stereo(sys.argv[1]); "
                "assert mix is not None and mix.shape[1] >= 22050, 'audio unavailable'; "
                "vocals, _ = separate(mix); save_wav(vocals, Path(sys.argv[2]))")
        subprocess.run([str(python), "-c", code, str(clipped), str(voice)],
                       capture_output=True, check=True, timeout=900)
    else:
        result = subprocess.run(
            [str(executable), "stems", str(clipped), "-o", str(directory)],
            capture_output=True, check=True, timeout=900,
        )
        output = json.loads(result.stdout.decode("utf-8"))
        if not output.get("ok"):
            raise RuntimeError("O separador não produziu uma faixa vocal.")
    if not voice.is_file():
        raise RuntimeError("O separador não produziu uma faixa vocal.")
    return voice


def phonetic_cues(voice: Path, duration: float, fps: int, singer: str) -> list[dict] | None:
    configured = os.environ.get("RHUBARB_PATH")
    bundled = Path(__file__).resolve().parent.parent / ".tools" / "rhubarb" / "rhubarb.exe"
    executable = configured or (str(bundled) if bundled.is_file() else shutil.which("rhubarb"))
    if not executable:
        return None
    with tempfile.TemporaryDirectory(prefix="clonelab-voice-") as temp:
        wav = Path(temp) / "voice.wav"
        output = Path(temp) / "cues.json"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(voice), "-map", "0:a:0",
             "-t", str(duration), "-ac", "1", "-ar", "16000", str(wav)],
            capture_output=True, check=True, timeout=120,
        )
        result = subprocess.run(
            [str(executable), "-q", "-r", "phonetic", "-f", "json",
             "--extendedShapes", "X", "--threads", "2", "-o", str(output), str(wav)],
            capture_output=True, check=True, timeout=180,
        )
        data = json.loads(output.read_text(encoding="utf-8"))
    total = round(duration * fps)
    cues = []
    for cue in data.get("mouthCues", []):
        start = max(0, min(total, round(float(cue["start"]) * fps)))
        end = max(0, min(total, round(float(cue["end"]) * fps)))
        shape = cue["value"]
        if start < end and shape in ("X", "A", "B", "C", "D", "E", "F"):
            cues.append({"tipo": "visema", "t0": start, "t1": end,
                         "param": {"cantor": singer, "visema": shape, "manual": False,
                                   "metodo": "rhubarb_fonetico", "confianca": .5}})
    return cues


def decode_audio(path: Path, duration: float, sample_rate: int = 16000, *, start: float = 0) -> np.ndarray:
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(start), "-i", str(path), "-map", "0:a:0",
         "-t", str(duration), "-ac", "1", "-ar", str(sample_rate), "-f", "f32le", "-"],
        capture_output=True, check=True, timeout=120,
    )
    return np.frombuffer(result.stdout, dtype="<f4")


def analyze_samples(samples: np.ndarray, sr: int, fps: int, singer: str, vocals: np.ndarray | None = None) -> list[dict]:
    if fps <= 0 or sr <= 0 or not isinstance(singer, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", singer):
        raise ValueError("Parâmetros de análise inválidos.")
    hop = max(1, round(sr * .02))
    window = 1024
    frequencies = np.fft.rfftfreq(window, 1 / sr)
    bands = {"bumbo": (45, 165), "caixa": (180, 1200), "cordas": (1500, 7000)}
    masks = {name: (frequencies >= low) & (frequencies < high) for name, (low, high) in bands.items()}
    previous = np.zeros(window // 2 + 1)
    values = {name: [] for name in bands}
    taper = np.hanning(window)
    for start in range(0, len(samples), hop):
        block = samples[start:start + window]
        if len(block) < window:
            block = np.pad(block, (0, window - len(block)))
        spectrum = np.abs(np.fft.rfft(block * taper))
        increase = np.maximum(0, spectrum - previous)
        for name, mask in masks.items():
            values[name].append(float(np.mean(increase[mask])))
        previous = spectrum
    cues = []
    duration_frames = int(np.ceil(len(samples) / sr * fps))
    for name, energy in values.items():
        if not energy or max(energy) < .05:
            continue
        threshold = max(.05, float(np.percentile(energy, 85)) * 1.3)
        last = -1.0
        for index in range(1, len(energy) - 1):
            time = index * hop / sr
            if energy[index] >= threshold and energy[index] >= energy[index - 1] and energy[index] > energy[index + 1] and time - last >= .12:
                frame = min(duration_frames - 1, max(0, round(time * fps)))
                cues.append({"tipo": "impacto", "t0": frame, "t1": min(duration_frames, frame + 2),
                             "param": {"instrumento": name, "intensidade": min(1.0, energy[index] / max(energy)),
                                       "manual": False, "metodo": "ataque_espectral"}})
                last = time
    if vocals is not None and len(vocals):
        chunk = max(1, round(sr / fps))
        rms = np.array([np.sqrt(np.mean(vocals[i:i + chunk] ** 2)) for i in range(0, len(vocals), chunk)])
        if rms.size and float(rms.max()) > .008:
            threshold = max(.008, float(np.percentile(rms, 25)) * 1.5)
            for frame, value in enumerate(rms[:duration_frames]):
                if value > threshold:
                    cues.append({"tipo": "visema", "t0": frame, "t1": min(duration_frames, frame + 1),
                                 "param": {"cantor": singer, "visema": "C", "manual": False,
                                           "confianca": .25, "metodo": "energia_vocal"}})
    return sorted(cues, key=lambda cue: (cue["t0"], cue["tipo"]))
