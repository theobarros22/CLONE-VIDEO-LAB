r"""
Renderizador Profissional Full HD 1080x1920 — Estúdio Papercraft Stop-Motion Pro v3 (`render_papercraft_mp4.py`).

Arquitetura Dual-Engine (Padrão: `chrome-1080p` via Chrome/Edge DevTools Protocol + Fallback `pillow-hd`):
  1. Converte a foto real com `photo_to_papercraft.py` v2 Pro (YuNet 5-landmarks + GrabCut
     recorte de tesoura + CIE LAB Canson 300g + chanfro triplo creme `#faf4e8`), obtendo
     a coordenada exata dos lábios (`mouth_y_norm`) para encaixar a boca animada;
  2. Extrai envelopes FFT reais do áudio: graves (40-180 Hz) para a dança/joelhos e
     voz (240-2800 Hz) para troca de recortes de boca (Replacement Animation);
  3. Clona automaticamente todos os planos e cortes de `breakdown.json` do `rea-video`;
  4. Renderiza quadro a quadro de forma 100% determinística o palco HTML/SVG/CSS3D completo
     (`examples/estudio_papercraft_pro.html`) em **Full HD 1080x1920** (capturando 12 quadros
     únicos por segundo e duplicando "em dois" a 24 fps -> H.264 CRF 18 + AAC 192 kbps)!

Uso:
  .\.venv\Scripts\python.exe scripts\render_papercraft_mp4.py --photo assets\foto.jpg --audio inbox\musica.mp3 --breakdown out\abandadepapel\breakdown.json -o remakes\clipe_1080p.mp4
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

import re
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request
import wave
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from photo_to_papercraft import photo_to_papercraft


BROWSER_CANDIDATES = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
]


def find_headless_browser() -> Path | None:
    env_b = os.environ.get("REA_CHROME")
    if env_b and Path(env_b).exists():
        return Path(env_b)
    for b in BROWSER_CANDIDATES:
        if b.exists():
            return b
    return None


class MiniCDPClient:
    """Cliente WebSocket RFC-6455 enxuto em stdlib pura para controlar o Chrome/Edge Headless."""

    def __init__(self, ws_url: str) -> None:
        m = re.match(r"^ws://([^/:]+):(\d+)(/.*)$", ws_url)
        if not m:
            raise ValueError(f"URL WebSocket inválida: {ws_url}")
        host, port_s, path = m.group(1), m.group(2), m.group(3)
        self.sock = socket.create_connection((host, int(port_s)), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port_s}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode("ascii"))
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise RuntimeError("Handshake WebSocket falhou.")
            resp += chunk
        self._msg_id = 0

    def _send_ws_text(self, text: str) -> None:
        payload = text.encode("utf-8")
        n = len(payload)
        mask_key = os.urandom(4)
        header = bytearray([0x81])
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        header.extend(mask_key)
        masked = bytes(b ^ mask_key[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + masked)

    def _recv_exact(self, count: int) -> bytes:
        buf = bytearray()
        while len(buf) < count:
            chunk = self.sock.recv(count - len(buf))
            if not chunk:
                raise EOFError("Conexão CDP encerrada.")
            buf.extend(chunk)
        return bytes(buf)

    def _recv_ws_frame(self) -> str:
        while True:
            b0, b1 = self._recv_exact(2)
            opcode = b0 & 0x0F
            masked = (b1 & 0x80) != 0
            length = b1 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask_k = self._recv_exact(4) if masked else b""
            data = self._recv_exact(length)
            if masked:
                data = bytes(b ^ mask_k[i % 4] for i, b in enumerate(data))
            if opcode == 0x8:
                raise EOFError("Chrome fechou WebSocket.")
            if opcode == 0x9:  # Ping -> Pong
                pong = bytearray([0x8A, 0x80, 0, 0, 0, 0])
                self.sock.sendall(bytes(pong))
                continue
            if opcode in (0x1, 0x2):
                return data.decode("utf-8")

    def call(self, method: str, params: dict | None = None) -> dict:
        self._msg_id += 1
        target_id = self._msg_id
        self._send_ws_text(json.dumps({"id": target_id, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self._recv_ws_frame())
            if msg.get("id") == target_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP error em {method}: {msg['error']}")
                return msg.get("result") or {}

    def close(self) -> None:
        try:
            self.sock.close()
        except Exception:
            pass


def parse_srt(srt_path: Path) -> list[tuple[float, float, str]]:
    text = srt_path.read_text(encoding="utf-8", errors="ignore")
    blocks = re.split(r"\n\s*\n", text.strip())
    cues: list[tuple[float, float, str]] = []
    time_re = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
    for b in blocks:
        lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        for idx, ln in enumerate(lines):
            m = time_re.search(ln)
            if m:
                g = [int(x) for x in m.groups()]
                t0 = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0
                t1 = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0
                content = " ".join(lines[idx + 1 :]).strip()
                if content:
                    cues.append((t0, t1, content))
                break
    return cues


def load_shot_schedule(breakdown_path: Path | None) -> list[dict]:
    if not breakdown_path or not breakdown_path.exists():
        return []
    data = json.loads(breakdown_path.read_text(encoding="utf-8"))
    shots = data.get("shots") or []
    cams = ["wide", "singer", "left", "punch", "singer", "right"]
    out: list[dict] = []
    n = len(shots)
    for i, s in enumerate(shots):
        t0 = float(s.get("start", 0.0))
        t1 = float(s.get("end", t0 + 2.0))
        cam = "wide" if i in (0, n - 1) else cams[i % len(cams)]
        sky = "day" if i < n * 0.35 else ("sunset" if i < n * 0.68 else "dusk")
        out.append({"start": t0, "end": t1, "cam": cam, "sky": sky, "happy": (cam == "right" and i % 2 == 1)})
    return out


def load_or_synthesize_audio(audio_path: Path | None, duration: float, tmp_dir: Path) -> tuple[Path, np.ndarray, np.ndarray, int]:
    wav_path = tmp_dir / "track.wav"
    sr = 22050
    if audio_path and audio_path.exists():
        cmd = ["ffmpeg", "-y", "-i", str(audio_path)]
        if duration > 0:
            cmd += ["-t", str(duration)]
        cmd += ["-ac", "1", "-ar", str(sr), str(wav_path)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        dur = duration if duration > 0 else 12.0
        n = int(sr * dur)
        t = np.arange(n, dtype=np.float32) / sr
        bpm = 145.6
        beat = t * (bpm / 60.0)
        beat_phase = beat % 1.0
        kick = np.sin(2 * np.pi * (58 + 60 * np.exp(-beat_phase * 18)) * t) * np.exp(-beat_phase * 9.5) * 0.45
        chords = [[220.0, 261.63, 329.63], [174.61, 220.0, 261.63], [261.63, 329.63, 392.0], [196.0, 246.94, 392.0]]
        guitar = np.zeros_like(t)
        vocal_mel = np.zeros_like(t)
        for i in range(int(dur * (bpm / 60.0) * 2)):
            t0 = i / ((bpm / 60.0) * 2)
            idx0 = int(t0 * sr)
            idx1 = min(n, idx0 + int(0.28 * sr))
            if idx0 >= n:
                break
            seg_t = np.arange(idx1 - idx0, dtype=np.float32) / sr
            ch = chords[(i // 8) % 4]
            if (i % 8) in (0, 2, 5, 6):
                for f_hz in ch:
                    guitar[idx0:idx1] += 0.11 * np.sin(2 * np.pi * f_hz * seg_t) * np.exp(-seg_t * 8.0)
            if (i % 8) in (0, 1, 2, 4, 5):
                vf = ch[i % 3] * 2.0
                vocal_mel[idx0:idx1] += 0.14 * np.sin(2 * np.pi * vf * seg_t) * np.exp(-seg_t * 4.5)
        mix = np.clip(kick + guitar + vocal_mel, -0.95, 0.95)
        pcm = (mix * 32767).astype(np.int16)
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

    with wave.open(str(wav_path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

    fps = 24
    total_frames = max(2, int(round(len(samples) / sr * fps)))
    hop = max(1, len(samples) // total_frames)
    bass_env = np.zeros(total_frames, dtype=np.float32)
    vocal_env = np.zeros(total_frames, dtype=np.float32)

    for f in range(total_frames):
        chunk = samples[f * hop : min(len(samples), (f + 1) * hop)]
        if len(chunk) < 32:
            continue
        spec = np.abs(np.fft.rfft(chunk * np.hanning(len(chunk))))
        freqs = np.fft.rfftfreq(len(chunk), d=1.0 / sr)
        b_mask = (freqs >= 40) & (freqs <= 180)
        v_mask = (freqs >= 240) & (freqs <= 2800)
        bass_env[f] = float(spec[b_mask].mean()) if np.any(b_mask) else 0.0
        vocal_env[f] = float(spec[v_mask].mean()) if np.any(v_mask) else 0.0

    if bass_env.max() > 1e-6:
        bass_env = np.clip(bass_env / max(1e-6, float(np.percentile(bass_env, 95))), 0, 1)
    if vocal_env.max() > 1e-6:
        vocal_env = np.clip(vocal_env / max(1e-6, float(np.percentile(vocal_env, 92))), 0, 1)
    return wav_path, bass_env, vocal_env, total_frames


def pick_lyric_at_time(real_t: float, total_dur: float, srt_cues: list[tuple[float, float, str]], lyrics: list[str]) -> str:
    if srt_cues:
        for ct0, ct1, ctext in srt_cues:
            if ct0 <= real_t <= ct1:
                return ctext
        return ""
    if not lyrics:
        return ""
    idx = int((real_t / max(0.1, total_dur)) * len(lyrics)) % len(lyrics)
    return lyrics[idx]


def _prepare_cdp_performance(timeline: dict | None, total_frames: int) -> list[tuple[dict[str, int] | None, float | None]]:
    from animate_marionette_9x16 import _prepare_performance

    cues = next((t.get("itens", []) for t in (timeline or {}).get("trilhas", []) if t.get("id") == "performance"), [])
    visemes, impacts = _prepare_performance(timeline or {"fps": 24, "trilhas": []}, total_frames)
    has_visemes = any(c.get("tipo") == "visema" and not c.get("oculto") for c in cues)
    has_impacts = any(c.get("tipo") == "impacto" and not c.get("oculto") for c in cues)
    shapes = {"X": 0, "A": 0, "B": 1, "C": 2, "D": 3, "E": 4, "F": 4}
    return [
        ({singer: shapes.get(visemes.get(pose, {}).get(singer, "X"), 0) for singer in ("john", "paul", "george", "ringo")} if has_visemes else None,
         max((track.get(pose, 0.0) for track in impacts.values()), default=0.0) if has_impacts else None)
        for pose in range((total_frames + 1) // 2)
    ]


def _render_via_chrome_cdp(
    browser_exe: Path,
    studio_html: Path,
    cutout_png: Path | None,
    meta: dict,
    wav_path: Path,
    bass_env: np.ndarray,
    vocal_env: np.ndarray,
    total_frames: int,
    shot_schedule: list[dict],
    srt_cues: list[tuple[float, float, str]],
    lyrics: list[str],
    title: str,
    instrument: str,
    output_mp4: Path,
    tmp_dir: Path,
    timeline: dict | None = None,
) -> None:
    # Porta livre local
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s_port:
        s_port.bind(("127.0.0.1", 0))
        port = s_port.getsockname()[1]

    user_data = tmp_dir / "chrome_profile"
    user_data.mkdir(parents=True, exist_ok=True)
    file_url = studio_html.resolve().as_uri()

    proc = subprocess.Popen(
        [
            str(browser_exe),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--hide-scrollbars",
            "--allow-file-access-from-files",
            f"--user-data-dir={user_data}",
            f"--remote-debugging-port={port}",
            "--window-size=1080,1920",
            file_url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    cdp: MiniCDPClient | None = None
    ffmpeg_proc: subprocess.Popen | None = None
    try:
        # Aguarda endpoint JSON do DevTools
        ws_url = ""
        for _ in range(50):
            time.sleep(0.15)
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=2) as resp:
                    targets = json.loads(resp.read().decode("utf-8"))
                for t_info in targets:
                    if t_info.get("type") == "page" and t_info.get("webSocketDebuggerUrl"):
                        ws_url = t_info["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
            except Exception:
                continue
        if not ws_url:
            raise RuntimeError("Não foi possível conectar ao Chrome Headless DevTools.")

        cdp = MiniCDPClient(ws_url)
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call(
            "Emulation.setDeviceMetricsOverride",
            {"width": 1080, "height": 1920, "deviceScaleFactor": 1, "mobile": False},
        )

        # Espera __PAPERCRAFT_PRO__ carregar
        for _ in range(40):
            chk = cdp.call("Runtime.evaluate", {"expression": "Boolean(window.__PAPERCRAFT_PRO__)", "returnByValue": True})
            if chk.get("result", {}).get("value") is True:
                break
            time.sleep(0.1)

        puppet_dna = meta.get("puppet_dna") or {}
        plaque_b64 = meta.get("plaque_thumb_b64") or ""

        default_shots = shot_schedule or [
            {"start": i * 1.8, "end": (i + 1) * 1.8, "cam": ["wide", "singer", "left", "wide", "right"][i % 5], "sky": ["day", "sunset", "dusk"][min(2, i // 2)]}
            for i in range(max(4, math.ceil((total_frames / 24.0) / 1.8)))
        ]
        cfg_payload = {
            "title": title,
            "instrument": instrument,
            "rustic": False,
            "puppetDna": puppet_dna,
            "plaquePhotoDataUrl": plaque_b64,
            "shots": default_shots,
            "duration": total_frames / 24.0,
        }
        cdp.call(
            "Runtime.evaluate",
            {"expression": f"window.__PAPERCRAFT_PRO__.enterHeadless1080({json.dumps(cfg_payload)})", "returnByValue": True},
        )
        time.sleep(0.08)

        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        ffmpeg_proc = subprocess.Popen(
            [
                "ffmpeg",
                "-y",
                "-f",
                "image2pipe",
                "-vcodec",
                "mjpeg",
                "-r",
                "24",
                "-i",
                "-",
                "-i",
                str(wav_path),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-preset",
                "fast",
                "-crf",
                "18",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                str(output_mp4),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        assert ffmpeg_proc.stdin is not None

        total_dur = total_frames / 24.0
        # Captura apenas os quadros únicos de 12 fps e grava 2x no stream de 24 fps!
        performance = _prepare_cdp_performance(timeline, total_frames)
        for f in range(0, total_frames, 2):
            bass = round(float(bass_env[min(f, len(bass_env) - 1)]), 4)
            vocal = round(float(vocal_env[min(f, len(vocal_env) - 1)]), 4)
            mouth, impact = performance[f // 2]
            if impact is not None:
                bass = impact
            lyric_str = pick_lyric_at_time(f / 24.0, total_dur, srt_cues, lyrics)
            expr = f"window.__PAPERCRAFT_PRO__.seekFrame({f}, {bass}, {vocal}, {json.dumps(lyric_str)}, {json.dumps(mouth)})"
            cdp.call("Runtime.evaluate", {"expression": expr, "returnByValue": True})

            shot_res = cdp.call(
                "Page.captureScreenshot",
                {
                    "format": "jpeg",
                    "quality": 94,
                    "clip": {"x": 0, "y": 0, "width": 1080, "height": 1920, "scale": 1},
                },
            )
            jpg_bytes = base64.b64decode(shot_res["data"])
            ffmpeg_proc.stdin.write(jpg_bytes)
            if f + 1 < total_frames:
                ffmpeg_proc.stdin.write(jpg_bytes)

        ffmpeg_proc.stdin.close()
        ffmpeg_proc.wait(timeout=60)
        if ffmpeg_proc.returncode != 0:
            raise RuntimeError(f"FFmpeg retornou código {ffmpeg_proc.returncode}")
    finally:
        if cdp:
            try:
                cdp.call("Browser.close")
            except (OSError, RuntimeError, EOFError):
                pass
            cdp.close()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def _render_via_pillow_fallback(
    cutout_png: Path,
    wav_path: Path,
    bass_env: np.ndarray,
    vocal_env: np.ndarray,
    total_frames: int,
    srt_cues: list[tuple[float, float, str]],
    lyrics: list[str],
    title: str,
    output_mp4: Path,
    tmp_dir: Path,
) -> None:
    W, H = 1080, 1920
    font_path = r"C:\Windows\Fonts\segoeuib.ttf"
    f_title = ImageFont.truetype(font_path, 38) if Path(font_path).exists() else ImageFont.load_default()
    f_lyric = ImageFont.truetype(font_path, 36) if Path(font_path).exists() else ImageFont.load_default()
    head_pil = Image.open(cutout_png).convert("RGBA").resize((390, 390), Image.Resampling.LANCZOS)

    raw_vid = tmp_dir / "fallback.mp4"
    writer = cv2.VideoWriter(str(raw_vid), cv2.VideoWriter_fourcc(*"mp4v"), 24.0, (W, H))
    total_dur = total_frames / 24.0

    for f in range(0, total_frames, 2):
        bass = float(bass_env[min(f, len(bass_env) - 1)])
        img = Image.new("RGB", (W, H), (78, 62, 84))
        drw = ImageDraw.Draw(img)
        drw.rectangle([0, 1260, W, H], fill=(118, 108, 96))
        drw.ellipse([120, 1460, W - 120, 1640], fill=(152, 32, 32), outline=(250, 244, 232), width=5)

        by = int(980 - bass * 38)
        drw.rectangle([W // 2 - 90, by, W // 2 + 90, by + 220], fill=(35, 32, 30), outline=(250, 244, 232), width=5)
        img.paste(head_pil, (W // 2 - 195, by - 345), head_pil)

        drw.rectangle([200, 70, W - 200, 165], fill=(235, 228, 214), outline=(35, 29, 25), width=4)
        drw.text((235, 95), title[:26], font=f_title, fill=(28, 25, 23))
        lyric_str = pick_lyric_at_time(f / 24.0, total_dur, srt_cues, lyrics)
        if lyric_str:
            drw.rectangle([140, 200, W - 140, 305], fill=(248, 243, 232), outline=(35, 29, 25), width=4)
            drw.text((175, 230), lyric_str[:34], font=f_lyric, fill=(28, 25, 23))

        bgr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        writer.write(bgr)
        if f + 1 < total_frames:
            writer.write(bgr)
    writer.release()

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_vid), "-i", str(wav_path),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-c:a", "aac", "-shortest", str(output_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def render_video(
    photo_path: Path | None = None,
    output_mp4: Path = Path("remakes/papercraft_1080p.mp4"),
    audio_path: Path | None = None,
    duration: float = 12.0,
    title: str = "Papercraft Studio",
    lyrics: list[str] | None = None,
    srt_path: Path | None = None,
    breakdown_path: Path | None = None,
    instrument: str = "acoustic",
    engine: str = "auto",
    timeline: dict | None = None,
) -> Path:
    ws_root = Path(__file__).resolve().parent.parent
    studio_html = ws_root / "examples" / "estudio_papercraft_pro.html"
    srt_cues = parse_srt(srt_path) if (srt_path and srt_path.exists()) else []
    shot_schedule = load_shot_schedule(breakdown_path)
    lyrics = lyrics or [
        "Palavras Ao Vento",
        "Que o nosso amor pra sempre viva",
        "Minha dádiva",
        "Palavras ao vento!",
    ]

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        tmp_dir = Path(td)
        cutout_png: Path | None = None
        meta: dict = {"valid_head": False}
        if photo_path is not None and photo_path.is_file():
            cand_png = tmp_dir / "head_cutout.png"
            _, meta = photo_to_papercraft(photo_path, cand_png, size=512, k_colors=10)
            if meta.get("valid_head"):
                cutout_png = cand_png

        wav_path, bass_env, vocal_env, total_frames = load_or_synthesize_audio(audio_path, duration, tmp_dir)

        browser_exe = find_headless_browser() if engine in ("auto", "chrome-1080p") else None
        if browser_exe and studio_html.exists():
            _render_via_chrome_cdp(
                browser_exe=browser_exe,
                studio_html=studio_html,
                cutout_png=cutout_png,
                meta=meta,
                wav_path=wav_path,
                bass_env=bass_env,
                vocal_env=vocal_env,
                total_frames=total_frames,
                shot_schedule=shot_schedule,
                srt_cues=srt_cues,
                lyrics=lyrics,
                title=title,
                instrument=instrument,
                output_mp4=output_mp4,
                tmp_dir=tmp_dir,
                timeline=timeline,
            )
        else:
            if any(track.get("id") == "performance" and track.get("itens") for track in (timeline or {}).get("trilhas", [])):
                raise RuntimeError("Eventos de performance exigem Chrome/Edge; o renderizador alternativo não os suporta.")
            if cutout_png is None:
                raise RuntimeError("Chrome/Edge necessário para renderizar o palco da banda completa.")
            _render_via_pillow_fallback(
                cutout_png=cutout_png,
                wav_path=wav_path,
                bass_env=bass_env,
                vocal_env=vocal_env,
                total_frames=total_frames,
                srt_cues=srt_cues,
                lyrics=lyrics,
                title=title,
                output_mp4=output_mp4,
                tmp_dir=tmp_dir,
            )
    return output_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="Renderizador Full HD 1080x1920 Papercraft Stop-Motion Pro v3.")
    parser.add_argument("--photo", type=Path, required=True, help="Foto real da pessoa/personagem")
    parser.add_argument("--audio", type=Path, default=None, help="Arquivo de música opcional (.mp3/.wav/.mp4)")
    parser.add_argument("--breakdown", type=Path, default=None, help="breakdown.json do rea-video para clonar cortes")
    parser.add_argument("--srt", type=Path, default=None, help="Legenda .srt opcional")
    parser.add_argument("--instrument", choices=["acoustic", "electric", "solo"], default="acoustic", help="Modo de performance")
    parser.add_argument("--engine", choices=["auto", "chrome-1080p", "pillow-hd"], default="auto", help="Motor gráfico")
    parser.add_argument("-o", "--output", type=Path, default=Path("remakes/papercraft_1080p.mp4"), help="MP4 Full HD final")
    parser.add_argument("--duration", type=float, default=12.0, help="Duração em segundos (0 = música inteira)")
    parser.add_argument("--title", type=str, default="Papercraft Studio", help="Título na placa superior")
    args = parser.parse_args()

    out = render_video(
        args.photo,
        args.output,
        audio_path=args.audio,
        duration=args.duration,
        title=args.title,
        srt_path=args.srt,
        breakdown_path=args.breakdown,
        instrument=args.instrument,
        engine=args.engine,
    )
    print(f"Vídeo Full HD 1080x1920 renderizado: {out.resolve()}")


if __name__ == "__main__":
    main()
