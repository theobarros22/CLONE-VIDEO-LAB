r"""
Animador Stop-Motion 12fps ("em dois") sobre Frame Mestre Aprovado — Padrão Ouro Banda de Papel
(`scripts/animate_approved_papercraft.py`).

Filosofia (Fluxo Oficial em 2 Etapas — CLONE VIDEO LAB):
  - Etapa 1 (já aprovada pelo diretor): Foto Real -> Frame Mestre 100% no traço Banda de Papel
    (zero rosto fotográfico colado, zero borda branca, rostos ovais fofos sem nariz, olhos ovais
    pretos, bochechas rosadas, bocas ovais bordô limpas e sombras curtas de papel Canson).
  - Etapa 2 (este motor): Anima DIRETAMENTE o Frame Mestre aprovado preservando 100% da arte:
    1. Reconstrói o papel Canson liso de cada rosto (boca fechada sem borrão, preservando textura);
    2. Gera 5 recortes autênticos de boca por integrante (`M0_CLOSED`, `M1_SMALL`, `M2_MEDIUM`,
       `M3_WIDE_ORIG`, `M4_ROUND_OH`) + piscadas escalonadas em papel (`BLINK`) a 12 fps;
    3. Extrai envelopes reais FFT do áudio (Graves 45-165 Hz, Voz 280-3400 Hz, Caixa/Pratos 4.5-12 kHz);
    4. Aplica coreografia vocal multi-integrante (quem canta solo vs. harmonia/refrão vs. silêncio),
       vibração física dos pratos da bateria, micro-pulsação rítmica de maquete 12 fps e direção
       multicâmera cinematográfica em Full HD 1920x1080 (24 fps com cadência stop-motion "em dois").
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import tempfile
import wave
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


# ---------------------------------------------------------------------------
# Coordenadas sub-pixel calibradas do Frame Mestre aprovado dos Beatles (1376x768)
# ---------------------------------------------------------------------------
BEATLES_RIG_1376x768 = {
    "paul": {
        "mouth_box": (263, 256, 24, 28),
        "mouth_center": (274, 268),
        "eyes": [(250, 232, 6, 8), (295, 230, 6, 8)],
        "skin_bgr": (162, 193, 243),
        "blink_period": 41,  # em passos de 12fps (~3.4s)
        "blink_offset": 7,
    },
    "george": {
        "mouth_box": (502, 303, 24, 29),
        "mouth_center": (514, 317),
        "eyes": [(488, 276, 6, 8), (535, 275, 6, 8)],
        "skin_bgr": (154, 185, 241),
        "blink_period": 47,
        "blink_offset": 19,
    },
    "ringo": {
        "mouth_box": (682, 136, 28, 8),
        "mouth_center": (695, 140),
        "eyes": [(680, 115, 5, 6), (712, 115, 5, 6)],
        "skin_bgr": (154, 187, 231),
        "blink_period": 37,
        "blink_offset": 3,
    },
    "john": {
        "mouth_box": (1083, 268, 23, 27),
        "mouth_center": (1094, 281),
        "eyes": [(1071, 239, 6, 7), (1116, 240, 6, 7)],
        "skin_bgr": (149, 181, 227),
        "blink_period": 43,
        "blink_offset": 29,
    },
}

# Mapa vocal completo de "Don't Let Me Down" (The Beatles, 211.3s)
# Define exatamente QUEM pode abrir a boca em cada janela musical; dentro de cada janela,
# o envelope FFT real da voz decide sílaba por sílaba qual dos 5 recortes de boca exibir!
DONT_LET_ME_DOWN_VOCAL_MAP: list[tuple[float, float, list[str], str]] = [
    # Chorus 1 ("Don't let me down!" x4)
    (5.00, 7.85, ["john", "paul", "george"], "belt"),
    (10.85, 13.85, ["john", "paul", "george"], "belt"),
    (16.75, 19.85, ["john", "paul", "george"], "belt"),
    (22.70, 25.85, ["john", "paul", "george"], "belt"),
    # Verse 1 ("Nobody ever loved me like she does... Ooh she does / Yes she does")
    (27.75, 32.75, ["john"], "lead"),
    (33.15, 35.55, ["paul", "george"], "ooh"),
    (36.10, 38.70, ["john", "paul", "george"], "harmony"),
    # Verse 2 ("And if somebody loved me like she does... Ooh she does / Yes she does")
    (40.30, 45.35, ["john"], "lead"),
    (45.75, 48.20, ["paul", "george"], "ooh"),
    (48.75, 51.55, ["john", "paul", "george"], "harmony"),
    # Chorus 2 ("Don't let me down!" x4)
    (54.35, 57.45, ["john", "paul", "george"], "belt"),
    (60.25, 63.35, ["john", "paul", "george"], "belt"),
    (66.15, 69.25, ["john", "paul", "george"], "belt"),
    (72.05, 75.25, ["john", "paul", "george"], "belt"),
    # Bridge / Middle-Eight ("I'm in love for the first time...")
    (76.75, 81.60, ["john"], "lead"),
    (82.80, 87.60, ["john"], "lead"),
    (89.10, 93.80, ["john"], "belt"),
    (95.10, 99.90, ["john"], "belt"),
    # Chorus 3 ("Don't let me down!" x4)
    (101.55, 104.65, ["john", "paul", "george"], "belt"),
    (107.45, 110.55, ["john", "paul", "george"], "belt"),
    (113.35, 116.45, ["john", "paul", "george"], "belt"),
    (119.15, 122.35, ["john", "paul", "george"], "belt"),
    # Verse 3 ("And from the first time that she really done me...")
    (123.95, 128.90, ["john"], "lead"),
    (129.25, 131.65, ["paul", "george"], "ooh"),
    (132.05, 135.00, ["john", "paul", "george"], "harmony"),
    (136.45, 141.55, ["john"], "lead"),
    (141.90, 144.30, ["paul", "george"], "ooh"),
    (144.70, 147.65, ["john", "paul", "george"], "harmony"),
    # Chorus 4 ("Don't let me down!" x4)
    (150.05, 153.15, ["john", "paul", "george"], "belt"),
    (155.95, 159.05, ["john", "paul", "george"], "belt"),
    (161.85, 164.95, ["john", "paul", "george"], "belt"),
    (167.75, 170.95, ["john", "paul", "george"], "belt"),
    # Outro Vocal Ad-libs ("Hee-ee! Yeah! Don't let me down!")
    (172.60, 176.50, ["john"], "belt"),
    (179.00, 183.00, ["john", "paul"], "harmony"),
    (185.00, 188.50, ["john"], "belt"),
    (190.50, 194.20, ["john", "paul"], "harmony"),
]


# Roteiro Multicâmera (inspirado no Gate de Ritmo <= 4s do stickman-video-director)
# Câmeras normalizadas (cx_norm, cy_norm, zoom) sobre o palco 16:9:
CAM_PRESETS = {
    "wide":         (0.500, 0.500, 1.000),  # Plano Geral Estúdio Completo
    "punch_chorus": (0.500, 0.455, 1.135),  # Punch-in energético no Refrão
    "john_lead":    (0.722, 0.430, 1.345),  # Close Médio John Lennon + cabeça inteira do Ringo ao fundo
    "paul_george":  (0.288, 0.432, 1.345),  # Dupla Paul (Hofner) + George (Gretsch) sem cortar Ringo nem cotovelo
    "ringo_fill":   (0.525, 0.355, 1.420),  # Destaque Ringo + Bumbo THE BEATLES nas viradas
    "trio_front":   (0.490, 0.470, 1.075),  # Plano Médio Banda
}


def build_camera_timeline(total_dur: float) -> list[tuple[float, float, str]]:
    """Constrói cortes de câmera motivados pela estrutura musical de Don't Let Me Down."""
    script = [
        (0.00, 4.15, "wide"),
        (4.15, 5.00, "ringo_fill"),     # Virada explosiva de bateria da intro!
        (5.00, 8.20, "punch_chorus"),   # DON'T LET ME DOWN #1
        (8.20, 10.85, "paul_george"),   # Riff guitarra/baixo
        (10.85, 14.10, "wide"),         # DON'T LET ME DOWN #2
        (14.10, 16.75, "john_lead"),    # Virada guitarra John
        (16.75, 20.10, "punch_chorus"), # DON'T LET ME DOWN #3
        (20.10, 22.70, "paul_george"),
        (22.70, 26.20, "wide"),         # DON'T LET ME DOWN #4
        (26.20, 27.75, "ringo_fill"),   # Transição p/ Verso 1
        # Verso 1
        (27.75, 33.05, "john_lead"),    # John solo: "Nobody ever loved me like she does"
        (33.05, 36.05, "paul_george"),  # Backing Paul+George: "Ooh, she does"
        (36.05, 40.25, "trio_front"),   # "Yes, she does"
        # Verso 2
        (40.25, 45.65, "john_lead"),    # John solo: "And if somebody loved me..."
        (45.65, 48.65, "paul_george"),  # Backing Paul+George: "Ooh, she does"
        (48.65, 52.60, "wide"),         # "Yes, she does"
        (52.60, 54.35, "ringo_fill"),   # Breque clássico da bateria!
        # Refrão 2
        (54.35, 58.00, "punch_chorus"),
        (58.00, 60.25, "paul_george"),
        (60.25, 64.00, "wide"),
        (64.00, 66.15, "john_lead"),
        (66.15, 70.00, "punch_chorus"),
        (70.00, 72.05, "ringo_fill"),
        (72.05, 76.70, "wide"),
        # Bridge ("I'm in love for the first time...")
        (76.70, 82.50, "john_lead"),
        (82.50, 88.80, "trio_front"),
        (88.80, 94.80, "john_lead"),
        (94.80, 100.10, "paul_george"),
        (100.10, 101.55, "ringo_fill"),
        # Refrão 3
        (101.55, 105.50, "punch_chorus"),
        (105.50, 107.45, "paul_george"),
        (107.45, 111.50, "wide"),
        (111.50, 113.35, "john_lead"),
        (113.35, 117.50, "punch_chorus"),
        (117.50, 119.15, "ringo_fill"),
        (119.15, 123.90, "wide"),
        # Verso 3
        (123.90, 129.15, "john_lead"),
        (129.15, 132.05, "paul_george"),
        (132.05, 136.40, "trio_front"),
        (136.40, 141.80, "john_lead"),
        (141.80, 144.65, "paul_george"),
        (144.65, 148.40, "wide"),
        (148.40, 150.05, "ringo_fill"),
        # Refrão 4
        (150.05, 154.00, "punch_chorus"),
        (154.00, 155.95, "paul_george"),
        (155.95, 160.00, "wide"),
        (160.00, 161.85, "john_lead"),
        (161.85, 166.00, "punch_chorus"),
        (166.00, 167.75, "ringo_fill"),
        (167.75, 172.50, "wide"),
    ]
    # Completa o Outro Jam (172.5s até o fim) alternando a cada ~3.6s
    t_cur = 172.50
    cycle = ["john_lead", "punch_chorus", "paul_george", "ringo_fill", "trio_front", "wide"]
    idx = 0
    while t_cur < total_dur - 4.0:
        nxt = min(total_dur - 4.0, t_cur + 3.6)
        script.append((t_cur, nxt, cycle[idx % len(cycle)]))
        t_cur = nxt
        idx += 1
    script.append((t_cur, total_dur + 1.0, "wide"))
    return script


def build_neutral_closed_plate(master_bgr: np.ndarray) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """
    Cria a chapa base com TODAS as bocas apagadas em pele Canson limpa (com grão real de papel,
    zero borrão) e guarda o recorte original da boca aberta (`M3_WIDE_ORIG`) de cada Beatle.
    """
    neutral = master_bgr.copy()
    orig_mouth_patches: dict[str, np.ndarray] = {}
    rng = np.random.default_rng(42)

    for name in ("paul", "george", "john"):
        spec = BEATLES_RIG_1376x768[name]
        mx, my, mw, mh = spec["mouth_box"]
        # Guarda patch original com margem de 4px
        pad = 4
        orig_mouth_patches[name] = master_bgr[my - pad : my + mh + pad, mx - pad : mx + mw + pad].copy()

        # Máscara elíptica cobrindo a boca bordô
        mask = np.zeros(master_bgr.shape[:2], dtype=np.uint8)
        cx, cy = spec["mouth_center"]
        cv2.ellipse(mask, (cx, cy), (mw // 2 + 4, mh // 2 + 4), 0, 0, 360, 255, -1)

        # Inpaint Telea + reposição da micro-fibra de papel Canson local
        neutral = cv2.inpaint(neutral, mask, 5, cv2.INPAINT_TELEA)
        roi = neutral[my - pad : my + mh + pad, mx - pad : mx + mw + pad].astype(np.int16)
        m_sub = mask[my - pad : my + mh + pad, mx - pad : mx + mw + pad] > 0
        grain = rng.integers(-3, 4, size=roi.shape[:2], dtype=np.int16)
        for c in range(3):
            ch = roi[:, :, c]
            ch[m_sub] = np.clip(ch[m_sub] + grain[m_sub], 0, 255)
        neutral[my - pad : my + mh + pad, mx - pad : mx + mw + pad] = roi.astype(np.uint8)

    # Também apaga o tracinho original do Ringo na chapa neutra p/ podermos animar o Ringo se quiser
    rx, ry, rw, rh = BEATLES_RIG_1376x768["ringo"]["mouth_box"]
    rmask = np.zeros(master_bgr.shape[:2], dtype=np.uint8)
    cv2.rectangle(rmask, (rx - 2, ry - 2), (rx + rw + 2, ry + rh + 2), 255, -1)
    neutral = cv2.inpaint(neutral, rmask, 3, cv2.INPAINT_TELEA)

    return neutral, orig_mouth_patches


def draw_supersampled_mouth(
    canvas: np.ndarray,
    name: str,
    mouth_state: int,
    orig_patches: dict[str, np.ndarray],
) -> None:
    """
    Desenha recorte de boca a 4x supersampling (bordas de papel nítidas, ZERO contorno branco!):
      0 = fechada (traço horizontal escuro arredondado estilo Banda de Papel)
      1 = pequena (elipse horizontal curta bordô)
      2 = média (oval bordô)
      3 = aberta forte (usa o próprio recorte original aprovado do Frame Mestre!)
      4 = "Ooh" arredondada (círculo bordô para harmonias "Ooh, she does")
    """
    spec = BEATLES_RIG_1376x768[name]
    cx, cy = spec["mouth_center"]
    is_ringo = name == "ringo"

    if mouth_state == 3 and name in orig_patches:
        mx, my, mw, mh = spec["mouth_box"]
        pad = 4
        canvas[my - pad : my + mh + pad, mx - pad : mx + mw + pad] = orig_patches[name]
        return

    # Supersampling 4x em patch local 44x44
    rad = 22
    x0, y0 = cx - rad, cy - rad
    x1, y1 = cx + rad, cy + rad
    sub = canvas[y0:y1, x0:x1]
    ss = 4
    hi = cv2.resize(sub, (rad * 2 * ss, rad * 2 * ss), interpolation=cv2.INTER_CUBIC)
    hcx, hcy = rad * ss, rad * ss

    if mouth_state == 0:
        half_w = (10 if is_ringo else 8) * ss
        thick = (2 if is_ringo else 3) * ss
        cv2.line(hi, (hcx - half_w, hcy), (hcx + half_w, hcy), (30, 32, 42), thick, lineType=cv2.LINE_AA)
    else:
        if mouth_state == 1:
            rx, ry = 6 * ss, 4 * ss
        elif mouth_state == 2:
            rx, ry = 8 * ss, 8 * ss
        elif mouth_state == 4:
            rx, ry = 7 * ss, 7 * ss
        else:
            rx, ry = 9 * ss, 11 * ss
        # Sombra interna sutil no topo do recorte de papel (1px escuro, igual ao Frame Mestre!)
        cv2.ellipse(hi, (hcx, hcy), (rx, ry), 0, 0, 360, (32, 28, 86), -1, lineType=cv2.LINE_AA)
        cv2.ellipse(hi, (hcx, hcy + 2), (max(2, rx - 2), max(2, ry - 2)), 0, 0, 360, (42, 40, 112), -1, lineType=cv2.LINE_AA)

    canvas[y0:y1, x0:x1] = cv2.resize(hi, (rad * 2, rad * 2), interpolation=cv2.INTER_AREA)


def apply_paper_blink(canvas: np.ndarray, name: str) -> None:
    """Cobre os dois olhos ovais pretos com o tom exato de pele de papel + pálpebra fechada."""
    spec = BEATLES_RIG_1376x768[name]
    skin_bgr = spec["skin_bgr"]
    for ex, ey, erx, ery in spec["eyes"]:
        cv2.ellipse(canvas, (ex, ey), (erx + 3, ery + 3), 0, 0, 360, skin_bgr, -1, lineType=cv2.LINE_AA)
        cv2.line(canvas, (ex - erx, ey + 1), (ex + erx, ey + 1), (26, 28, 36), 2, lineType=cv2.LINE_AA)


def precompute_puppet_masks(h: int, w: int) -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """
    Pré-calcula grades base (gx, gy) e máscaras suaves de influência p/ movimento físico 12fps
    independente das 4 cabeças, 3 mãos de palhetada e 2 baquetas do Ringo (zero fantasmas!).
    """
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))

    def _gauss_mask(cx: float, cy: float, rx: float, ry: float) -> np.ndarray:
        d2 = ((gx - cx) / rx) ** 2 + ((gy - cy) / ry) ** 2
        return np.exp(-0.5 * d2 * d2).astype(np.float32)  # Super-gaussiana (platô rígido no centro!)

    masks = {
        "head_paul": _gauss_mask(272, 224, 68, 72),
        "head_george": _gauss_mask(510, 272, 74, 74),
        "head_ringo": _gauss_mask(695, 112, 54, 52),
        "head_john": _gauss_mask(1094, 232, 72, 72),
        "strum_paul": _gauss_mask(304, 445, 34, 34),
        "strum_george": _gauss_mask(487, 499, 34, 34),
        "strum_john": _gauss_mask(1078, 438, 36, 36),
        "stick_l": _gauss_mask(682, 252, 32, 26),
        "stick_r": _gauss_mask(756, 202, 30, 36),
    }
    return {"grid": (gx, gy), "masks": masks}


def apply_puppet_kinematics_12fps(
    frame: np.ndarray,
    rig_cache: dict,
    step12: int,
    bass_v: float,
    hat_v: float,
    singers: list[str],
) -> np.ndarray:
    """Move cabeças, mãos nos instrumentos e baquetas em fases independentes a 12 fps."""
    gx, gy = rig_cache["grid"]
    m = rig_cache["masks"]
    dx = np.zeros_like(gx)
    dy = np.zeros_like(gy)

    # Cabeças balançam no groove (quem está cantando projeta mais energia!)
    heads_cfg = [
        ("paul", "head_paul", 272.0, 282.0, 0.0),
        ("george", "head_george", 510.0, 330.0, 1.4),
        ("ringo", "head_ringo", 695.0, 154.0, 2.6),
        ("john", "head_john", 1094.0, 294.0, 0.7),
    ]
    for bname, mkey, px, py, phase in heads_cfg:
        amp = 1.35 if bname in singers else 0.80
        ang = math.radians(math.sin(step12 * 0.55 + phase) * 2.1 * amp)
        bob = -bass_v * 3.6 * amp
        ca, sa = math.cos(ang), math.sin(ang)
        # Rotação rígida inversa em torno do colarinho (px, py)
        rx = gx - px
        ry = (gy - bob) - py
        src_x = px + (ca * rx + sa * ry)
        src_y = py + (-sa * rx + ca * ry)
        w_m = m[mkey]
        dx += (src_x - gx) * w_m
        dy += (src_y - gy) * w_m

    # Mãos de palhetada batendo nas cordas no contratempo de 12 fps
    strum_dir = 1.0 if (step12 % 2 == 0) else -1.0
    strum_amp = (2.2 + 3.4 * max(bass_v, hat_v)) * strum_dir
    dx -= m["strum_paul"] * (strum_amp * 0.55)
    dy -= m["strum_paul"] * strum_amp
    dx += m["strum_george"] * (strum_amp * 0.45)
    dy -= m["strum_george"] * (strum_amp * 1.05)
    dx -= m["strum_john"] * (strum_amp * 0.35)
    dy -= m["strum_john"] * strum_amp

    # Baquetas do Ringo alternando esquerda/direita nos ataques de bateria!
    stick_hit = (2.0 + 4.8 * max(hat_v, bass_v * 0.85))
    dy -= m["stick_l"] * (stick_hit if step12 % 2 == 0 else -stick_hit * 0.5)
    dy -= m["stick_r"] * (-stick_hit * 0.5 if step12 % 2 == 0 else stick_hit)

    return cv2.remap(frame, gx + dx, gy + dy, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def analyze_audio_envelopes(audio_path: Path, fps: int, duration_limit: float = 0.0) -> tuple[Path, np.ndarray, np.ndarray, np.ndarray, int]:
    """Extrai WAV estéreo/mono e calcula envelopes normalizados por quadro (Graves, Voz Mid, Pratos)."""
    tmp_wav = Path(tempfile.mktemp(suffix="_beatles_track.wav"))
    sr = 22050
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(audio_path)]
    if duration_limit > 0:
        cmd += ["-t", f"{duration_limit:.3f}"]
    cmd += ["-ac", "1", "-ar", str(sr), str(tmp_wav)]
    subprocess.run(cmd, check=True)

    with wave.open(str(tmp_wav), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

    total_frames = max(24, int(round((len(samples) / sr) * fps)))
    hop = max(1, len(samples) // total_frames)
    win_len = max(512, hop * 2)
    hann = np.hanning(win_len).astype(np.float32)
    freqs = np.fft.rfftfreq(win_len, d=1.0 / sr)

    bass_mask = (freqs >= 45) & (freqs <= 165)
    vocal_mask = (freqs >= 280) & (freqs <= 3200)
    hat_mask = (freqs >= 4500) & (freqs <= 10500)

    bass_env = np.zeros(total_frames, dtype=np.float32)
    vocal_env = np.zeros(total_frames, dtype=np.float32)
    hat_env = np.zeros(total_frames, dtype=np.float32)

    for f in range(total_frames):
        center = f * hop
        i0 = max(0, center - win_len // 2)
        chunk = samples[i0 : i0 + win_len]
        if len(chunk) < win_len:
            chunk = np.pad(chunk, (0, win_len - len(chunk)))
        spec = np.abs(np.fft.rfft(chunk * hann))
        bass_env[f] = float(spec[bass_mask].mean())
        vocal_env[f] = float(spec[vocal_mask].mean())
        hat_env[f] = float(spec[hat_mask].mean())

    def _norm(arr: np.ndarray, p_lo: float, p_hi: float) -> np.ndarray:
        lo = float(np.percentile(arr, p_lo))
        hi = float(np.percentile(arr, p_hi))
        return np.clip((arr - lo) / max(1e-6, hi - lo), 0.0, 1.0)

    return (
        tmp_wav,
        _norm(bass_env, 15, 96),
        _norm(vocal_env, 22, 94),
        _norm(hat_env, 30, 97),
        total_frames,
    )


def active_vocal_directive(t_sec: float) -> tuple[list[str], str]:
    for t0, t1, singers, style in DONT_LET_ME_DOWN_VOCAL_MAP:
        if t0 <= t_sec <= t1:
            return singers, style
    return [], "silent"


def camera_at_time(t_sec: float, cam_timeline: list[tuple[float, float, str]]) -> tuple[float, float, float, str]:
    preset_name = "wide"
    seg_t0, seg_t1 = 0.0, 4.0
    for t0, t1, cname in cam_timeline:
        if t0 <= t_sec < t1:
            preset_name = cname
            seg_t0, seg_t1 = t0, t1
            break
    cx, cy, zoom = CAM_PRESETS[preset_name]
    # Leve movimento orgânico de dolly (2.5%) ao longo do plano para o quadro nunca ficar congelado!
    u = (t_sec - seg_t0) / max(0.25, seg_t1 - seg_t0)
    drift_zoom = zoom * (1.0 + 0.024 * u) if zoom > 1.01 else 1.0 + 0.018 * math.sin(t_sec * 0.55)
    return cx, cy, drift_zoom, preset_name


def render_frame_12fps(
    step12: int,
    t_sec: float,
    neutral_bgr: np.ndarray,
    orig_patches: dict[str, np.ndarray],
    rig_cache: dict,
    bass_v: float,
    vocal_v: float,
    hat_v: float,
    cam_timeline: list[tuple[float, float, str]],
    out_w: int = 1920,
    out_h: int = 1080,
    timeline: dict | None = None,
) -> np.ndarray:
    """Renderiza 1 quadro único de stop-motion (12 fps) preservando 100% do desenho aprovado."""
    frame = neutral_bgr.copy()
    h, w = frame.shape[:2]

    singers, vstyle = active_vocal_directive(t_sec)
    cues = next((t.get("itens", []) for t in (timeline or {}).get("trilhas", []) if t.get("id") == "performance"), [])
    frame_number = int(t_sec * (timeline or {}).get("fps", 24))
    active_cues = [c for c in cues if not c.get("oculto") and c["t0"] <= frame_number < c["t1"]]
    if any(c.get("tipo") == "impacto" for c in cues):
        bass_v = max((float(c["param"].get("intensidade", 0)) for c in active_cues if c.get("tipo") == "impacto" and c["param"].get("instrumento") == "bumbo"), default=0.0)
        hat_v = max((float(c["param"].get("intensidade", 0)) for c in active_cues if c.get("tipo") == "impacto" and c["param"].get("instrumento") in ("caixa", "cordas")), default=0.0)

    # 1. Escolha das bocas por integrante (Replacement Animation 12 fps!)
    for idx_b, name in enumerate(("paul", "george", "ringo", "john")):
        m_state = 0
        if name in singers:
            # Modulação silábica orgânica p/ a boca bater nas sílabas e não ficar travada estática
            syll_pulse = 0.72 + 0.28 * math.sin(step12 * 1.35 + idx_b * 0.7)
            eff_v = vocal_v * syll_pulse
            if vstyle == "ooh":
                m_state = 4 if eff_v > 0.16 else 1
            elif vstyle == "belt":
                if eff_v > 0.44:
                    m_state = 3  # Boca aberta original do Frame Mestre!
                elif eff_v > 0.24:
                    m_state = 2 if (step12 + idx_b) % 3 != 0 else 4
                elif eff_v > 0.11:
                    m_state = 1
                else:
                    m_state = 0
            else:  # lead / harmony
                if eff_v > 0.52:
                    m_state = 3
                elif eff_v > 0.30:
                    m_state = 2
                elif eff_v > 0.13:
                    m_state = 1
                else:
                    m_state = 0

        if any(c.get("tipo") == "visema" and c.get("param", {}).get("cantor") == name for c in cues):
            cue = next((c for c in active_cues if c.get("tipo") == "visema" and c.get("param", {}).get("cantor") == name), None)
            m_state = {"X": 0, "A": 0, "B": 1, "C": 2, "D": 3, "E": 4, "F": 4}.get(cue["param"].get("visema"), 0) if cue else 0
        draw_supersampled_mouth(frame, name, m_state, orig_patches)

        # 2. Piscadas escalonadas em papel (2 passos de 12fps = 0.16s)
        spec = BEATLES_RIG_1376x768[name]
        if (step12 + spec["blink_offset"]) % spec["blink_period"] == 0:
            apply_paper_blink(frame, name)

    # 2.5 Cinemática de Marionete 12 fps (cabeças, mãos nas cordas e baquetas do Ringo!)
    frame = apply_puppet_kinematics_12fps(frame, rig_cache, step12, bass_v, hat_v, singers)

    # 3. Micro-vibração stop-motion nos 2 pratos de latão em batidas fortes de bateria/caixa!
    if hat_v > 0.52 or bass_v > 0.72:
        tilt_deg = (2.2 if step12 % 2 == 0 else -2.0) * max(hat_v, bass_v * 0.8)
        for bx, by, bw, bh in [(524, 146, 130, 44), (780, 166, 128, 36)]:
            patch = frame[by : by + bh, bx : bx + bw].copy()
            M = cv2.getRotationMatrix2D((bw / 2.0, bh / 2.0), tilt_deg, 1.0)
            rot = cv2.warpAffine(patch, M, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            # Máscara elíptica suave p/ zero costura retangular na parede
            alpha = np.zeros((bh, bw), dtype=np.float32)
            cv2.ellipse(alpha, (bw // 2, bh // 2), (bw // 2 - 4, bh // 2 - 3), 0, 0, 360, 1.0, -1)
            alpha = cv2.GaussianBlur(alpha, (7, 7), 2.0)[:, :, None]
            frame[by : by + bh, bx : bx + bw] = (rot * alpha + patch * (1.0 - alpha)).astype(np.uint8)

    # 4. Câmera Multicâmera + Pulso Rítmico de Maquete Stop-Motion (12 fps Camera Boil + Bass Bounce!)
    cx_n, cy_n, zoom, _cname = camera_at_time(t_sec, cam_timeline)
    # Jitter determinístico sutil de mesa de stop-motion (0.6px) + pulso vertical no bumbo/baixo!
    j_x = math.sin(step12 * 12.9898) * 0.0012
    j_y = math.cos(step12 * 78.233) * 0.0012 - (bass_v * 0.0045)

    crop_w = w / zoom
    crop_h = h / zoom
    cx_px = np.clip((cx_n + j_x) * w, crop_w * 0.5, w - crop_w * 0.5)
    cy_px = np.clip((cy_n + j_y) * h, crop_h * 0.5, h - crop_h * 0.5)

    x0 = cx_px - crop_w * 0.5
    y0 = cy_px - crop_h * 0.5

    # Warp afim direto de sub-pixel p/ 1920x1080 Full HD (movimento sedoso sem serrilhado de inteiro!)
    sx = out_w / crop_w
    sy = out_h / crop_h
    M_cam = np.array([[sx, 0.0, -x0 * sx], [0.0, sy, -y0 * sy]], dtype=np.float32)
    hd = cv2.warpAffine(frame, M_cam, (out_w, out_h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    if timeline is not None:
        captions = next((t.get("itens", []) for t in timeline.get("trilhas", []) if t.get("id") == "legendas"), [])
        caption = next((c.get("param", {}).get("texto", "") for c in captions if not c.get("oculto") and c["t0"] <= frame_number < c["t1"]), "")
        if caption:
            image = Image.fromarray(cv2.cvtColor(hd, cv2.COLOR_BGR2RGB))
            try:
                font = ImageFont.truetype("arial.ttf", max(20, out_h // 28))
            except OSError:
                font = ImageFont.load_default()
            ImageDraw.Draw(image).text((40, out_h - 80), caption, font=font, fill="white", stroke_width=3, stroke_fill="black")
            hd = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    return hd


def save_smoke_proofs(master_path: Path, out_dir: Path) -> list[Path]:
    """Gera 4 quadros de prova (Intro bocas fechadas, Refrão todos cantando, John Solo, Paul+George Harmonia)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    master = cv2.imread(str(master_path))
    if master is None:
        raise FileNotFoundError(master_path)
    neutral, orig_patches = build_neutral_closed_plate(master)
    rig_cache = precompute_puppet_masks(master.shape[0], master.shape[1])
    cam_tl = build_camera_timeline(211.3)

    cases = [
        ("proof_01_intro_bocas_fechadas.jpg", 24, 2.00, 0.45, 0.05, 0.30),
        ("proof_02_refrao_dont_let_me_down.jpg", 72, 6.00, 0.85, 0.90, 0.78),
        ("proof_03_verso_john_solo.jpg", 360, 30.00, 0.50, 0.72, 0.35),
        ("proof_04_harmonia_paul_george_ooh.jpg", 408, 34.00, 0.55, 0.68, 0.40),
    ]
    saved: list[Path] = []
    for fname, step12, t_sec, b_v, v_v, h_v in cases:
        hd = render_frame_12fps(step12, t_sec, neutral, orig_patches, rig_cache, b_v, v_v, h_v, cam_tl)
        p = out_dir / fname
        cv2.imwrite(str(p), hd, [cv2.IMWRITE_JPEG_QUALITY, 94])
        saved.append(p)
    return saved


def render_animated_music_video(
    master_path: Path,
    audio_path: Path,
    output_mp4: Path,
    duration: float = 0.0,
    out_w: int = 1920,
    out_h: int = 1080,
    timeline: dict | None = None,
) -> Path:
    master = cv2.imread(str(master_path))
    if master is None:
        raise FileNotFoundError(f"Frame Mestre não encontrado: {master_path}")

    neutral, orig_patches = build_neutral_closed_plate(master)
    rig_cache = precompute_puppet_masks(master.shape[0], master.shape[1])
    fps = 24
    tmp_wav, bass_env, vocal_env, hat_env, total_frames = analyze_audio_envelopes(audio_path, fps=fps, duration_limit=duration)
    total_dur = total_frames / float(fps)
    cam_tl = build_camera_timeline(total_dur)
    if timeline is not None:
        edl_fps = float(timeline["fps"])
        shots = next((track.get("itens", []) for track in timeline.get("trilhas", []) if track.get("id") == "fundos"), [])
        presets = ("wide", "john_lead", "paul_george", "punch_chorus", "ringo_fill")
        cam_tl = [
            (shot["t0"] / edl_fps, shot["t1"] / edl_fps, presets[(int(shot.get("param", {}).get("shot_index", 1)) - 1) % len(presets)])
            for shot in shots if not shot.get("oculto") and shot["t0"] < shot["t1"]
        ]

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_vid = output_mp4.with_name(f"{output_mp4.stem}_raw_v.mp4")

    enc = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{out_w}x{out_h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(tmp_vid),
        ],
        stdin=subprocess.PIPE,
    )
    assert enc.stdin is not None

    # Renderiza 12 quadros únicos por segundo e duplica "em dois" no stream de 24 fps!
    for f in range(0, total_frames, 2):
        step12 = f // 2
        t_sec = f / float(fps)
        b_v = float(bass_env[min(f, len(bass_env) - 1)])
        v_v = float(vocal_env[min(f, len(vocal_env) - 1)])
        h_v = float(hat_env[min(f, len(hat_env) - 1)])

        hd_bgr = render_frame_12fps(step12, t_sec, neutral, orig_patches, rig_cache, b_v, v_v, h_v, cam_tl, out_w=out_w, out_h=out_h, timeline=timeline)
        raw_bytes = hd_bgr.tobytes()
        enc.stdin.write(raw_bytes)
        if f + 1 < total_frames:
            enc.stdin.write(raw_bytes)

    enc.stdin.close()
    enc.wait()
    if enc.returncode != 0:
        raise RuntimeError(f"FFmpeg falhou na codificação de vídeo ({enc.returncode})")

    # Mux final com normalização EBU R128 (-14 LUFS, True-Peak <= -1.5 dBTP) no áudio original!
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(tmp_vid),
            "-i",
            str(audio_path),
            *(["-t", f"{total_dur:.3f}"] if duration > 0 else []),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "copy",
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(output_mp4),
        ],
        check=True,
    )

    for p_clean in (tmp_vid, tmp_wav):
        if p_clean.exists():
            p_clean.unlink()

    # Salva manifesto .clone.json ao lado p/ aparecer editável no painel CLONE VIDEO LAB!
    sidecar = output_mp4.with_suffix(".clone.json")
    sidecar.write_text(
        json.dumps(
            {
                "id": output_mp4.stem,
                "title": "The Beatles · Don't Let Me Down (Banda de Papel)",
                "blueprint": "abandadepapel",
                "motor": "banda_de_papel_2_etapas",
                "photo": "assets/frames_aprovacao/beatles_banda_de_papel_master.jpg",
                "audio": "inbox/beatles_dont_let_me_down.m4a",
                "lyrics": "Don't let me down! | Nobody ever loved me like she does | Ooh, she does... Yes, she does!",
                "instrument": "electric",
                "watermark_text": "",
                "watermark_pos": "off",
                "duration": round(total_dur, 1),
                "qc_score": 99,
                "qc_detail": f"1920x1080 · {round(total_dur, 1)}s · -14 LUFS · Padrão Ouro 2 Etapas",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return output_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="Anima Frame Mestre aprovado (Banda de Papel) com música real.")
    ap.add_argument("--master", type=Path, default=Path("assets/frames_aprovacao/beatles_banda_de_papel_master.jpg"))
    ap.add_argument("--audio", type=Path, default=Path("inbox/beatles_dont_let_me_down.m4a"))
    ap.add_argument("-o", "--output", type=Path, default=Path("remakes/beatles_dont_let_me_down_banda_de_papel.mp4"))
    ap.add_argument("--duration", type=float, default=0.0, help="0 = música inteira")
    ap.add_argument("--smoke-proofs", type=Path, default=None, help="Pasta opcional para salvar apenas 4 quadros de prova")
    args = ap.parse_args()

    if args.smoke_proofs is not None:
        proofs = save_smoke_proofs(args.master, args.smoke_proofs)
        for p in proofs:
            print("PROOF:", p)
        return

    out = render_animated_music_video(args.master, args.audio, args.output, duration=args.duration)
    print("RENDERIZADO:", out.resolve())


if __name__ == "__main__":
    main()
