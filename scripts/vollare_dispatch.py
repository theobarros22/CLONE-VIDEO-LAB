r"""
Despachante Multi-Motor & Aceleração GPU (`scripts/vollare_dispatch.py`).

Conecta ao CLONE VIDEO LAB quatro capacidades aprovadas (com ponte opcional read-only
para `VOLLARE_ROOT` quando disponível na máquina, e implementação autônoma portátil
para qualquer usuário do repositório público no GitHub):

  1. `align_phonetic_lipsync`: Alinhamento fonético palavra-a-palavra em PT-BR usando
     Silero VAD (`sherpa_onnx`) + ponderação vocálica (`[aeiouáéíóúâêôãõ]`, mesma matemática
     de `nucleo/transcrever_gpu.py`);
  2. `extract_person_alpha_rvm`: Recorte alfa de pessoa real em vídeo usando Robust Video
     Matting (`rvm_mobilenetv3_fp32.onnx` em CUDA/CPU) + conversão direta para boneco
     Identity-Locked (`photo_to_papercraft`);
  3. `render_clone_impacto`: Motor vertical 1080x1920 de cortes rápidos (~2.4s ou clonados
     do `breakdown.json`), soco de zoom anti-watermark, flash + glitch RGB nos cortes e
     legenda máquina de escrever com palavra ativa em `#FFE21A` e destaque `#FF2A2A`;
  4. `render_tinta_e_pino`: Motor vertical 1080x1920 estilo *Vollare Tinta & Pino*
     (`desenho_tinta_retro`): papel envelhecido `#F3E8D2`, braços articulados FK de 2
     segmentos com bailarinas de latão (`#D4AF37`), boca 12Hz sincronizada às vogais,
     desalinhamento cromático Cb/Cr de 2px + grão e legenda nítida pós-grade!
"""

from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

import json
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from photo_to_papercraft import extract_full_photo_papercraft_layers, photo_to_papercraft
from animate_marionette_9x16 import render_marionette_video_9x16
from timeline_export import items as timeline_items

VOLLARE_ROOT = Path(os.environ.get("VOLLARE_ROOT", r"L:\vollare-studio"))


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    fontes_bib = Path(os.environ.get("VOLLARE_FONTES_LIB", r"L:\bibliotecas\FONTES\google-fonts"))
    candidates = [
        fontes_bib / "ArchivoBlack-Regular.ttf",
        fontes_bib / "Anton-Regular.ttf",
        fontes_bib / "Rubik-Bold.ttf",
        Path(r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf"),
        Path(r"C:\Windows\Fonts\impact.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for c in candidates:
        if c.is_file():
            try:
                return ImageFont.truetype(str(c), size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _avail_commit_mb() -> float:
    if os.name != "nt":
        return 4096.0
    import ctypes

    class _MEM(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    st = _MEM()
    st.dwLength = ctypes.sizeof(_MEM)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return st.ullAvailPageFile / (1024 * 1024)
    return 1024.0


# ============================================================================
# 1. ALINHAMENTO FONÉTICO PALAVRA-A-PALAVRA (SILERO VAD + PESO VOCÁLICO PT-BR)
# ============================================================================
def _vowel_weight(word: str) -> float:
    vowels = len(re.findall(r"[aeiouáéíóúâêôãõ]", word.lower()))
    return max(1, vowels) + 0.4


def _detect_speech_windows(audio_path: Path | None, duration_s: float) -> list[tuple[float, float]]:
    if audio_path is None or not audio_path.is_file():
        return [(0.15, max(0.5, duration_s - 0.15))]

    try:
        raw = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-t",
                str(duration_s),
                "-i",
                str(audio_path),
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                "-",
            ],
            capture_output=True,
            check=True,
        ).stdout
        samples = np.frombuffer(raw, dtype=np.float32)
        if samples.size < 800:
            return [(0.1, max(0.4, duration_s - 0.1))]

        # Tenta Silero VAD via sherpa_onnx apenas quando há folga confortável de pagefile (> 900 MB)
        vad_model = Path(os.environ.get("SILERO_VAD_MODEL", str(VOLLARE_ROOT / "nucleo" / "modelos" / "silero_vad.onnx")))
        if vad_model.is_file() and _avail_commit_mb() > 900.0:
            try:
                import sherpa_onnx  # type: ignore

                cfg = sherpa_onnx.VadModelConfig()
                cfg.silero_vad.model = str(vad_model)
                cfg.silero_vad.min_silence_duration = 0.22
                cfg.silero_vad.min_speech_duration = 0.18
                cfg.sample_rate = 16000
                cfg.num_threads = 1
                vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=max(10, int(duration_s) + 4))
                for i in range(0, len(samples), 512):
                    vad.accept_waveform(samples[i : i + 512])
                vad.flush()
                segs: list[tuple[float, float]] = []
                while not vad.empty():
                    s = vad.front
                    t0 = s.start / 16000.0
                    t1 = t0 + len(s.samples) / 16000.0
                    segs.append((round(t0, 3), round(min(duration_s, t1), 3)))
                    vad.pop()
                del vad
                if segs:
                    return segs
            except Exception:
                pass

        # Fallback portátil por energia RMS vocal (sem depender de arquivo externo)
        hop = 800  # 50 ms a 16 kHz
        energies = [float(np.sqrt(np.mean(samples[i : i + hop] ** 2) + 1e-12)) for i in range(0, len(samples) - hop, hop)]
        if not energies:
            return [(0.1, max(0.4, duration_s - 0.1))]
        thr = max(float(np.percentile(energies, 28)) * 1.15, 0.008)
        windows: list[tuple[float, float]] = []
        in_sp = False
        st = 0.0
        for idx, e in enumerate(energies):
            t = idx * 0.05
            if e >= thr and not in_sp:
                in_sp = True
                st = t
            elif e < thr and in_sp:
                if t - st >= 0.18:
                    windows.append((round(st, 3), round(t, 3)))
                in_sp = False
        if in_sp and (duration_s - st) >= 0.18:
            windows.append((round(st, 3), round(duration_s, 3)))
        return windows or [(0.12, max(0.4, duration_s - 0.12))]
    except Exception:
        return [(0.12, max(0.4, duration_s - 0.12))]


def align_phonetic_lipsync(audio_path: Path | None, lyrics_lines: list[str], duration_s: float) -> list[dict]:
    """Distribui cada palavra nas janelas reais de voz ponderando pela contagem de vogais em PT-BR."""
    clean_lines = [ln.strip() for ln in lyrics_lines if ln.strip()] or ["Clone Video Lab em ação"]
    words_all: list[tuple[int, str]] = []
    for l_idx, ln in enumerate(clean_lines):
        for w in ln.split():
            words_all.append((l_idx, w))
    if not words_all:
        return []

    windows = _detect_speech_windows(audio_path, duration_s)
    total_voiced = sum(max(0.05, b - a) for a, b in windows)
    weights = [_vowel_weight(w) for _, w in words_all]
    total_w = sum(weights) or 1.0

    aligned: list[dict] = []
    cursor_voiced = 0.0
    for (line_idx, word), wt in zip(words_all, weights):
        span = (wt / total_w) * total_voiced
        mid_target = cursor_voiced + span * 0.5
        acc = 0.0
        w_start, w_end = windows[0][0], windows[-1][1]
        for a, b in windows:
            seg_len = max(0.05, b - a)
            if cursor_voiced <= acc + seg_len or a == windows[-1][0]:
                local_off = max(0.0, cursor_voiced - acc)
                w_start = min(duration_s - 0.04, a + local_off)
                w_end = min(duration_s, w_start + max(0.08, span * 0.92))
                break
            acc += seg_len
        cursor_voiced += span

        low_w = word.lower()
        if any(v in low_w for v in ("a", "á", "ã", "â")):
            mouth = "AH"
        elif any(v in low_w for v in ("o", "ó", "ô", "u", "ú")):
            mouth = "OH"
        elif any(v in low_w for v in ("e", "é", "ê", "i", "í")):
            mouth = "HALF"
        else:
            mouth = "SMILE"

        aligned.append(
            {
                "line": line_idx,
                "word": word,
                "start": round(w_start, 3),
                "end": round(max(w_start + 0.08, w_end), 3),
                "mouth": mouth,
                "weight": round(wt, 2),
                "mid": round(mid_target, 3),
            }
        )
    return aligned


# ============================================================================
# 2. RECORTE ALFA DE PESSOA EM VÍDEO (RVM ONNX GPU/CPU -> BONECO IDENTITY LOCK)
# ============================================================================
def extract_person_alpha_rvm(
    video_path: Path,
    out_assets_dir: Path,
    *,
    start_s: float = 0.5,
    duration_s: float = 2.5,
) -> dict[str, Any]:
    """Recorta pessoa real de um vídeo usando `rvm_mobilenetv3_fp32.onnx` (ou GrabCut se modelo ausente)."""
    out_assets_dir.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^a-zA-Z0-9_-]", "_", video_path.stem)[:32]
    rgba_png = out_assets_dir / f"{stem}_rvm_rgba.png"
    cutout_png = out_assets_dir / f"{stem}_cutout.png"
    alpha_mkv = out_assets_dir / f"{stem}_rvm_alpha.mkv"

    rvm_model = Path(os.environ.get("RVM_MODEL_PATH", str(VOLLARE_ROOT / "nucleo" / "modelos" / "rvm_mobilenetv3_fp32.onnx")))
    used_engine = "grabcut-keyframe"
    provider_used = "CPU"
    frames_processed = 0

    if rvm_model.is_file():
        try:
            import onnxruntime as ort  # type: ignore

            probe = json.loads(
                subprocess.run(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-select_streams",
                        "v:0",
                        "-show_entries",
                        "stream=width,height,r_frame_rate",
                        "-of",
                        "json",
                        str(video_path),
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout
            )["streams"][0]
            w, h = int(probe["width"]), int(probe["height"])
            fps = probe.get("r_frame_rate", "24")
            try:
                ort.preload_dlls()
            except Exception:
                pass
            sess_opts = ort.SessionOptions()
            sess_opts.intra_op_num_threads = 2
            sess_opts.enable_cpu_mem_arena = False
            sess_opts.enable_mem_pattern = False
            provs = ["CUDAExecutionProvider", "CPUExecutionProvider"] if _avail_commit_mb() > 2200.0 else ["CPUExecutionProvider"]
            sess = ort.InferenceSession(str(rvm_model), sess_options=sess_opts, providers=provs)
            provider_used = sess.get_providers()[0]
            rec = [np.zeros([1, 1, 1, 1], np.float32) for _ in range(4)]
            ds = np.array([min(1.0, 512.0 / max(w, h))], np.float32)

            src = subprocess.Popen(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-ss",
                    str(start_s),
                    "-t",
                    str(duration_s),
                    "-i",
                    str(video_path),
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-",
                ],
                stdout=subprocess.PIPE,
            )
            dst = subprocess.Popen(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "gray",
                    "-s",
                    f"{w}x{h}",
                    "-r",
                    str(fps),
                    "-i",
                    "-",
                    "-c:v",
                    "ffv1",
                    str(alpha_mkv),
                ],
                stdin=subprocess.PIPE,
            )
            best_score = -1.0
            best_rgba: np.ndarray | None = None
            assert src.stdout is not None and dst.stdin is not None
            frame_bytes = w * h * 3
            while True:
                buf = src.stdout.read(frame_bytes)
                if len(buf) < frame_bytes:
                    break
                rgb = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
                x = rgb.transpose(2, 0, 1)[None].astype(np.float32) / 255.0
                _fgr, pha, *rec = sess.run(
                    None,
                    {"src": x, "r1i": rec[0], "r2i": rec[1], "r3i": rec[2], "r4i": rec[3], "downsample_ratio": ds},
                )
                alpha_u8 = (pha[0, 0] * 255.0).clip(0, 255).astype(np.uint8)
                dst.stdin.write(alpha_u8.tobytes())
                frames_processed += 1

                fg_cov = float(np.mean(alpha_u8 > 140))
                if 0.05 <= fg_cov <= 0.85 and fg_cov > best_score:
                    best_score = fg_cov
                    # Compõe sobre papel creme para alimentar photo_to_papercraft sem fundo distraído
                    a_f = (alpha_u8.astype(np.float32) / 255.0)[..., None]
                    cream = np.full_like(rgb, (245, 238, 224), dtype=np.uint8)
                    comp = (rgb * a_f + cream * (1.0 - a_f)).astype(np.uint8)
                    best_rgba = np.dstack([comp, alpha_u8])

            dst.stdin.close()
            dst.wait()
            src.wait()
            if best_rgba is not None:
                Image.fromarray(best_rgba, mode="RGBA").save(rgba_png)
                used_engine = "rvm-onnx"
        except Exception:
            pass

    if not rgba_png.is_file():
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-ss",
                str(start_s),
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                str(rgba_png),
            ],
            check=True,
        )
        frames_processed = max(frames_processed, 1)

    _, meta = photo_to_papercraft(rgba_png, cutout_png, size=512, k_colors=10)
    return {
        "engine": used_engine,
        "provider": provider_used,
        "frames": frames_processed,
        "rgba_path": rgba_png,
        "cutout_path": cutout_png,
        "alpha_mkv": alpha_mkv if alpha_mkv.is_file() else None,
        "meta": meta,
    }


# ============================================================================
# 3. MOTOR CLONE IMPACTO (CORTES RÁPIDOS + GLITCH RGB + TYPEWRITER AMARELO/VERMELHO)
# ============================================================================
def _read_cut_times(breakdown_path: Path | None, duration: float) -> list[float]:
    if breakdown_path and breakdown_path.is_file():
        try:
            data = json.loads(breakdown_path.read_text(encoding="utf-8"))
            cuts = [0.0]
            for s in data.get("shots") or []:
                st = float(s.get("start", 0.0))
                if 0.25 < st < duration - 0.25:
                    cuts.append(st)
            if len(cuts) >= 2:
                return sorted(set(cuts))
        except Exception:
            pass
    step = 2.2
    return [round(i * step, 3) for i in range(max(1, int(duration // step) + 1)) if i * step < duration - 0.2]


_PAPER_VISEME_RADII = {
    "B": (0.36, 0.11),
    "C": (0.41, 0.26),
    "D": (0.48, 0.43),
    "E": (0.29, 0.38),
    "F": (0.24, 0.24),
}
_VISUAL_IMPACTS = ("bumbo", "caixa", "cordas")
_VISEME_SINGERS = ("john", "paul", "george", "ringo")
_VisemeSpan = tuple[int, int, str, bool, str]
_ImpactSpan = tuple[int, int, str, float, bool]


def _timeline_fps(timeline: dict[str, Any], render_fps: int) -> float:
    rate = float(timeline.get("fps", render_fps))
    if not math.isfinite(rate) or rate <= 0:
        raise ValueError("FPS inválido na timeline.")
    return rate


def _performance_intervals(
    timeline: dict[str, Any] | None, render_fps: int,
) -> tuple[list[_VisemeSpan] | None, list[_ImpactSpan]]:
    # None deixa a boca no modo legado. Uma trilha de visemas vazia após
    # filtrar cues ocultos representa silêncio editorial.
    visemes: list[_VisemeSpan] | None = None
    impacts: list[_ImpactSpan] = []
    if timeline is None:
        return visemes, impacts
    rate = _timeline_fps(timeline, render_fps)
    for cue in timeline_items(timeline, "performance"):
        kind = cue.get("tipo")
        if kind == "visema" and visemes is None:
            visemes = []
        if cue.get("oculto") or kind not in ("visema", "impacto"):
            continue
        start = math.ceil(cue["t0"] * render_fps / rate)
        end = math.ceil(cue["t1"] * render_fps / rate)
        if start >= end:
            continue
        param = cue.get("param") or {}
        if kind == "visema":
            shape = param.get("visema")
            if (
                param.get("cantor") in _VISEME_SINGERS
                and isinstance(shape, str)
                and (shape in ("X", "A") or shape in _PAPER_VISEME_RADII)
            ):
                assert visemes is not None
                visemes.append((start, end, shape, bool(param.get("manual") or cue.get("travado") or cue.get("origem") == "humano"), param["cantor"]))
        else:
            instrument = param.get("instrumento")
            strength = param.get("intensidade")
            if instrument in _VISUAL_IMPACTS and isinstance(strength, (int, float)) and 0.0 <= strength <= 1.0:
                impacts.append((start, end, instrument, float(strength), bool(param.get("manual") or cue.get("travado") or cue.get("origem") == "humano")))
    return visemes, impacts


def _active_viseme(intervals: list[_VisemeSpan] | None, frame: int, singer: str | None = None) -> str | None:
    if intervals is None:
        return None
    # Tinta e Foto têm uma boca. Cues manuais vencem e, em empate, o
    # início mais recente prevalece para manter uma única pose por quadro.
    active = max(
        (cue for cue in reversed(intervals) if cue[0] <= frame < cue[1] and (singer is None or cue[4] == singer)),
        key=lambda cue: (cue[3], cue[0]),
        default=None,
    )
    return active[2] if active else "X"


def _mapped_face_mouths(faces: list[dict], mapping: dict) -> dict[str, tuple[tuple[float, float], float]]:
    if not isinstance(mapping, dict):
        raise ValueError("O mapeamento de personagens deve ser um objeto.")
    result = {}
    used = set()
    for singer, index in mapping.items():
        if singer not in _VISEME_SINGERS or type(index) is not int or index < 0 or index >= len(faces) or index in used:
            raise ValueError("Mapeamento de personagens inválido ou repetido.")
        used.add(index)
        face = faces[index]
        result[singer] = (tuple(face["mouth"]), float(face["mouth_w"]))
    return result


def _active_impacts(intervals: list[_ImpactSpan], frame: int) -> tuple[float, float, float]:
    if not intervals:
        return 0.0, 0.0, 0.0
    levels = dict.fromkeys(_VISUAL_IMPACTS, 0.0)
    priorities = dict.fromkeys(_VISUAL_IMPACTS, -1)
    for start, end, instrument, strength, manual in intervals:
        if start <= frame < end:
            if int(manual) > priorities[instrument]:
                levels[instrument], priorities[instrument] = strength, int(manual)
            elif int(manual) == priorities[instrument]:
                levels[instrument] = max(levels[instrument], strength)
    return levels["bumbo"], levels["caixa"], levels["cordas"]


def _draw_paper_viseme(
    canvas: Image.Image, draw: ImageDraw.ImageDraw, x: int, y: int, mouth_width: float,
    viseme: str, ink: tuple[int, int, int],
) -> None:
    mask_x = max(5, round(mouth_width * 0.57))
    mask_y = max(4, round(mouth_width * 0.38))
    skin = canvas.getpixel((
        min(canvas.width - 1, max(0, x)),
        min(canvas.height - 1, max(0, y - mask_y - 3)),
    ))
    draw.ellipse((x - mask_x, y - mask_y, x + mask_x, y + mask_y), fill=skin)
    radii = _PAPER_VISEME_RADII.get(viseme)
    if radii is None:
        half_line = max(3, round(mouth_width * (0.36 if viseme == "A" else 0.31)))
        draw.line((x - half_line, y, x + half_line, y), fill=ink, width=max(2, round(mouth_width * 0.045)))
        return
    radius_x = max(2, round(mouth_width * radii[0]))
    radius_y = max(2, round(mouth_width * radii[1]))
    draw.ellipse((x - radius_x, y - radius_y, x + radius_x, y + radius_y), fill=ink)
    if viseme in ("C", "D"):
        tongue_width = max(1, round(radius_x * 0.58))
        draw.ellipse(
            (x - tongue_width, y + radius_y // 4, x + tongue_width, y + radius_y * 3 // 4),
            fill=(180, 85, 77),
        )


def _caption_intervals(
    timeline: dict[str, Any] | None, render_fps: int,
) -> list[tuple[int, int, str]] | None:
    if timeline is None:
        return None
    timeline_fps = _timeline_fps(timeline, render_fps)

    intervals = []
    for item in timeline_items(timeline, "legendas"):
        text = (item.get("param") or {}).get("texto")
        if item.get("oculto") or not isinstance(text, str) or not text.strip():
            continue
        # A pose pode estar em 12 fps, mas a legenda é amostrada no quadro bruto.
        start = math.ceil(item["t0"] * render_fps / timeline_fps)
        end = math.ceil(item["t1"] * render_fps / timeline_fps)
        if start < end:
            intervals.append((start, end, text.strip()))
    return intervals


def _edited_caption_at(intervals: list[tuple[int, int, str]], frame: int) -> str:
    return "\n".join(text for start, end, text in intervals if start <= frame < end)


def _draw_edited_caption(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    width: int, top: int, color: tuple[int, int, int], background: tuple[int, int, int],
    outline: tuple[int, int, int] | None = None,
) -> None:
    max_width = width - 192
    lines = []
    for paragraph in text.splitlines():
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}" if line else word
            if line and draw.textlength(candidate, font=font) > max_width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    wrapped = "\n".join(lines)
    spacing = 8
    left, upper, right, lower = draw.multiline_textbbox(
        (0, 0), wrapped, font=font, spacing=spacing, align="center",
    )
    if isinstance(font, ImageFont.FreeTypeFont):
        scale = min(1.0, max_width / max(1, right - left), (1760 - top) / max(1, lower - upper))
        if scale < 1.0:
            font = font.font_variant(size=max(1, int(font.size * scale)))
            spacing = max(1, int(spacing * scale))
            left, upper, right, lower = draw.multiline_textbbox(
                (0, 0), wrapped, font=font, spacing=spacing, align="center",
            )
    text_width, text_height = right - left, lower - upper
    x = (width - text_width) / 2
    draw.rounded_rectangle(
        (x - 28, top - 16, x + text_width + 28, top + text_height + 16),
        radius=12, fill=background, outline=outline, width=3,
    )
    draw.multiline_text(
        (x - left, top - upper), wrapped, fill=color, font=font, spacing=spacing, align="center",
    )


def render_clone_impacto(
    *,
    photo_path: Path,
    output_mp4: Path,
    audio_path: Path | None,
    duration: float,
    title: str,
    lyrics: list[str],
    breakdown_path: Path | None = None,
    timeline: dict[str, Any] | None = None,
) -> Path:
    """Renderiza vídeo vertical 1080x1920 @ 24fps no estilo Clone Impacto (cortes + glitch + legenda ativa)."""
    if any(item.get("tipo") == "visema" and not item.get("oculto") for item in timeline_items(timeline or {}, "performance")):
        master = Path(__file__).resolve().parents[1] / "docs/gallery/07_frame_mestre_vertical_9x16_beatles.jpg"
        if photo_path.resolve() != master.resolve() or audio_path is None:
            raise ValueError("Clone Impacto não suporta visemas nesta imagem; use o frame mestre vertical aprovado e uma música.")
        output_mp4.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="clonelab-impact-") as temp:
            rig_video = Path(temp) / "rig.mp4"
            render_marionette_video_9x16(master_9x16=master, audio_path=audio_path, output_mp4=rig_video,
                                         duration=duration, show_banners=False, timeline=timeline)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(rig_video),
                            "-vf", "eq=contrast=1.08:saturation=0.92", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "18", "-c:a", "copy", str(output_mp4)], check=True)
        return output_mp4
    w, h, fps = 1080, 1920, 24
    total_frames = max(24, int(round(duration * fps)))
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    cuts = _read_cut_times(breakdown_path, duration)
    caption_intervals = _caption_intervals(timeline, fps)
    _, impact_intervals = _performance_intervals(timeline, fps)
    aligned_words = align_phonetic_lipsync(audio_path, lyrics, duration) if caption_intervals is None else []

    src_img = Image.open(photo_path).convert("RGB")
    iw, ih = src_img.size
    scale = max(w / iw, h / ih) * 1.18
    nw, nh = int(iw * scale), int(ih * scale)
    base_rgb = np.array(src_img.resize((nw, nh), Image.Resampling.LANCZOS), dtype=np.uint8)
    gray_3 = cv2.cvtColor(cv2.cvtColor(base_rgb, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    blended = cv2.addWeighted(base_rgb, 0.62, gray_3, 0.38, -18.0)
    base_big = cv2.convertScaleAbs(blended, alpha=1.18, beta=0)
    del base_rgb, gray_3, blended

    font_tag = _load_font(34, bold=True)
    font_title = _load_font(68, bold=True)
    font_cap = _load_font(54, bold=True)
    keywords_red = {w_item["word"].lower().strip(".,!?") for i, w_item in enumerate(aligned_words) if i % 3 == 1}

    tmp_vid = output_mp4.with_name(f"{output_mp4.stem}_raw_impacto.mp4")
    enc = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(tmp_vid),
        ],
        stdin=subprocess.PIPE,
    )
    assert enc.stdin is not None

    yy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    vig_2d = np.clip((1.0 - 0.42 * (xx * xx + yy * yy)) * 255.0, 90.0, 255.0).astype(np.uint8)
    vignette_u8 = np.repeat(vig_2d[:, :, None], 3, axis=2)
    del yy, xx, vig_2d

    for f_idx in range(total_frames):
        t = f_idx / fps
        shot_idx = sum(1 for c in cuts if c <= t) - 1
        cut_start = cuts[max(0, shot_idx)]
        dt_cut = t - cut_start

        # Soco de zoom no corte + Ken Burns alternado por plano (anti-watermark)
        punch = 0.11 * math.exp(-dt_cut * 9.0)
        kick, snare, strings = _active_impacts(impact_intervals, f_idx)
        zoom = 1.0 + punch + 0.04 * (dt_cut / 2.5) + 0.075 * kick + 0.045 * snare + 0.03 * strings
        cw_crop = min(nw, max(320, int(w / zoom)))
        ch_crop = min(nh, max(560, int(h / zoom)))
        pan_x = int((nw - cw_crop) * (0.5 + 0.22 * math.sin(shot_idx * 1.9) + 0.06 * strings))
        pan_y = int((nh - ch_crop) * (0.42 + 0.15 * math.cos(shot_idx * 1.3) + 0.04 * snare))
        crop = base_big[pan_y : pan_y + ch_crop, pan_x : pan_x + cw_crop]
        frame = cv2.resize(crop, (w, h), interpolation=cv2.INTER_LINEAR)

        # Glitch cromático RGB + flash nos primeiros 4 quadros de cada corte
        if dt_cut < (4.0 / fps):
            shift = int(18 * (1.0 - dt_cut * fps / 4.0))
            if shift > 0:
                gl = frame.copy()
                gl[:, shift:, 0] = frame[:, :-shift, 0]
                gl[:, :-shift, 2] = frame[:, shift:, 2]
                frame = gl
            if dt_cut < (1.6 / fps):
                frame = cv2.add(frame, 95)

        # Scanlines + vinheta dramática em uint8 C++ (zero buffers float32 por quadro!)
        frame = cv2.multiply(frame, vignette_u8, scale=1.0 / 255.0, dtype=cv2.CV_8U)
        frame[::4, :, :] = (frame[::4, :, :] >> 3) * 7

        pil_im = Image.fromarray(frame, mode="RGB")
        dr = ImageDraw.Draw(pil_im)

        # Selo superior estilo Clone Impacto (losango vetorial p/ nunca faltar glifo)
        dr.rounded_rectangle((56, 78, 442, 136), radius=8, fill=(196, 0, 0))
        dr.polygon([(78, 107), (88, 97), (98, 107), (88, 117)], fill=(255, 226, 26))
        dr.text((110, 89), "CLONE IMPACTO · LIVE", fill=(255, 255, 255), font=font_tag)

        # Título de impacto nos primeiros 2.4s
        if t < 2.6:
            dr.rectangle((56, 162, w - 56, 274), fill=(10, 14, 20))
            dr.rectangle((56, 162, 68, 274), fill=(255, 226, 26))
            dr.text((88, 182), title.upper()[:24], fill=(255, 255, 255), font=font_title)

        if caption_intervals is not None:
            caption = _edited_caption_at(caption_intervals, f_idx)
            if caption:
                _draw_edited_caption(dr, caption, font_cap, w, 1455, (255, 226, 26), (8, 11, 16), (44, 64, 89))

        # Legenda máquina de escrever ancorada na palavra ativa (modo legado).
        active = next((it for it in aligned_words if it["start"] <= t <= it["end"] + 0.18), None)
        if active is None and aligned_words:
            past = [it for it in aligned_words if it["start"] <= t]
            active = past[-1] if past else aligned_words[0]

        if active is not None and t >= 0.25:
            line_words = [it for it in aligned_words if it["line"] == active["line"] and it["start"] <= t + 0.08] or [active]
            if line_words:
                dr.rounded_rectangle((64, 1420, w - 64, 1650), radius=14, fill=(8, 11, 16))
                dr.rounded_rectangle((64, 1420, w - 64, 1650), radius=14, outline=(44, 64, 89), width=3)
                cx_t, cy_t = 96, 1455
                for w_it in line_words[:8]:
                    txt = w_it["word"].upper()
                    is_now = w_it is active
                    clean_k = w_it["word"].lower().strip(".,!?")
                    color = (255, 226, 26) if is_now else ((255, 52, 52) if clean_k in keywords_red else (242, 246, 252))
                    bbox = dr.textbbox((0, 0), txt + " ", font=font_cap)
                    tw_w = bbox[2] - bbox[0]
                    if cx_t + tw_w > w - 96:
                        cx_t = 96
                        cy_t += 72
                    dr.text((cx_t, cy_t), txt, fill=color, font=font_cap)
                    cx_t += tw_w

        enc.stdin.write(np.asarray(pil_im, dtype=np.uint8).tobytes())

    enc.stdin.close()
    enc.wait()
    _mux_audio_or_groove(tmp_vid, output_mp4, audio_path, duration)
    return output_mp4


# ============================================================================
# 4. MOTOR VOLLARE TINTA & PINO (`desenho_tinta_retro`: FK + LATÃO + CB/CR + GRÃO)
# ============================================================================
def _retro_finish_cbcr(rgb: np.ndarray, frame_idx: int) -> np.ndarray:
    """Desalinhamento cromático de 2px nos canais Cb/Cr + grão de luminância leve em int8 (zero float32 HD)."""
    ycrcb = cv2.cvtColor(rgb, cv2.COLOR_RGB2YCrCb)
    ycrcb[:, 2:, 1] = ycrcb[:, :-2, 1]  # Cr +2px
    ycrcb[:, :-2, 2] = ycrcb[:, 2:, 2]  # Cb -2px
    rng = np.random.default_rng(1000 + (frame_idx // 2))
    grain_small = rng.integers(-6, 7, size=(rgb.shape[0] // 4, rgb.shape[1] // 4), dtype=np.int16)
    grain_full = cv2.resize(grain_small, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_NEAREST)
    ycrcb[..., 0] = cv2.add(ycrcb[..., 0], grain_full, dtype=cv2.CV_8U)
    return cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2RGB)


def render_tinta_e_pino(
    *,
    photo_path: Path,
    output_mp4: Path,
    audio_path: Path | None,
    duration: float,
    title: str,
    lyrics: list[str],
    breakdown_path: Path | None = None,
    timeline: dict[str, Any] | None = None,
) -> Path:
    """Renderiza vídeo 1080x1920 @ 24fps (cadência 12fps) no estilo Vollare Tinta & Pino."""
    w, h, fps = 1080, 1920, 24
    total_frames = max(24, int(round(duration * fps)))
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    cuts = _read_cut_times(breakdown_path, duration)
    caption_intervals = _caption_intervals(timeline, fps)
    viseme_intervals, impact_intervals = _performance_intervals(timeline, fps)
    singer = (timeline or {}).get("personagem_tinta")
    if singer is not None and singer not in _VISEME_SINGERS:
        raise ValueError("Personagem Tinta inválido.")
    aligned_words = align_phonetic_lipsync(audio_path, lyrics, duration) if viseme_intervals is None else []

    # Gera cabeça recortada estilo papel/nanquim
    tmp_head = output_mp4.parent / f"_{output_mp4.stem}_tinta_head.png"
    _, head_meta = photo_to_papercraft(photo_path, tmp_head, size=480, k_colors=8)
    head_rgba = Image.open(tmp_head).convert("RGBA")

    # Converte cabeça para tom nanquim sépia sobre papel creme
    h_np = np.array(head_rgba, dtype=np.float32)
    gray = 0.299 * h_np[..., 0] + 0.587 * h_np[..., 1] + 0.114 * h_np[..., 2]
    sepia_r = np.clip(gray * 1.04 + 14, 0, 255)
    sepia_g = np.clip(gray * 0.95 + 4, 0, 255)
    sepia_b = np.clip(gray * 0.82 - 8, 0, 255)
    head_sepia = Image.fromarray(
        np.dstack([sepia_r, sepia_g, sepia_b, h_np[..., 3]]).astype(np.uint8),
        mode="RGBA",
    )

    font_hdr = _load_font(44, bold=True)
    font_cap = _load_font(52, bold=True)

    # Fundo de papel antigo (#F3E8D2) com retícula leve + moldura dupla de nanquim
    bg_base = Image.new("RGB", (w, h), (243, 232, 210))
    bg_dr = ImageDraw.Draw(bg_base)
    for gy in range(160, 1360, 120):
        bg_dr.line((58, gy, w - 58, gy), fill=(228, 215, 190), width=1)
    for gx in range(140, w - 60, 140):
        bg_dr.line((gx, 64, gx, 1358), fill=(228, 215, 190), width=1)
    bg_dr.rectangle((42, 48, w - 42, h - 48), outline=(38, 26, 20), width=6)
    bg_dr.rectangle((56, 62, w - 56, h - 62), outline=(38, 26, 20), width=2)
    bg_dr.line((42, 1360, w - 42, 1360), fill=(38, 26, 20), width=5)

    tmp_vid = output_mp4.with_name(f"{output_mp4.stem}_raw_tinta.mp4")
    enc = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(tmp_vid),
        ],
        stdin=subprocess.PIPE,
    )
    assert enc.stdin is not None

    ink = (33, 22, 17)
    brass = (212, 175, 55)
    brass_rim = (92, 68, 18)

    def _draw_fk_limb(draw: ImageDraw.ImageDraw, sx: float, sy: float, a1: float, a2: float, l1: float = 155.0, l2: float = 142.0) -> None:
        ex = sx + math.cos(a1) * l1
        ey = sy + math.sin(a1) * l1
        hx = ex + math.cos(a1 + a2) * l2
        hy = ey + math.sin(a1 + a2) * l2
        # Sombra sépia do recorte
        draw.line((sx + 7, sy + 9, ex + 7, ey + 9), fill=(198, 182, 154), width=34)
        draw.line((ex + 7, ey + 9, hx + 7, hy + 9), fill=(198, 182, 154), width=30)
        # Segmentos preenchidos em nanquim + papel
        draw.line((sx, sy, ex, ey), fill=ink, width=34)
        draw.line((sx, sy, ex, ey), fill=(248, 241, 226), width=22)
        draw.line((ex, ey, hx, hy), fill=ink, width=30)
        draw.line((ex, ey, hx, hy), fill=(248, 241, 226), width=18)
        # Mão recortada
        draw.ellipse((hx - 22, hy - 22, hx + 22, hy + 22), fill=(248, 241, 226), outline=ink, width=5)
        # Pinos/bailarinas de latão nas articulações!
        for jx, jy in ((sx, sy), (ex, ey)):
            draw.ellipse((jx - 11, jy - 11, jx + 11, jy + 11), fill=brass, outline=brass_rim, width=3)
            draw.line((jx - 5, jy, jx + 5, jy), fill=brass_rim, width=2)

    for f_idx in range(total_frames):
        # Cadência "em dois" (12 fps) autêntica
        step_idx = f_idx // 2
        t = (step_idx * 2) / fps
        shot_idx = sum(1 for c in cuts if c <= t) - 1

        canvas = bg_base.copy()
        dr = ImageDraw.Draw(canvas)

        # Cabeçalho editorial retrô
        dr.text((84, 88), title.upper()[:26], fill=ink, font=font_hdr)

        # Movimento FK sincronizado ao tempo e plano
        kick, snare, strings = _active_impacts(impact_intervals, f_idx)
        viseme = _active_viseme(viseme_intervals, f_idx, singer)
        bob = int(10 * math.sin(step_idx * 0.65)) + round(15 * kick)
        tilt = 3.5 * math.sin(step_idx * 0.42 + shot_idx) + 4.0 * snare
        cx, torso_y = w // 2, 920 + bob

        # Sombra e tronco trapézio em papel/nanquim
        torso_pts = [(cx - 145, torso_y), (cx + 145, torso_y), (cx + 178, torso_y + 390), (cx - 178, torso_y + 390)]
        shadow_pts = [(px + 10, py + 12) for px, py in torso_pts]
        dr.polygon(shadow_pts, fill=(202, 186, 158))
        dr.polygon(torso_pts, fill=(52, 44, 40), outline=ink)
        # Gravata/gola de papel creme
        dr.polygon([(cx - 42, torso_y), (cx + 42, torso_y), (cx, torso_y + 110)], fill=(248, 241, 226), outline=ink)

        # Braços FK de 2 segmentos com bailarinas de latão
        speaking_word = next((it for it in aligned_words if it["start"] <= t <= it["end"]), None)
        energy_boost = 0.42 if speaking_word or viseme in _PAPER_VISEME_RADII else 0.12
        la1 = math.radians(122 + 18 * math.sin(step_idx * 0.55) * (1 + energy_boost))
        la2 = math.radians(-58 - 24 * abs(math.cos(step_idx * 0.55)) - 17 * snare)
        ra1 = math.radians(58 - 22 * math.cos(step_idx * 0.60) * (1 + energy_boost))
        ra2 = math.radians(54 + 26 * abs(math.sin(step_idx * 0.60)) + 22 * strings)
        _draw_fk_limb(dr, cx - 142, torso_y + 26, la1, la2)
        _draw_fk_limb(dr, cx + 142, torso_y + 26, ra1, ra2)

        # Aba de pescoço em papel + Cabeça rotacionada + pino de latão
        dr.rectangle((cx - 24, torso_y - 38, cx + 24, torso_y + 6), fill=(248, 241, 226), outline=ink, width=4)
        rot_head = head_sepia.rotate(tilt, resample=Image.Resampling.BICUBIC, expand=False)
        hx0 = cx - rot_head.width // 2
        hy0 = torso_y - int(rot_head.height * 0.78)
        canvas.paste(rot_head, (hx0, hy0), rot_head)
        dr.ellipse((cx - 10, torso_y - 10, cx + 10, torso_y + 10), fill=brass, outline=brass_rim, width=3)

        # Boca 12Hz sincronizada às vogais sobre a coordenada facial detectada
        mx = int(hx0 + rot_head.width * float(head_meta.get("mouth_x_norm", 0.5)))
        my = int(hy0 + rot_head.height * float(head_meta.get("mouth_y_norm", 0.69)))
        if viseme is not None:
            mouth_width = min(56.0, rot_head.width * float(head_meta.get("mouth_width_norm", 0.2)))
            _draw_paper_viseme(canvas, dr, mx, my, mouth_width, viseme, ink)
        elif speaking_word is not None and step_idx % 2 == 0:
            m_kind = speaking_word["mouth"]
            mw_r = 26 if m_kind != "OH" else 18
            mh_r = 20 if m_kind in ("AH", "OH") else 11
            dr.ellipse((mx - mw_r, my - mh_r, mx + mw_r, my + mh_r), fill=ink, outline=(248, 241, 226), width=4)
            dr.chord((mx - mw_r + 6, my + 2, mx + mw_r - 6, my + mh_r - 2), 0, 180, fill=(178, 58, 48))
        else:
            dr.arc((mx - 22, my - 8, mx + 22, my + 10), start=10, end=170, fill=ink, width=5)

        # Acabamento retrô Cb/Cr 2px + grão ANTES da legenda (mesma regra de `desenho_tinta_retro`)
        finished_np = _retro_finish_cbcr(np.asarray(canvas, dtype=np.uint8), f_idx)
        fin_im = Image.fromarray(finished_np, mode="RGB")
        fin_dr = ImageDraw.Draw(fin_im)

        # Legenda amarela nítida `#FFE21A` pós-grade
        if caption_intervals is None:
            cur_w = speaking_word
            if cur_w is None and aligned_words:
                prevs = [it for it in aligned_words if it["start"] <= t]
                cur_w = prevs[-1] if prevs else aligned_words[0]
            if cur_w is not None:
                line_str = " ".join(it["word"] for it in aligned_words if it["line"] == cur_w["line"]).upper()[:34]
                bbox = fin_dr.textbbox((0, 0), line_str, font=font_cap)
                tw_l = bbox[2] - bbox[0]
                tx0 = (w - tw_l) // 2
                fin_dr.rounded_rectangle((tx0 - 28, 1510, tx0 + tw_l + 28, 1606), radius=12, fill=(24, 18, 15))
                fin_dr.text((tx0, 1528), line_str, fill=(255, 226, 26), font=font_cap)
        else:
            caption = _edited_caption_at(caption_intervals, f_idx)
            if caption:
                _draw_edited_caption(fin_dr, caption, font_cap, w, 1528, (255, 226, 26), (24, 18, 15))

        enc.stdin.write(np.asarray(fin_im, dtype=np.uint8).tobytes())

    enc.stdin.close()
    enc.wait()
    if tmp_head.exists():
        tmp_head.unlink()
    _mux_audio_or_groove(tmp_vid, output_mp4, audio_path, duration)
    return output_mp4


# ============================================================================
# 5. MODO FOTO REAL INTEIRA EM CAMADAS PAPERCRAFT 2.5D (SEM TROCAR O CORPO!)
# ============================================================================
def render_foto_real_papercraft(
    *,
    photo_path: Path,
    output_mp4: Path,
    audio_path: Path | None,
    duration: float,
    title: str,
    lyrics: list[str],
    breakdown_path: Path | None = None,
    timeline: dict[str, Any] | None = None,
) -> Path:
    """
    Transforma a IMAGEM REAL INTEIRA (pessoa(s) com a própria roupa + cenário real da foto)
    em um Diorama Papercraft 2.5D animado em 12fps (em 2):
      - Camada de fundo da foto estilizada em papel Canson com paralaxe;
      - Pessoa(s) inteira(s) recortada(s) via RVM Neural com borda Canson `#faf4e8` e sombra física;
      - Lip-Sync fonético desenhado sobre a posição real dos lábios da foto (sem colar cabeça em boneco!).
    """
    w, h, fps = 1080, 1920, 24
    total_frames = max(24, int(round(duration * fps)))
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    cuts = _read_cut_times(breakdown_path, duration)
    caption_intervals = _caption_intervals(timeline, fps)
    viseme_intervals, impact_intervals = _performance_intervals(timeline, fps)
    aligned_words = align_phonetic_lipsync(audio_path, lyrics, duration) if viseme_intervals is None else []

    layers = extract_full_photo_papercraft_layers(photo_path, output_mp4.parent, target_w=w, target_h=h)
    bg_pil = Image.open(layers["bg_path"]).convert("RGB")
    fg_pil = Image.open(layers["fg_path"]).convert("RGBA") if layers["fg_path"] else None
    mouth_xy = layers["mouth_xy"]
    mouth_w = float(layers["mouth_w"] or 52.0)
    mapping = (timeline or {}).get("mapa_personagens")
    mapped_mouths = _mapped_face_mouths(layers.get("faces", []), mapping) if mapping is not None else None

    font_title = _load_font(42, bold=True)
    font_cap = _load_font(48, bold=True)

    tmp_vid = output_mp4.with_name(f"{output_mp4.stem}_raw_fotoreal.mp4")
    enc = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(tmp_vid),
        ],
        stdin=subprocess.PIPE,
    )
    assert enc.stdin is not None

    for f_idx in range(total_frames):
        step12 = f_idx // 2
        t = (step12 * 2) / fps
        shot_idx = sum(1 for c in cuts if c <= t) - 1

        # Enquadramento alternado conforme os planos do vídeo clonado (Geral vs Médio Suave)
        is_close = (shot_idx % 2 == 1)
        kick, snare, strings = _active_impacts(impact_intervals, f_idx)
        cam_zoom = (1.12 if is_close else 1.02) + 0.05 * kick + 0.03 * snare + 0.015 * strings
        bob_y = int(round(8.0 * math.sin(step12 * 0.65) + 14 * kick))
        sway_x = int(round(6.0 * math.cos(step12 * 0.45) + 13 * strings))

        # Fundo com paralaxe mais lenta (0.4x)
        frame_im = bg_pil.copy()
        if fg_pil is not None:
            fg_shifted = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            fg_shifted.paste(fg_pil, (sway_x, bob_y))
            frame_im.paste(fg_shifted, (0, 0), fg_shifted)

        dr = ImageDraw.Draw(frame_im)
        speaking_word = next((it for it in aligned_words if it["start"] <= t <= it["end"]), None)

        # Boca de papel Canson sincronizada exatamente sobre os lábios reais da pessoa na foto!
        viseme = _active_viseme(viseme_intervals, f_idx)
        if mapped_mouths is not None and viseme_intervals is not None:
            for singer, (xy, width) in mapped_mouths.items():
                mx = round(xy[0] + (sway_x if fg_pil is not None else 0))
                my = round(xy[1] + (bob_y if fg_pil is not None else 0))
                _draw_paper_viseme(frame_im, dr, mx, my, width, _active_viseme(viseme_intervals, f_idx, singer) or "X", (109, 38, 39))
        elif mouth_xy is not None and viseme is not None:
            mx = round(mouth_xy[0] + (sway_x if fg_pil is not None else 0))
            my = round(mouth_xy[1] + (bob_y if fg_pil is not None else 0))
            _draw_paper_viseme(frame_im, dr, mx, my, mouth_w, viseme, (109, 38, 39))
        elif mouth_xy is not None and speaking_word is not None and step12 % 2 == 0:
            mx = int(round(mouth_xy[0] + sway_x))
            my = int(round(mouth_xy[1] + bob_y))
            rx = max(12, int(round(mouth_w * (0.34 if speaking_word["mouth"] == "OH" else 0.46))))
            ry = max(9, int(round(mouth_w * (0.34 if speaking_word["mouth"] in ("AH", "OH") else 0.20))))
            dr.ellipse((mx - rx - 4, my - ry - 4, mx + rx + 4, my + ry + 4), fill=(250, 244, 232), outline=(35, 29, 25), width=3)
            dr.ellipse((mx - rx, my - ry, mx + rx, my + ry), fill=(122, 24, 24))
            dr.rectangle((mx - int(rx * 0.65), my - ry + 2, mx + int(rx * 0.65), my - ry + max(4, ry // 2)), fill=(252, 250, 245))

        # Aplica zoom de câmera por plano clonado ANTES dos cartões de título/legenda
        if cam_zoom > 1.005:
            cw_z, ch_z = int(w / cam_zoom), int(h / cam_zoom)
            cx_f = int(mouth_xy[0]) if mouth_xy else (w // 2)
            cy_f = int(mouth_xy[1]) if mouth_xy else int(h * 0.42)
            x0_z = int(np.clip(cx_f - cw_z // 2, 0, w - cw_z))
            y0_z = int(np.clip(cy_f - int(ch_z * 0.42), 0, h - ch_z))
            frame_im = frame_im.crop((x0_z, y0_z, x0_z + cw_z, y0_z + ch_z)).resize((w, h), Image.Resampling.BILINEAR)
            dr = ImageDraw.Draw(frame_im)

        # Cartão artesanal de título no topo (primeiros 2.8s)
        if t < 2.8 and title:
            dr.rounded_rectangle((140, 72, w - 140, 158), radius=8, fill=(245, 238, 224), outline=(35, 29, 25), width=4)
            dr.text((176, 92), title[:28], fill=(28, 25, 23), font=font_title)

        # Cartão de legenda em papel Canson na área inferior segura (sem cobrir rosto!)
        if caption_intervals is None:
            cur_w = speaking_word
            if cur_w is None and aligned_words:
                past = [it for it in aligned_words if it["start"] <= t]
                cur_w = past[-1] if past else aligned_words[0]
            if cur_w is not None:
                line_txt = " ".join(it["word"] for it in aligned_words if it["line"] == cur_w["line"])[:36]
                bbox = dr.textbbox((0, 0), line_txt, font=font_cap)
                tw_c = bbox[2] - bbox[0]
                tx0 = max(64, (w - tw_c) // 2)
                dr.rounded_rectangle((tx0 - 28, 1540, min(w - 36, tx0 + tw_c + 28), 1636), radius=10, fill=(248, 243, 232), outline=(35, 29, 25), width=4)
                dr.text((tx0, 1560), line_txt, fill=(28, 25, 23), font=font_cap)
        else:
            caption = _edited_caption_at(caption_intervals, f_idx)
            if caption:
                _draw_edited_caption(dr, caption, font_cap, w, 1560, (28, 25, 23), (248, 243, 232), (35, 29, 25))

        enc.stdin.write(np.asarray(frame_im, dtype=np.uint8).tobytes())

    enc.stdin.close()
    enc.wait()
    for k in ("bg_path", "fg_path", "styled_full_path"):
        p_tmp = layers.get(k)
        if p_tmp and Path(p_tmp).exists():
            Path(p_tmp).unlink()
    _mux_audio_or_groove(tmp_vid, output_mp4, audio_path, duration)
    return output_mp4


def _mux_audio_or_groove(raw_mp4: Path, final_mp4: Path, audio_path: Path | None, duration: float) -> None:
    if audio_path and audio_path.is_file():
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(raw_mp4),
                "-i",
                str(audio_path),
                "-t",
                str(duration),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                str(final_mp4),
            ],
            check=False,
        )
    if not final_mp4.is_file() or final_mp4.stat().st_size < 1000:
        # Caso não haja áudio selecionado, adiciona trilha silenciosa limpa (respeita proibição de SFX senoidal!)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-i",
                str(raw_mp4),
                "-f",
                "lavfi",
                "-t",
                str(duration),
                "-i",
                "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-shortest",
                str(final_mp4),
            ],
            check=True,
        )
    if raw_mp4.exists():
        raw_mp4.unlink()
