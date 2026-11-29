#!/usr/bin/env python3
"""
ANIMAÇÃO VERTICAL 9:16 ESTILO MARIONETE REAL + PAPERMORPH — ANGRA "WUTHERING HEIGHTS" (LIVE 1993)
=================================================================================================
Motor dedicado ao 2º projeto oficial do Padrão Ouro "Banda de Papel" (`1080x1920` nativo, 12 fps "em dois"
dentro de container MP4 24 fps), integrando:

  1. Desmembramento Cirúrgico em Camadas Rígidas (`Cutout FK` — Zero Parallax Elástico):
     - Antebraços + mãos da palhetada de Luis Mariutti (baixo preto), Kiko Loureiro (superstrat branca)
       e Rafael Bittencourt (violão folk loiro) girando rigidamente no PINO DO COTOVELO sobre as cordas
       retas reconstruídas na chapa limpa, com máscara de sombra `cut.js` (`Papermorph`) na junta;
     - Antebraço esquerdo expressivo + mão aberta do Andre Matos recortado em RGBA girando no cotovelo;
     - Antebraço direito + mão + microfone do Andre Matos girando no cotovelo com CABO DE MICROFONE
       DINÂMICO EM CURVA DE BÉZIER (sombra projetada 2px + balanço físico a 12 fps, zero quebra!);
     - 4 botas/tênis dianteiros (bota preta Mariutti, bota rock Andre, bota preta Kiko, tênis branco Rafael)
       girando no PINO DO CALCANHAR (`heel_pivot`), subindo no contratempo e cravando `0°` no bumbo!

  2. Atuação Viva `DozenTwelve/Papermorph` (MIT) + Foreshortening 2.5D sem Rasgar Cabelos Longos:
     - Visemas fonéticos estilo Rhubarb (`X, A, B, C, D, E, F`) c/ linguinha rosa de papel (`#e07a78`) em `C`/`D`;
     - Foreshortening facial 2.5D: nos agudos sopranos de *"Heathcliff, it's me, I'm Cathy!"*, o rosto/olhar do
       Andre Matos inclina para o alto (`-7px` vertical) sem rasgar os cabelos longos sobre a jaqueta Perfecto,
       enquanto Mariutti, Kiko e Rafael fazem *head-nod* rock (`±4.5px`) no pulso da bateria;
     - `eye-look`: os olhos da banda acompanham o Andre nos versos/refrões e viram todos para o Kiko Loureiro
       durante o lendário Solo de Guitarra (`03:16–03:41` / `196s–221s`)!
     - Placa superior pendurada SEMPRE visível no topo (`Wuthering Heights · ANGRA — Angels Cry` + capa oficial
       + 2 pinos de latão `tack` + cartão de letra sincronizado), micro-jitter `pm_jit` (`0.35px`) e `FLICKER`
       analógico de lâmpada a 12 fps.

  3. Coreografia Real de Câmera Aprendida do Vídeo de 1993 (`Rede Mulher`, 40 cortes + câmera flutuante):
     - Deslize suave estilo câmera de estúdio anos 90 na introdução de piano e primeiro verso (`00:00–00:35`),
       seguido de cortes dinâmicos multi-câmera entre plano geral, *push-in* dramático no Andre Matos nos refrões
       e ponte (*"Let me grab your soul away!"*), planos médios de Mariutti/Rafael e *spotlight* fechado no solo
       do Kiko Loureiro (`196.0s–221.12s`).
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


# ---------------------------------------------------------------------------
# 1. GEOMETRIA CIRÚRGICA MEDIDA NO FRAME MESTRE 9:16 APROVADO (1080x1920)
# ---------------------------------------------------------------------------
FACES_ANGRA = {
    "mariutti": {
        "eye_l": (205, 850),
        "eye_r": (253, 850),
        "eye_rx_ry": (6, 9),
        "cheek_l": (190, 868),
        "cheek_r": (268, 868),
        "mouth": (229, 892),
        "patch_box": (176, 832, 282, 908),
        "skin_sample": (229, 826),
        "has_goatee": False,
    },
    "andre": {
        "eye_l": (430, 872),
        "eye_r": (482, 872),
        "eye_rx_ry": (6, 10),
        "cheek_l": (412, 892),
        "cheek_r": (498, 892),
        "mouth": (456, 922),
        "patch_box": (398, 852, 512, 946),
        "skin_sample": (456, 842),
        "has_goatee": False,
    },
    "kiko": {
        "eye_l": (651, 854),
        "eye_r": (698, 854),
        "eye_rx_ry": (6, 9),
        "cheek_l": (635, 872),
        "cheek_r": (713, 872),
        "mouth": (674, 894),
        "patch_box": (622, 836, 725, 920),  # preserva o cavanhaque da ponta do queixo (y>=920) e move a mosquinha junto!
        "skin_sample": (674, 828),
        "has_goatee": True,
    },
    "rafael": {
        "eye_l": (861, 850),
        "eye_r": (908, 850),
        "eye_rx_ry": (6, 9),
        "cheek_l": (845, 868),
        "cheek_r": (923, 868),
        "mouth": (885, 890),
        "patch_box": (832, 832, 936, 906),
        "skin_sample": (885, 824),
        "has_goatee": False,
    },
}

STRUM_ARMS = {
    "mariutti": {
        "elbow_pivot": (92.0, 1028.0),
        "wrist_rest": (142.0, 1084.0),
        "hand_rest": (158.0, 1102.0),
        "hand_radius": (19, 16),
        "sleeve_width": 30,
        "sleeve_bgr": (42, 45, 47),
        "cuff_style": "solid",
        "skin_bgr": (151, 181, 235),
        "bbox": (64, 996, 214, 1154),
    },
    "kiko": {
        "elbow_pivot": (588.0, 1044.0),
        "wrist_rest": (630.0, 1084.0),
        "hand_rest": (646.0, 1099.0),
        "hand_radius": (18, 15),
        "sleeve_width": 27,
        "sleeve_bgr": (113, 102, 96),  # cor exata medida no pixel (600, 1060) da manga jeans do Kiko
        "cuff_style": "denim",
        "skin_bgr": (150, 176, 230),
        "bbox": (556, 1012, 700, 1150),
    },
    "rafael": {
        "elbow_pivot": (784.0, 1042.0),
        "wrist_rest": (824.0, 1084.0),
        "hand_rest": (840.0, 1102.0),
        "hand_radius": (18, 15),
        "sleeve_width": 28,
        "sleeve_bgr": (104, 98, 96),  # cinza quente fosco exato medido em (775, 1060) na manga varsity
        "cuff_style": "varsity",
        "skin_bgr": (144, 170, 218),
        "bbox": (752, 1010, 896, 1154),
    },
}

BOOTS_ANGRA = {
    # Mariutti aponta p/ ESQUERDA -> ângulo NEGATIVO levanta a ponta!
    "mariutti": {"roi": (116, 1384, 98, 68), "heel_global": (196, 1430), "lift_sign": -1.0, "cut_y": 24},
    # Andre, Kiko e Rafael apontam p/ DIREITA -> ângulo POSITIVO levanta a ponta!
    "andre":    {"roi": (542, 1472, 108, 96), "heel_global": (566, 1544), "lift_sign": +1.0, "cut_y": 30},
    "kiko":     {"roi": (698, 1388, 96, 66),  "heel_global": (718, 1432), "lift_sign": +1.0, "cut_y": 22},
    "rafael":   {"roi": (908, 1386, 108, 68), "heel_global": (928, 1428), "lift_sign": +1.0, "cut_y": 20},
}

# Presets de câmera 9:16 (cx_norm, cy_norm, zoom) calibrados p/ NUNCA encostar na placa superior (y <= 315)!
CAM_ANGRA = {
    "master_full":     (0.500, 0.500, 1.00),
    "band_glide_l":    (0.465, 0.520, 1.09),
    "band_glide_r":    (0.545, 0.520, 1.10),
    "chorus_wide":     (0.500, 0.525, 1.08),
    "andre_med":       (0.460, 0.545, 1.24),
    "andre_hero":      (0.455, 0.558, 1.38),
    "andre_closeup":   (0.452, 0.566, 1.46),
    "mariutti_bass":   (0.320, 0.548, 1.32),
    "rafael_acoustic": (0.690, 0.548, 1.30),
    "kiko_riff":       (0.605, 0.552, 1.32),
    "kiko_solo":       (0.625, 0.558, 1.44),
    "kiko_solo_tight": (0.635, 0.566, 1.50),
}


# ---------------------------------------------------------------------------
# 2. MAPA COMPLETO DE VOZES, ESTILO E LETRA AUDITADO NO ÁUDIO DE 1993 (0–221s)
# ---------------------------------------------------------------------------
VOCAL_AND_LYRIC_MAP: list[tuple[float, float, list[str], str, str]] = [
    (0.0,   7.7,   [],                              "intro_piano",  "— ANGRA · Wuthering Heights (Live 1993) —"),
    # Verso 1 (Piano + Acústico)
    (7.8,   11.4,  ["andre"],                       "verse",        "Out on the wily, windy moors"),
    (11.5,  15.6,  ["andre"],                       "verse",        "We'd roll and fall in green"),
    (16.5,  20.3,  ["andre"],                       "verse",        "You had a temper like my jealousy"),
    (20.4,  24.3,  ["andre"],                       "verse",        "Too hot, too greedy"),
    (24.6,  28.5,  ["andre"],                       "verse",        "How could you leave me"),
    (28.6,  31.7,  ["andre"],                       "verse",        "When I needed to possess you?"),
    (31.8,  35.4,  ["andre"],                       "prechorus",    "I hated you — I loved you, too!"),
    # Pré-Refrão 1 (Banda entra com peso!)
    (35.5,  39.2,  ["andre"],                       "prechorus",    "Bad dreams in the night"),
    (39.3,  43.6,  ["andre"],                       "prechorus",    "They told me I was going to lose the fight"),
    (43.7,  49.9,  ["andre", "mariutti", "rafael"], "prechorus",    "Leave behind my Wuthering, Wuthering Heights!"),
    # Refrão 1 (Explosão Power Metal Soprano!)
    (50.0,  55.6,  ["andre"],                       "high_soprano", "Heathcliff, it's me, I'm Cathy, I've come home!"),
    (55.7,  61.8,  ["andre"],                       "high_soprano", "I'm so cold, let me in-a-your window!"),
    (61.9,  67.6,  ["andre", "rafael"],             "high_soprano", "Heathcliff, it's me, I'm Cathy, I've come home!"),
    (67.7,  74.1,  ["andre"],                       "high_soprano", "I'm so cold, let me in-a-your window!"),
    (74.2,  78.2,  [],                              "turnaround",   "— Angels Cry · 1993 —"),
    # Verso 2
    (78.3,  82.8,  ["andre"],                       "verse_rock",   "Ooh, it gets dark! It gets lonely"),
    (82.9,  87.2,  ["andre"],                       "verse_rock",   "On the other side from you"),
    (87.5,  92.2,  ["andre"],                       "verse_rock",   "I pine a lot, I find the lot"),
    (92.3,  95.8,  ["andre"],                       "verse_rock",   "Falls through without you"),
    (95.9,  99.8,  ["andre"],                       "prechorus",    "I'm coming back, love, cruel Heathcliff"),
    (99.9,  103.9, ["andre"],                       "prechorus",    "My one dream, my only master!"),
    # Pré-Refrão 2
    (104.0, 107.6, ["andre"],                       "prechorus",    "Too long I roam in the night"),
    (107.7, 111.8, ["andre"],                       "prechorus",    "I'm coming back to his side, to put it right"),
    (111.9, 117.2, ["andre", "mariutti", "rafael"], "prechorus",    "Coming home to Wuthering, Wuthering Heights!"),
    # Refrão 2
    (117.3, 123.2, ["andre"],                       "high_soprano", "Heathcliff, it's me, I'm Cathy, I've come home!"),
    (123.3, 129.2, ["andre"],                       "high_soprano", "I'm so cold, let me in-a-your window!"),
    (129.3, 135.4, ["andre", "rafael"],             "high_soprano", "Heathcliff, it's me, I'm Cathy, I've come home!"),
    (135.5, 142.9, ["andre"],                       "high_soprano", "I'm so cold, let me in-a-your window!"),
    # Ponte Dramática ("Ooh! Let me have it!")
    (143.2, 150.2, ["andre"],                       "high_soprano", "Ooh! Let me have it! Let me grab your soul away!"),
    (150.3, 157.4, ["andre"],                       "high_soprano", "Ooh! Let me have it! Let me grab your soul away!"),
    (157.5, 164.8, ["andre"],                       "high_soprano", "You know it's me — Cathy!!"),
    # Refrão Final Triplo
    (164.9, 170.8, ["andre", "mariutti", "rafael"], "high_soprano", "Heathcliff, it's me, I'm Cathy, I've come home!"),
    (170.9, 176.8, ["andre"],                       "high_soprano", "I'm so cold, let me in-a-your window!"),
    (176.9, 182.8, ["andre", "rafael"],             "high_soprano", "Heathcliff, it's me, I'm Cathy, I've come home!"),
    (182.9, 188.8, ["andre"],                       "high_soprano", "I'm so cold, let me in-a-your window!"),
    (188.9, 195.8, ["andre", "mariutti", "rafael"], "high_soprano", "Heathcliff, it's me, I'm Cathy — I'm so cold!"),
    # Solo Lendário de Guitarra do Kiko Loureiro (03:16 -> 03:41)
    (196.0, 216.0, [],                              "kiko_solo",    "— Solo de Guitarra · Kiko Loureiro —"),
    (216.1, 222.0, [],                              "kiko_solo",    "— ANGRA · Wuthering Heights (1993) —"),
]


def build_angra_1993_camera_timeline(total_sec: float) -> list[tuple[float, float, str, str]]:
    """
    Reproduz a coreografia de câmera aprendida do vídeo de 1993:
      - `glide`: transição contínua suave estilo câmera de estúdio de TV anos 90 (00:00–00:35);
      - `cut`: cortes secos dinâmicos com leve *push-in* analógico nos refrões, ponte e solo do Kiko!
    """
    plan = [
        # Intro Piano & Verso 1: câmera flutuante de estúdio (glide suave entre os planos!)
        (0.0,   7.8,   "master_full",     "glide"),
        (7.8,   16.2,  "andre_med",       "glide"),
        (16.2,  24.5,  "band_glide_r",    "glide"),
        (24.5,  31.8,  "andre_hero",      "glide"),
        (31.8,  35.5,  "band_glide_l",    "glide"),
        # Pré-Refrão 1: entrada da banda c/ cortes dinâmicos
        (35.5,  39.5,  "master_full",     "cut"),
        (39.5,  43.7,  "mariutti_bass",   "cut"),
        (43.7,  47.2,  "rafael_acoustic", "cut"),
        (47.2,  50.0,  "andre_med",       "cut"),
        # Refrão 1: close dramático no Andre + banda pulsando
        (50.0,  55.7,  "andre_hero",      "cut"),
        (55.7,  61.9,  "chorus_wide",     "cut"),
        (61.9,  67.7,  "andre_closeup",   "cut"),
        (67.7,  74.2,  "master_full",     "cut"),
        # Turnaround + Verso 2
        (74.2,  78.3,  "chorus_wide",     "glide"),
        (78.3,  83.2,  "andre_med",       "cut"),
        (83.2,  87.5,  "kiko_riff",       "cut"),
        (87.5,  92.3,  "mariutti_bass",   "cut"),
        (92.3,  96.0,  "master_full",     "cut"),
        (96.0,  100.2, "rafael_acoustic", "cut"),
        (100.2, 104.0, "andre_hero",      "cut"),
        # Pré-Refrão 2
        (104.0, 108.0, "band_glide_l",    "cut"),
        (108.0, 112.0, "kiko_riff",       "cut"),
        (112.0, 117.3, "chorus_wide",     "cut"),
        # Refrão 2
        (117.3, 123.3, "andre_hero",      "cut"),
        (123.3, 129.3, "chorus_wide",     "cut"),
        (129.3, 135.5, "andre_closeup",   "cut"),
        (135.5, 143.1, "master_full",     "cut"),
        # Ponte Dramática ("Ooh! Let me have it! ... Cathy!!")
        (143.1, 150.3, "andre_hero",      "cut"),
        (150.3, 157.5, "chorus_wide",     "cut"),
        (157.5, 164.9, "andre_closeup",   "cut"),
        # Refrão Final Triplo
        (164.9, 170.9, "master_full",     "cut"),
        (170.9, 176.9, "mariutti_bass",   "cut"),
        (176.9, 182.9, "andre_hero",      "cut"),
        (182.9, 188.9, "rafael_acoustic", "cut"),
        (188.9, 196.0, "chorus_wide",     "cut"),
        # Solo de Guitarra do Kiko Loureiro (03:16 -> Fim!)
        (196.0, 204.5, "kiko_solo",       "cut"),
        (204.5, 208.8, "chorus_wide",     "cut"),
        (208.8, 215.8, "kiko_solo_tight", "cut"),
        (215.8, max(222.0, total_sec + 1.0), "master_full", "glide"),
    ]
    return plan


# ---------------------------------------------------------------------------
# 3. FUNÇÕES PAPERMORPH (`jit`, VISEMAS RHUBARB, SOMBRA MASCARADA `cut.js`)
# ---------------------------------------------------------------------------
def pm_jit(f: int, k: int) -> float:
    """Hash determinístico exato de `paper.js` (`DozenTwelve/Papermorph`, MIT) em [-1.0, 1.0]."""
    h = ((f * 374761393 + k * 668265263) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 1103515245) & 0xFFFFFFFF
    return (((h ^ (h >> 16)) & 0xFFFFFFFF) / 2147483648.0) - 1.0


PM_PHONEME_RULES = [
    ("oo", "F"), ("ou", "F"), ("ow", "F"), ("ee", "C"), ("ea", "C"), ("ai", "C"), ("ay", "C"),
    ("m", "A"), ("b", "A"), ("p", "A"), ("w", "F"), ("u", "F"), ("o", "E"), ("a", "D"),
    ("e", "C"), ("i", "C"), ("y", "C"),
]


def lyric_viseme_at_progress(lyric_text: str, u_phrase: float) -> str:
    clean = "".join(ch for ch in lyric_text.lower() if "a" <= ch <= "z" or ch == " ").strip()
    if not clean or "angra" in clean or "solo" in clean or "angels cry" in clean:
        return "X"
    seq: list[str] = []
    i = 0
    while i < len(clean):
        if clean[i] == " ":
            seq.append("B")
            i += 1
            continue
        matched = False
        for pat, vis in PM_PHONEME_RULES:
            if clean.startswith(pat, i):
                seq.append(vis)
                i += len(pat)
                matched = True
                break
        if not matched:
            seq.append("B")
            i += 1
    dedup = [v for idx, v in enumerate(seq) if idx == 0 or v != seq[idx - 1]]
    if not dedup:
        return "C"
    idx_v = int(np.clip(u_phrase * len(dedup), 0, len(dedup) - 1))
    return dedup[idx_v]


def paste_rotated_rgba_with_paper_shadow(
    canvas: np.ndarray,
    rgba: np.ndarray,
    roi_xywh: tuple[int, int, int, int],
    pivot_local: tuple[float, float],
    angle_deg: float,
    dy_shift: float = 0.0,
    shadow_offset: tuple[int, int] = (2, 3),
    joint_mask_radius: int = 15,
) -> None:
    """Gira peça RGBA rígida em torno do pino com máscara de sombra `cut.js` na articulação."""
    bx, by, bw, bh = roi_xywh
    pad = 36
    pw, ph = bw + pad * 2, bh + pad * 2
    buf = np.zeros((ph, pw, 4), dtype=np.uint8)
    buf[pad : pad + bh, pad : pad + bw] = rgba

    px, py = pivot_local[0] + pad, pivot_local[1] + pad
    M = cv2.getRotationMatrix2D((float(px), float(py)), float(angle_deg), 1.0)
    M[1, 2] += float(dy_shift)
    rot = cv2.warpAffine(buf, M, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

    gx0, gy0 = bx - pad, by - pad
    H, W = canvas.shape[:2]
    cx0, cy0 = max(0, gx0), max(0, gy0)
    cx1, cy1 = min(W, gx0 + pw), min(H, gy0 + ph)
    if cx1 <= cx0 or cy1 <= cy0:
        return

    sub_rot = rot[cy0 - gy0 : cy1 - gy0, cx0 - gx0 : cx1 - gx0]
    alpha = (sub_rot[:, :, 3:4].astype(np.float32)) / 255.0

    sh_mask = alpha.copy()
    if joint_mask_radius > 0:
        j_keep = np.ones((ph, pw), dtype=np.float32)
        cv2.circle(j_keep, (int(round(px)), int(round(py))), joint_mask_radius, 0.0, -1)
        j_keep = cv2.GaussianBlur(j_keep, (9, 9), 2.5)
        sh_mask *= j_keep[cy0 - gy0 : cy1 - gy0, cx0 - gx0 : cx1 - gx0, None]

    sx_off, sy_off = shadow_offset
    scx0, scy0 = max(0, cx0 + sx_off), max(0, cy0 + sy_off)
    scx1, scy1 = min(W, cx1 + sx_off), min(H, cy1 + sy_off)
    if scx1 > scx0 and scy1 > scy0:
        s_alpha = sh_mask[scy0 - (cy0 + sy_off) : scy1 - (cy0 + sy_off), scx0 - (cx0 + sx_off) : scx1 - (cx0 + sx_off)]
        dst_s = canvas[scy0:scy1, scx0:scx1].astype(np.float32)
        shadow_col = np.array([10.0, 18.0, 34.0], dtype=np.float32)
        canvas[scy0:scy1, scx0:scx1] = (dst_s * (1.0 - s_alpha * 0.55) + shadow_col * (s_alpha * 0.55)).astype(np.uint8)

    dst = canvas[cy0:cy1, cx0:cx1].astype(np.float32)
    fg = sub_rot[:, :, :3].astype(np.float32)
    canvas[cy0:cy1, cx0:cx1] = (fg * alpha + dst * (1.0 - alpha)).astype(np.uint8)


# ---------------------------------------------------------------------------
# 4. CONSTRUÇÃO CIRÚRGICA DA CHAPA LIMPA + SPRITES RÍGIDOS RGBA DO ANGRA
# ---------------------------------------------------------------------------
def build_angra_marionette_rig(master_path: Path) -> dict:
    raw = cv2.imread(str(master_path))
    if raw is None:
        raise FileNotFoundError(f"Frame Mestre 9:16 não encontrado: {master_path}")
    if raw.shape[:2] != (1920, 1080):
        # Garante 1080x1920 exato preservando aspecto
        h0, w0 = raw.shape[:2]
        sc = max(1080.0 / w0, 1920.0 / h0)
        nw, nh = round(w0 * sc), round(h0 * sc)
        rs = cv2.resize(raw, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
        ox, oy = (nw - 1080) // 2, (nh - 1920) // 2
        raw = rs[oy : oy + 1920, ox : ox + 1080].copy()

    stage = raw.copy()
    rng = np.random.default_rng(1993)

    # ------------------------------------------------------------------
    # A) EXTRAI AS 4 BOTAS / TÊNIS BRANCO ANTES DE LIMPAR O CABO/PISO!
    # ------------------------------------------------------------------
    boots_rgba: dict[str, dict] = {}
    for bname, bspec in BOOTS_ANGRA.items():
        bx, by, bw, bh = bspec["roi"]
        sub = raw[by : by + bh, bx : bx + bw].copy()
        if bname == "rafael":
            # Tênis branco: separa do piso creme-quente (piso tem R-B maior; tênis é branco-acinzentado + sola)
            floor_ref = np.median(raw[by + bh - 6 : by + bh + 6, bx + 20 : bx + 70].reshape(-1, 3), axis=0)
            diff = np.linalg.norm(sub.astype(np.float32) - floor_ref[None, None, :], axis=2)
            mask = (diff > 14.5).astype(np.uint8) * 255
        else:
            # Botas pretas: pixels escuros (< 128)
            gray = cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY)
            mask = (gray < 128).astype(np.uint8) * 255

        # Mantém a canela imóvel acima de `cut_y` e zera 3px nas bordas p/ zero quina retangular!
        cut_y = bspec["cut_y"]
        mask[:cut_y, :] = 0
        mask[:, :3] = 0
        mask[:, -3:] = 0
        mask[-2:, :] = 0
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        mask = cv2.GaussianBlur(mask, (3, 3), 0.7)

        rgba = np.dstack([sub, mask])
        hx, hy = bspec["heel_global"]
        boots_rgba[bname] = {
            "rgba": rgba,
            "roi": (bx, by, bw, bh),
            "pivot_local": (float(hx - bx), float(hy - by)),
            "lift_sign": bspec["lift_sign"],
        }

        # Preenche o piso creme limpo SOMENTE atrás da sola/ponta (abaixo de cut_y + 16 -> zero linha na canela!)
        floor_patch = raw[min(1915, by + bh + 4) : min(1919, by + bh + 14), bx + 10 : bx + bw - 10]
        floor_med = np.median(floor_patch.reshape(-1, 3), axis=0).astype(np.float32)
        erase_m = ((mask > 18)).astype(np.float32)
        erase_m[: cut_y + 15, :] = 0.0
        if bspec["lift_sign"] < 0:
            erase_m[:, max(0, int(hx - bx) - 8) :] = 0.0
        else:
            erase_m[:, : min(bw, int(hx - bx) + 8)] = 0.0
        erase_m = cv2.dilate(erase_m, np.ones((5, 5), np.uint8), iterations=1)
        erase_m[: cut_y + 13, :] = 0.0
        erase_m = cv2.GaussianBlur(erase_m, (5, 5), 1.4)[:, :, None]
        grain_b = rng.normal(0.0, 1.2, size=(bh, bw, 1)).astype(np.float32)
        clean_fl = np.clip(floor_med[None, None, :] + grain_b, 0, 255)
        cur_sub = stage[by : by + bh, bx : bx + bw].astype(np.float32)
        stage[by : by + bh, bx : bx + bw] = (clean_fl * erase_m + cur_sub * (1.0 - erase_m)).astype(np.uint8)
        # Apaga também a sombrinha fina à direita do tênis branco do Rafael (x=1000..1014)
        if bname == "rafael":
            stage[by + 36 : by + bh, bx + bw - 16 : bx + bw] = clean_fl[36:, -16:].astype(np.uint8)

    # ------------------------------------------------------------------
    # B) REMOVE O CABO ESTÁTICO DO MICROFONE (y=1095..1568, x=0..335)
    # ------------------------------------------------------------------
    cab_roi = stage[1092:1572, 0:340]
    blur_bg = cv2.medianBlur(cab_roi, 15)
    cab_diff = np.linalg.norm(cab_roi.astype(np.float32) - blur_bg.astype(np.float32), axis=2)
    cab_gray = cv2.cvtColor(cab_roi, cv2.COLOR_BGR2GRAY)
    cab_mask = ((cab_diff > 14.0) & (cab_gray < 182)).astype(np.uint8) * 255
    thick_dark = cv2.erode((cab_gray < 110).astype(np.uint8) * 255, np.ones((9, 9), np.uint8))
    thick_dark = cv2.dilate(thick_dark, np.ones((13, 13), np.uint8))
    cab_mask[thick_dark > 0] = 0
    cab_mask[1465 - 1092 :, 278:] = 0
    cab_mask = cv2.dilate(cab_mask, np.ones((5, 5), np.uint8), iterations=1)
    full_cab = np.zeros(stage.shape[:2], dtype=np.uint8)
    full_cab[1092:1572, 0:340] = cab_mask
    # Inclui explicitamente todo o arco diagonal inferior do cabo (210,1536)->(275,1468)
    cv2.line(full_cab, (210, 1536), (250, 1504), 255, 13)
    cv2.line(full_cab, (246, 1508), (275, 1468), 255, 13)
    stage = cv2.inpaint(stage, full_cab, 6, cv2.INPAINT_TELEA)

    # ------------------------------------------------------------------
    # B2) CAPTURA MÁSCARAS DE OCLUSÃO Z-ORDER (Ombro do Andre sobre Kiko,
    #     e Braço Esquerdo do Kiko no braço da guitarra sobre o cotovelo do Rafael!)
    # ------------------------------------------------------------------
    # 1. Ombro superior esquerdo da jaqueta preta do Andre (x=510..592, y=1005..1096)
    ash_x, ash_y, ash_w, ash_h = 510, 1005, 82, 92
    ash_sub = raw[ash_y : ash_y + ash_h, ash_x : ash_x + ash_w].copy()
    ash_g = cv2.cvtColor(ash_sub, cv2.COLOR_BGR2GRAY)
    ash_m = (ash_g < 76).astype(np.uint8) * 255
    ash_m = cv2.GaussianBlur(ash_m, (3, 3), 0.6)
    andre_shoulder_fg = {"rgba": np.dstack([ash_sub, ash_m]), "roi": (ash_x, ash_y, ash_w, ash_h)}

    # 2. Mão/manga esquerda do Kiko segurando o braço da guitarra na frente do cotovelo do Rafael (x=720..812, y=966..1066)
    kfr_x, kfr_y, kfr_w, kfr_h = 720, 966, 94, 100
    kfr_sub = raw[kfr_y : kfr_y + kfr_h, kfr_x : kfr_x + kfr_w].copy()
    kfr_poly = np.zeros((kfr_h, kfr_w), dtype=np.uint8)
    cv2.fillPoly(
        kfr_poly,
        [np.array([[0, 26], [88, 0], [93, 38], [58, 96], [8, 98]], dtype=np.int32)],
        255,
    )
    kiko_fret_fg = {"rgba": np.dstack([kfr_sub, cv2.GaussianBlur(kfr_poly, (3, 3), 0.8)]), "roi": (kfr_x, kfr_y, kfr_w, kfr_h)}

    # ------------------------------------------------------------------
    # C) EXTRAI O BRAÇO ESQUERDO EXPRESSIVO + MÃO ABERTA DO ANDRE MATOS
    #    E RECONSTRÓI GEOMETRIA CANSON NITIDÍSSIMA POR TRÁS (ZERO BORRÃO!)
    # ------------------------------------------------------------------
    al_x, al_y, al_w, al_h = 516, 1054, 150, 174
    al_sub = raw[al_y : al_y + al_h, al_x : al_x + al_w].copy()
    al_poly = np.zeros((al_h, al_w), dtype=np.uint8)
    pts_al = np.array([
        [524 - al_x, 1068 - al_y],
        [558 - al_x, 1056 - al_y],
        [618 - al_x, 1152 - al_y],
        [656 - al_x, 1162 - al_y],
        [662 - al_x, 1212 - al_y],
        [616 - al_x, 1224 - al_y],
        [594 - al_x, 1184 - al_y],
        [520 - al_x, 1084 - al_y],
    ], dtype=np.int32)
    cv2.fillPoly(al_poly, [pts_al], 255)
    b_c, g_c, r_c = al_sub[:, :, 0].astype(int), al_sub[:, :, 1].astype(int), al_sub[:, :, 2].astype(int)
    is_black_sleeve = (r_c < 86) & (g_c < 86) & (b_c < 88)
    is_peach_hand = (r_c > 195) & (r_c - b_c > 42)
    al_mask = ((is_black_sleeve | is_peach_hand) & (al_poly > 0)).astype(np.uint8) * 255
    al_mask[:, : (532 - al_x)] = 0
    al_mask = cv2.morphologyEx(al_mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    al_mask_blur = cv2.GaussianBlur(al_mask, (3, 3), 0.7)
    andre_left_rgba = {
        "rgba": np.dstack([al_sub, al_mask_blur]),
        "roi": (al_x, al_y, al_w, al_h),
        "pivot_local": (546.0 - al_x, 1064.0 - al_y),
    }

    # Reconstrução pixel-perfeita atrás do antebraço/mão esquerda do Andre:
    # Abaixo de y=1158, propaga verticalmente a fatia real `raw[1236:1240]` (parede + costura exata + calça azul do Kiko)!
    al_erase = cv2.dilate(al_mask, np.ones((13, 13), np.uint8), iterations=1)
    al_erase[: (1082 - al_y), : (570 - al_x)] = 0
    al_erase[:, : (554 - al_x)] = 0

    bg_canvas = stage[al_y : al_y + al_h, al_x : al_x + al_w].copy()
    wall_col = tuple(int(v) for v in np.median(raw[1190:1215, 558:588].reshape(-1, 3), axis=0))
    bg_canvas[:, :] = wall_col
    # Propaga a linha horizontal real da parede + costura + perna da calça do Kiko (y=1238) p/ y=1154..1228!
    ref_row = np.median(raw[1234:1242, al_x : al_x + al_w].astype(np.float32), axis=0).astype(np.uint8)
    for ry in range(1152 - al_y, al_h):
        # Pequeno deslocamento x da perna levemente inclinada (-0.06 px por linha subindo)
        sh_x = int(round((1238 - (al_y + ry)) * 0.05))
        bg_canvas[ry, :] = np.roll(ref_row, -sh_x, axis=0)
    # Bojo inferior branco da superstrat do Kiko apenas onde ela realmente existe (x_global >= 612, y_global = 1080..1156)
    cv2.ellipse(bg_canvas, (652 - al_x, 1118 - al_y), (38, 36), -22, 0, 360, (48, 50, 56), -1, lineType=cv2.LINE_AA)
    cv2.ellipse(bg_canvas, (650 - al_x, 1116 - al_y), (37, 35), -22, 0, 360, (238, 241, 245), -1, lineType=cv2.LINE_AA)

    al_f = (cv2.GaussianBlur(al_erase, (7, 7), 1.8).astype(np.float32) / 255.0)[:, :, None]
    cur_al = stage[al_y : al_y + al_h, al_x : al_x + al_w].astype(np.float32)
    stage[al_y : al_y + al_h, al_x : al_x + al_w] = (bg_canvas.astype(np.float32) * al_f + cur_al * (1.0 - al_f)).astype(np.uint8)

    # ------------------------------------------------------------------
    # D) EXTRAI O ANTEBRAÇO DIREITO + MÃO + MICROFONE DO ANDRE MATOS!
    # ------------------------------------------------------------------
    am_x, am_y, am_w, am_h = 296, 932, 122, 188
    am_sub = raw[am_y : am_y + am_h, am_x : am_x + am_w].copy()
    am_poly = np.zeros((am_h, am_w), dtype=np.uint8)
    pts_am = np.array([
        [300 - am_x, 1098 - am_y],
        [344 - am_x, 964 - am_y],
        [386 - am_x, 934 - am_y],
        [414 - am_x, 954 - am_y],
        [394 - am_x, 998 - am_y],
        [356 - am_x, 1110 - am_y],
    ], dtype=np.int32)
    cv2.fillPoly(am_poly, [pts_am], 255)
    andre_mic_rgba = {
        "rgba": np.dstack([am_sub, cv2.GaussianBlur(am_poly, (3, 3), 0.8)]),
        "roi": (am_x, am_y, am_w, am_h),
        "pivot_local": (330.0 - am_x, 1090.0 - am_y),
        "plug_global": (346.0, 1004.0),
        "pivot_global": (330.0, 1090.0),
    }

    # ------------------------------------------------------------------
    # E) LIMPA AS 3 MÃOS DE PALHETADA E RECONSTRÓI OS INSTRUMENTOS + CORDAS RETAS!
    # ------------------------------------------------------------------
    # 1. Baixo preto do Luis Mariutti: reconstrói parede creme atrás do cotovelo + casaco preto contínuo + 4 cordas
    cv2.fillPoly(stage, [np.array([[72, 1018], [96, 1012], [96, 1084], [72, 1084]], np.int32)], (188, 206, 222))
    cv2.fillPoly(stage, [np.array([[94, 1012], [176, 1012], [176, 1096], [96, 1096]], np.int32)], (41, 44, 46))
    cv2.ellipse(stage, (156, 1102), (32, 24), -32, 0, 360, (44, 47, 49), -1, lineType=cv2.LINE_AA)
    for s_idx in range(4):
        off = (s_idx - 1.5) * 3.6
        p1 = (int(round(132 + off * 0.55)), int(round(1148 + off * 0.82)))
        p2 = (int(round(314 + off * 0.45)), int(round(1004 + off * 0.72)))
        cv2.line(stage, p1, p2, (168, 174, 182), 1, lineType=cv2.LINE_AA)

    # 2. Superstrat branca do Kiko Loureiro: reconstrói jaqueta jeans/camiseta atrás do antebraço + tampo branco + 6 cordas
    cv2.fillPoly(stage, [np.array([[588, 1040], [628, 1040], [634, 1082], [588, 1082]], np.int32)], (112, 101, 95))
    cv2.ellipse(stage, (644, 1098), (32, 24), -28, 0, 360, (238, 241, 245), -1, lineType=cv2.LINE_AA)
    for s_idx in range(6):
        off = (s_idx - 2.5) * 2.5
        p1 = (int(round(614 + off * 0.52)), int(round(1130 + off * 0.84)))
        p2 = (int(round(818 + off * 0.45)), int(round(986 + off * 0.74)))
        cv2.line(stage, p1, p2, (135, 140, 148), 1, lineType=cv2.LINE_AA)

    # 3. Violão folk loiro do Rafael Bittencourt: limpa manga cinza/punho listrado/mão e reconstrói tampo + boca + 6 cordas!
    cv2.fillPoly(stage, [np.array([[778, 1036], [826, 1036], [836, 1076], [786, 1082]], np.int32)], (52, 58, 82))
    cv2.ellipse(stage, (836, 1096), (40, 30), -30, 0, 360, (112, 172, 222), -1, lineType=cv2.LINE_AA)
    cv2.circle(stage, (862, 1080), 24, (24, 28, 38), -1, lineType=cv2.LINE_AA)
    cv2.circle(stage, (862, 1080), 27, (76, 118, 162), 2, lineType=cv2.LINE_AA)
    for s_idx in range(6):
        off = (s_idx - 2.5) * 2.6
        p1 = (int(round(812 + off * 0.52)), int(round(1122 + off * 0.84)))
        p2 = (int(round(1048 + off * 0.45)), int(round(952 + off * 0.74)))
        cv2.line(stage, p1, p2, (192, 204, 216), 1, lineType=cv2.LINE_AA)

    # ------------------------------------------------------------------
    # F) LIMPA OS ROSTOS NA CHAPA BASE P/ ATUAÇÃO FACIAL 2.5D (OLHOS + BOCHECHAS + VISEMAS)
    # ------------------------------------------------------------------
    face_skins: dict[str, tuple[int, int, int]] = {}
    for fname, fspec in FACES_ANGRA.items():
        sx, sy = fspec["skin_sample"]
        patch = stage[sy - 5 : sy + 6, sx - 12 : sx + 13]
        med_bgr = np.median(patch.reshape(-1, 3), axis=0).astype(np.float32)
        face_skins[fname] = (int(round(med_bgr[0])), int(round(med_bgr[1])), int(round(med_bgr[2])))

        px0, py0, px1, py1 = fspec["patch_box"]
        ph_f, pw_f = py1 - py0, px1 - px0
        grain = rng.normal(0.0, 1.15, size=(ph_f, pw_f, 1)).astype(np.float32)
        clean_face = np.clip(med_bgr[None, None, :] + grain, 0, 255).astype(np.uint8)

        # Máscara elíptica suave p/ fundir 100% invisível dentro do rosto oval sem tocar no cabelo!
        fmask = np.zeros((ph_f, pw_f), dtype=np.float32)
        cv2.ellipse(
            fmask,
            (pw_f // 2, ph_f // 2),
            (pw_f // 2 - 4, ph_f // 2 - 3),
            0,
            0,
            360,
            1.0,
            -1,
        )
        fmask = cv2.GaussianBlur(fmask, (11, 11), 3.2)[:, :, None]
        cur = stage[py0:py1, px0:px1].astype(np.float32)
        stage[py0:py1, px0:px1] = (clean_face.astype(np.float32) * fmask + cur * (1.0 - fmask)).astype(np.uint8)

    return {
        "stage_clean": stage,
        "face_skins": face_skins,
        "boots": boots_rgba,
        "andre_left_rgba": andre_left_rgba,
        "andre_mic_rgba": andre_mic_rgba,
        "andre_shoulder_fg": andre_shoulder_fg,
        "kiko_fret_fg": kiko_fret_fg,
    }


# ---------------------------------------------------------------------------
# 5. DESENHO DOS BRAÇOS RÍGIDOS FK, CABO DE MICROFONE E ROSTOS PAPERMORPH
# ---------------------------------------------------------------------------
def draw_strumming_arm_fk(canvas: np.ndarray, name: str, angle_deg: float, step12: int) -> None:
    """Antebraço + punho + mão roliça em 3x supersampling girando no pino do cotovelo (`cut.js` shadow mask)."""
    spec = STRUM_ARMS[name]
    ex, ey = spec["elbow_pivot"]
    wx0, wy0 = spec["wrist_rest"]
    hx0, hy0 = spec["hand_rest"]
    hrx, hry = spec["hand_radius"]
    sw = spec["sleeve_width"]
    slv_bgr = spec["sleeve_bgr"]
    skin_bgr = spec["skin_bgr"]

    jx = pm_jit(step12, hash(name) & 0xFF) * 0.35
    jy = pm_jit(step12, (hash(name) >> 4) & 0xFF) * 0.35

    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def _rot(px: float, py: float) -> tuple[float, float]:
        dx, dy = px - ex, py - ey
        return ex + ca * dx - sa * dy + jx, ey + sa * dx + ca * dy + jy

    wx, wy = _rot(wx0, wy0)
    hx, hy = _rot(hx0, hy0)

    x0, y0, x1, y1 = spec["bbox"]
    bw, bh = x1 - x0, y1 - y0
    ss = 3
    layer = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)

    lex, ley = int(round((ex - x0) * ss)), int(round((ey - y0) * ss))
    lwx, lwy = int(round((wx - x0) * ss)), int(round((wy - y0) * ss))
    lhx, lhy = int(round((hx - x0) * ss)), int(round((hy - y0) * ss))

    # 1. Manga de papel Canson fosco
    cv2.line(
        layer,
        (lex, ley),
        (lwx, lwy),
        (int(slv_bgr[0]), int(slv_bgr[1]), int(slv_bgr[2]), 255),
        int(sw * ss),
        lineType=cv2.LINE_AA,
    )

    # Punho característico (jaqueta varsity listrada do Rafael ou punho jeans do Kiko)
    if spec["cuff_style"] == "varsity":
        cuff_dx, cuff_dy = lhx - lex, lhy - ley
        clen = max(1.0, math.hypot(cuff_dx, cuff_dy))
        nx, ny = -cuff_dy / clen, cuff_dx / clen
        cw = int(sw * 0.48 * ss)
        p_a = (int(round(lwx - nx * cw)), int(round(lwy - ny * cw)))
        p_b = (int(round(lwx + nx * cw)), int(round(lwy + ny * cw)))
        cv2.line(layer, p_a, p_b, (68, 52, 42, 255), int(9 * ss), lineType=cv2.LINE_AA)
        cv2.line(layer, p_a, p_b, (236, 236, 238, 255), int(3 * ss), lineType=cv2.LINE_AA)
    elif spec["cuff_style"] == "denim":
        cuff_dx, cuff_dy = lhx - lex, lhy - ley
        clen = max(1.0, math.hypot(cuff_dx, cuff_dy))
        nx, ny = -cuff_dy / clen, cuff_dx / clen
        cw = int(sw * 0.46 * ss)
        p_a = (int(round(lwx - nx * cw)), int(round(lwy - ny * cw)))
        p_b = (int(round(lwx + nx * cw)), int(round(lwy + ny * cw)))
        cv2.line(layer, p_a, p_b, (96, 80, 66, 255), int(6 * ss), lineType=cv2.LINE_AA)

    # 2. Mãozinha roliça de papel Canson + polegar
    hand_angle = math.degrees(math.atan2(hy - ey, hx - ex))
    cv2.ellipse(
        layer,
        (lhx, lhy),
        (int(hrx * ss), int(hry * ss)),
        hand_angle,
        0,
        360,
        (int(skin_bgr[0]), int(skin_bgr[1]), int(skin_bgr[2]), 255),
        -1,
        lineType=cv2.LINE_AA,
    )
    thx = int(round(lhx + math.cos(math.radians(hand_angle - 68)) * (hrx * 0.72 * ss)))
    thy = int(round(lhy + math.sin(math.radians(hand_angle - 68)) * (hry * 0.72 * ss)))
    cv2.circle(layer, (thx, thy), int(5.5 * ss), (int(skin_bgr[0]), int(skin_bgr[1]), int(skin_bgr[2]), 255), -1, lineType=cv2.LINE_AA)

    small = cv2.resize(layer, (bw, bh), interpolation=cv2.INTER_AREA)
    alpha = (small[:, :, 3:4].astype(np.float32)) / 255.0

    # Máscara `cut.js` Papermorph na junta do cotovelo (raio 18px)
    sh_alpha = alpha.copy()
    j_keep = np.ones((bh, bw), dtype=np.float32)
    cv2.circle(j_keep, (int(round(ex - x0)), int(round(ey - y0))), 18, 0.0, -1)
    j_keep = cv2.GaussianBlur(j_keep, (9, 9), 2.8)
    sh_alpha *= j_keep[:, :, None]

    sx_o, sy_o = 3, 4
    dst_s = canvas[y0 + sy_o : y1 + sy_o, x0 + sx_o : x1 + sx_o].astype(np.float32)
    sh_col = np.array([10.0, 18.0, 34.0], dtype=np.float32)
    canvas[y0 + sy_o : y1 + sy_o, x0 + sx_o : x1 + sx_o] = (dst_s * (1.0 - sh_alpha * 0.56) + sh_col * (sh_alpha * 0.56)).astype(np.uint8)

    dst = canvas[y0:y1, x0:x1].astype(np.float32)
    fg = small[:, :, :3].astype(np.float32)
    canvas[y0:y1, x0:x1] = (fg * alpha + dst * (1.0 - alpha)).astype(np.uint8)


def draw_dynamic_mic_cable(canvas: np.ndarray, mic_info: dict, mic_deg: float, step12: int) -> None:
    """Desenha o cabo contínuo de papel Canson conectado ao plugue do microfone girado do Andre Matos."""
    px, py = mic_info["pivot_global"]
    gx0, gy0 = mic_info["plug_global"]
    rad = math.radians(-mic_deg)  # `getRotationMatrix2D` usa sentido anti-horário p/ angle > 0
    ca, sa = math.cos(rad), math.sin(rad)
    dx, dy = gx0 - px, gy0 - py
    p0 = np.array([px + ca * dx - sa * dy, py + sa * dx + ca * dy], dtype=np.float32)

    sway = math.sin(step12 * 0.42) * 5.5 + pm_jit(step12, 91) * 0.6
    p1 = np.array([314.0 + sway * 0.55, 1185.0], dtype=np.float32)
    p2 = np.array([326.0 + sway, 1435.0], dtype=np.float32)
    p3 = np.array([218.0 + sway * 0.35, 1542.0], dtype=np.float32)
    p4 = np.array([0.0, 1554.0], dtype=np.float32)

    # Curva composta suave (2 segmentos cúbicos: plugue -> barriga do cabo -> chão esquerda)
    ts = np.linspace(0.0, 1.0, 48, dtype=np.float32)
    pts_a = (
        ((1 - ts) ** 3)[:, None] * p0
        + (3 * ((1 - ts) ** 2) * ts)[:, None] * np.array([312.0, 1095.0], dtype=np.float32)
        + (3 * (1 - ts) * (ts ** 2))[:, None] * p1
        + (ts ** 3)[:, None] * np.array([318.0 + sway * 0.8, 1345.0], dtype=np.float32)
    )
    q0 = pts_a[-1]
    pts_b = (
        ((1 - ts) ** 3)[:, None] * q0
        + (3 * ((1 - ts) ** 2) * ts)[:, None] * p2
        + (3 * (1 - ts) * (ts ** 2))[:, None] * p3
        + (ts ** 3)[:, None] * p4
    )
    pts = np.vstack([pts_a[:-1], pts_b]).astype(np.int32)

    # Sombra curta 2px de papel Canson + cabo marrom-grafite fosco
    pts_sh = pts + np.array([[2, 3]], dtype=np.int32)
    sh_layer = canvas.copy()
    cv2.polylines(sh_layer, [pts_sh], False, (18, 22, 34), 5, lineType=cv2.LINE_AA)
    cv2.addWeighted(sh_layer, 0.38, canvas, 0.62, 0.0, dst=canvas)
    cv2.polylines(canvas, [pts], False, (66, 70, 82), 5, lineType=cv2.LINE_AA)
    cv2.polylines(canvas, [pts], False, (96, 102, 116), 2, lineType=cv2.LINE_AA)


def draw_papermorph_face_25d(
    canvas: np.ndarray,
    fname: str,
    viseme: str,
    gaze_dx: float,
    head_dy: float,
    blink: bool,
    step12: int,
) -> None:
    """
    Renderiza o grupo facial 2.5D completo (olhinhos ovais verticais + piscada + `eye-look`,
    bochechas rosadas suaves, mosquinha do Kiko e visemas Rhubarb `X..F` c/ linguinha rosa em `C`/`D`)
    sem cortar os cabelos compridos dos 4 integrantes!
    """
    fspec = FACES_ANGRA[fname]
    jx = pm_jit(step12, (hash(fname) >> 2) & 0xFF) * 0.30
    jy = pm_jit(step12, (hash(fname) >> 6) & 0xFF) * 0.30

    # 1. Bochechas rosadas ovais suaves (acompanham o *head-nod* / *high-note tilt*)
    cheek_overlay = canvas.copy()
    for cx0, cy0 in (fspec["cheek_l"], fspec["cheek_r"]):
        cc = (int(round(cx0 + jx)), int(round(cy0 + head_dy * 0.85 + jy)))
        cv2.ellipse(cheek_overlay, cc, (11, 6), 0, 0, 360, (132, 146, 228), -1, lineType=cv2.LINE_AA)
    cv2.addWeighted(cheek_overlay, 0.45, canvas, 0.55, 0.0, dst=canvas)

    # 2. Dois olhinhos pretos ovais verticais + `eye-look` (`gaze_dx`) + piscada de 2 quadros
    rx, ry = fspec["eye_rx_ry"]
    eye_col = (34, 30, 32)
    for ex0, ey0 in (fspec["eye_l"], fspec["eye_r"]):
        ec = (int(round(ex0 + gaze_dx + jx)), int(round(ey0 + head_dy + jy)))
        if blink:
            cv2.line(canvas, (ec[0] - rx - 1, ec[1]), (ec[0] + rx + 1, ec[1]), eye_col, 3, lineType=cv2.LINE_AA)
        else:
            cv2.ellipse(canvas, ec, (rx, ry), 0, 0, 360, eye_col, -1, lineType=cv2.LINE_AA)

    # 3. Mosquinha triangular de papel abaixo do lábio do Kiko Loureiro
    if fspec["has_goatee"]:
        gx = int(round(fspec["mouth"][0] + gaze_dx * 0.25 + jx))
        gy = int(round(fspec["mouth"][1] + 13 + head_dy * 0.9 + jy))
        tri = np.array([[gx - 6, gy - 4], [gx + 6, gy - 4], [gx, gy + 7]], dtype=np.int32)
        cv2.fillPoly(canvas, [tri], (56, 68, 96), lineType=cv2.LINE_AA)

    # 4. Bocas limpas estilo Rhubarb (`Papermorph`) SEM borda branca!
    mx = int(round(fspec["mouth"][0] + gaze_dx * 0.25 + jx))
    my = int(round(fspec["mouth"][1] + head_dy * 0.95 + jy))
    maroon = (38, 32, 108)      # bordô escuro `#6c2026`
    line_col = (44, 38, 66)     # traço fosco suave no silêncio
    tongue_bgr = (122, 124, 226)  # rosa de papel `#e27c7a`

    is_andre = fname == "andre"
    sc = 1.18 if is_andre else 0.92

    if viseme == "X":
        w = int(round(12 * sc))
        cv2.line(canvas, (mx - w, my), (mx + w, my), line_col, 3, lineType=cv2.LINE_AA)
    elif viseme == "A":
        axes = (int(round(12 * sc)), int(round(4 * sc)))
        cv2.ellipse(canvas, (mx, my - 1), axes, 0, 12, 168, line_col, 3, lineType=cv2.LINE_AA)
    elif viseme == "B":
        axes = (int(round(10 * sc)), int(round(6 * sc)))
        cv2.ellipse(canvas, (mx, my), axes, 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
    elif viseme == "C":
        axes = (int(round(13 * sc)), int(round(9 * sc)))
        cv2.ellipse(canvas, (mx, my), axes, 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
        # Linguinha rosa recortada dentro da boca
        m_mask = np.zeros(canvas.shape[:2], dtype=np.uint8)
        cv2.ellipse(m_mask, (mx, my), (axes[0] - 2, axes[1] - 2), 0, 0, 360, 255, -1)
        t_layer = canvas.copy()
        cv2.ellipse(t_layer, (mx, my + int(round(6 * sc))), (int(round(8 * sc)), int(round(5 * sc))), 0, 0, 360, tongue_bgr, -1, lineType=cv2.LINE_AA)
        canvas[m_mask > 0] = t_layer[m_mask > 0]
    elif viseme == "D":
        axes = (int(round(14 * sc)), int(round(16 * sc)))
        cv2.ellipse(canvas, (mx, my + 1), axes, 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
        m_mask = np.zeros(canvas.shape[:2], dtype=np.uint8)
        cv2.ellipse(m_mask, (mx, my + 1), (axes[0] - 2, axes[1] - 2), 0, 0, 360, 255, -1)
        t_layer = canvas.copy()
        cv2.ellipse(t_layer, (mx, my + int(round(11 * sc))), (int(round(9 * sc)), int(round(7 * sc))), 0, 0, 360, tongue_bgr, -1, lineType=cv2.LINE_AA)
        canvas[m_mask > 0] = t_layer[m_mask > 0]
    elif viseme == "E":
        axes = (int(round(11 * sc)), int(round(13 * sc)))
        cv2.ellipse(canvas, (mx, my + 1), axes, 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
    else:  # "F" ("oo" / "w" bico redondo)
        axes = (int(round(8 * sc)), int(round(10 * sc)))
        cv2.ellipse(canvas, (mx, my + 1), axes, 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)


# ---------------------------------------------------------------------------
# 6. PLACA SUPERIOR PENDURADA SEMPRE NO TOPO (`Wuthering Heights · ANGRA`)
# ---------------------------------------------------------------------------
def build_angra_banner_assets(cover_path: Path | None) -> dict:
    font_bold = r"C:\Windows\Fonts\segoeuib.ttf"
    font_semi = r"C:\Windows\Fonts\seguisb.ttf"
    f_title = ImageFont.truetype(font_bold, 38)
    f_sub = ImageFont.truetype(font_semi, 24)
    f_lyric = ImageFont.truetype(font_bold, 31)

    badge = None
    if cover_path and cover_path.exists():
        badge = Image.open(cover_path).convert("RGB").resize((94, 94), Image.Resampling.LANCZOS)

    return {"f_title": f_title, "f_sub": f_sub, "f_lyric": f_lyric, "badge": badge}


def draw_angra_top_plaque_1080x1920(
    hd_bgr: np.ndarray,
    banner_assets: dict,
    lyric_text: str,
    step12: int,
    show_lyric: bool = True,
) -> np.ndarray:
    pil = Image.fromarray(cv2.cvtColor(hd_bgr, cv2.COLOR_BGR2RGB))
    dr = ImageDraw.Draw(pil, "RGBA")

    # 1. Placa Superior Canson c/ capa de Angels Cry + Wuthering Heights / ANGRA + 2 pinos de latão `tack`
    pw, ph = 690, 124
    sway_p = int(round(math.sin(step12 * 0.22) * 1.5))
    px0, py0 = (1080 - pw) // 2 + sway_p, 68
    pin_l, pin_r = px0 + 136, px0 + pw - 44

    dr.line([(pin_l, 0), (pin_l, py0)], fill=(32, 28, 24, 190), width=3)
    dr.line([(pin_r, 0), (pin_r, py0)], fill=(32, 28, 24, 190), width=3)
    dr.rectangle([px0 + 6, py0 + 8, px0 + pw + 6, py0 + ph + 8], fill=(16, 14, 12, 118))
    dr.rectangle([px0, py0, px0 + pw, py0 + ph], fill=(226, 221, 211, 255))
    dr.rectangle([px0, py0, px0 + pw, py0 + 8], fill=(168, 28, 28, 255))

    for tx_pin in (pin_l, pin_r):
        ty_pin = py0 + 16
        dr.ellipse(
            [tx_pin - 6, ty_pin - 6, tx_pin + 6, ty_pin + 6],
            fill=(202, 162, 76, 255),
            outline=(125, 95, 34, 255),
            width=2,
        )

    if banner_assets["badge"] is not None:
        dr.rectangle([px0 + 19, py0 + 19, px0 + 19 + 94, py0 + 19 + 94], fill=(24, 18, 14, 125))
        pil.paste(banner_assets["badge"], (px0 + 16, py0 + 16))
        tx = px0 + 130
    else:
        tx = px0 + 28

    dr.text((tx, py0 + 28), "Wuthering Heights", fill=(20, 18, 16, 255), font=banner_assets["f_title"])
    dr.text((tx, py0 + 76), "ANGRA · Angels Cry (1993)", fill=(154, 26, 26, 255), font=banner_assets["f_sub"])

    # 2. Cartão de Letra logo abaixo (com leve balanço stop-motion 12 fps)
    if show_lyric and lyric_text:
        lw, lh = 836, 90
        sway_l = int(round(math.sin(step12 * 0.35 + 0.8) * 2.5))
        lx0, ly0 = (1080 - lw) // 2 + sway_l, 212
        dr.rectangle([lx0 + 6, ly0 + 8, lx0 + lw + 6, ly0 + lh + 8], fill=(16, 14, 12, 110))
        dr.rectangle([lx0, ly0, lx0 + lw, ly0 + lh], fill=(232, 228, 218, 255))
        dr.rectangle([lx0, ly0, lx0 + lw, ly0 + 6], fill=(22, 20, 18, 255))

        bbox = dr.textbbox((0, 0), lyric_text, font=banner_assets["f_lyric"])
        tw_t = bbox[2] - bbox[0]
        th_t = bbox[3] - bbox[1]
        dr.text((lx0 + (lw - tw_t) // 2, ly0 + (lh - th_t) // 2 - 4), lyric_text, fill=(18, 16, 15, 255), font=banner_assets["f_lyric"])

    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


# ---------------------------------------------------------------------------
# 7. ANÁLISE ESPECTRAL DO ÁUDIO (GRAVE/BUMBO, VOZ SOPRANO, GUITARRA SOLO)
# ---------------------------------------------------------------------------
def analyze_angra_audio(audio_path: Path, fps: int, duration_limit: float = 0.0) -> tuple[Path, np.ndarray, np.ndarray, np.ndarray, int]:
    tmp_wav = Path(tempfile.mktemp(suffix="_angra_9x16.wav"))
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

    bass_m = (freqs >= 45) & (freqs <= 170)
    vocal_m = (freqs >= 300) & (freqs <= 3400)
    lead_m = (freqs >= 950) & (freqs <= 4800)

    bass_env = np.zeros(total_frames, dtype=np.float32)
    vocal_env = np.zeros(total_frames, dtype=np.float32)
    lead_env = np.zeros(total_frames, dtype=np.float32)

    for f in range(total_frames):
        center = f * hop
        i0 = max(0, center - win_len // 2)
        chunk = samples[i0 : i0 + win_len]
        if len(chunk) < win_len:
            chunk = np.pad(chunk, (0, win_len - len(chunk)))
        spec = np.abs(np.fft.rfft(chunk * hann))
        bass_env[f] = float(spec[bass_m].mean())
        vocal_env[f] = float(spec[vocal_m].mean())
        lead_env[f] = float(spec[lead_m].mean())

    def _norm(arr: np.ndarray, p_lo: float, p_hi: float) -> np.ndarray:
        lo = float(np.percentile(arr, p_lo))
        hi = float(np.percentile(arr, p_hi))
        return np.clip((arr - lo) / max(1e-6, hi - lo), 0.0, 1.0)

    return tmp_wav, _norm(bass_env, 14, 96), _norm(vocal_env, 20, 95), _norm(lead_env, 22, 96), total_frames


def active_angra_directive(t_sec: float) -> tuple[list[str], str, str, float]:
    last_lyric = "— ANGRA · Wuthering Heights (1993) —"
    for t0, t1, singers, style, lyric in VOCAL_AND_LYRIC_MAP:
        if t_sec >= t0:
            last_lyric = lyric
        if t0 <= t_sec <= t1:
            u_p = (t_sec - t0) / max(0.2, t1 - t0)
            return singers, style, lyric, float(np.clip(u_p, 0.0, 1.0))
    return [], "silent", last_lyric, 0.0


def camera_pose_at_time(t_sec: float, step12: int, cam_tl: list[tuple[float, float, str, str]]) -> tuple[float, float, float]:
    idx = 0
    for i, (t0, t1, _, _) in enumerate(cam_tl):
        if t0 <= t_sec < t1:
            idx = i
            break
    t0, t1, cname, mode = cam_tl[idx]
    u = float(np.clip((t_sec - t0) / max(0.25, t1 - t0), 0.0, 1.0))
    cx0, cy0, zm0 = CAM_ANGRA[cname]

    if mode == "glide" and idx + 1 < len(cam_tl):
        nxt_name = cam_tl[idx + 1][2]
        cx1, cy1, zm1 = CAM_ANGRA[nxt_name]
        # Ease-in-out suave reproduzindo o deslize da câmera de TV de 1993!
        s = u * u * (3.0 - 2.0 * u)
        cx = cx0 + (cx1 - cx0) * s
        cy = cy0 + (cy1 - cy0) * s
        zm = zm0 + (zm1 - zm0) * s
    else:
        # Corte seco com leve push-in + flutuação orgânica de estúdio anos 90
        float_x = math.sin(t_sec * 0.65) * 0.008
        float_y = math.cos(t_sec * 0.52) * 0.004
        cx = cx0 + float_x
        cy = cy0 + float_y
        zm = zm0 * (1.0 + 0.024 * u) if zm0 > 1.02 else 1.0 + 0.012 * math.sin(t_sec * 0.4)

    # Micro camera-boil stop-motion 12 fps (`0.4px`)
    cx += pm_jit(step12, 71) * 0.0007
    cy += pm_jit(step12, 72) * 0.0007
    return cx, cy, zm


# ---------------------------------------------------------------------------
# 8. COMPOSITOR DE CADA QUADRO STOP-MOTION 12 FPS ("EM DOIS")
# ---------------------------------------------------------------------------
def render_angra_frame_12fps(
    step12: int,
    t_sec: float,
    rig_assets: dict,
    banner_assets: dict,
    bass_v: float,
    vocal_v: float,
    lead_v: float,
    cam_tl: list[tuple[float, float, str, str]],
    show_banners: bool = True,
) -> np.ndarray:
    frame = rig_assets["stage_clean"].copy()
    singers, style, lyric_txt, u_phrase = active_angra_directive(t_sec)
    phoneme_vis = lyric_viseme_at_progress(lyric_txt, u_phrase)

    is_intro = t_sec < 7.8
    is_full_band = t_sec >= 34.5
    is_solo = style == "kiko_solo"
    is_high = style == "high_soprano"

    # 1. `eye-look` (Papermorph `puppets.md`): quem é o foco no palco agora?
    x_order = {"mariutti": 0, "andre": 1, "kiko": 2, "rafael": 3}
    focus_member: str | None = None
    if is_solo:
        focus_member = "kiko"
    elif "andre" in singers:
        focus_member = "andre"

    # 2. Rostos 2.5D (Piscadas escalonadas + Foreshortening Agudo Soprano + Head-Nod Rock + Visemas)
    blink_offsets = {"mariutti": 11, "andre": 29, "kiko": 43, "rafael": 61}
    for fname in ("mariutti", "andre", "kiko", "rafael"):
        is_blinking = ((step12 + blink_offsets[fname]) % 58) in (0, 1)

        gaze_dx = 0.0
        if focus_member is not None and focus_member != fname:
            gaze_dx = 3.2 if x_order[focus_member] > x_order[fname] else -3.2
        elif is_solo and fname == "kiko":
            gaze_dx = 2.0  # Kiko olha p/ o braço da superstrat branca enquanto sola!

        # Head-nod / High-note tilt vertical 2.5D
        if fname == "andre":
            if is_high and "andre" in singers and vocal_v > 0.25:
                # Andre inclina a cabeça p/ trás/alto nos agudos ("Heathcliff, it's me, I'm Cathy!")
                head_dy = -5.5 - 2.5 * vocal_v + math.sin(step12 * 0.7) * 0.8
            elif "andre" in singers:
                head_dy = -2.0 * vocal_v + math.sin(step12 * 0.55) * 1.4
            else:
                head_dy = math.sin(step12 * 0.52) * (3.2 if is_full_band else 1.0)
        else:
            phase = {"mariutti": 0.0, "kiko": 0.9, "rafael": 1.8}[fname]
            nod_amp = (1.5 + 3.8 * bass_v) if is_full_band else 1.1
            if is_solo and fname == "kiko":
                nod_amp = 4.8
            head_dy = math.sin(step12 * 0.78 + phase) * nod_amp

        # Seleção do visema Rhubarb (`X, A, B, C, D, E, F`)
        vis = "X"
        if fname in singers and vocal_v > 0.14:
            if fname == "andre":
                if is_high and vocal_v > 0.52:
                    vis = "D" if phoneme_vis in ("C", "D", "E") else phoneme_vis
                elif vocal_v < 0.26:
                    vis = "B"
                else:
                    vis = phoneme_vis
                if vis == "D" and (step12 % 5 == 3):
                    vis = "E"
            else:
                # Backing vocals sutis no pré-refrão / refrão
                vis = "C" if vocal_v > 0.58 else "B"
        else:
            if is_solo and fname in ("andre", "mariutti"):
                vis = "A"  # sorriso curtindo o solo do Kiko!
            elif bass_v > 0.76 and is_full_band:
                vis = "A"

        draw_papermorph_face_25d(frame, fname, vis, gaze_dx, head_dy, is_blinking, step12)

    # 3. ANTEBRAÇOS + MÃOS RÍGIDOS NO PINO DO COTOVELO (Ordem Z correta: fundo -> frente!)
    strum_dir_m = 1.0 if (step12 % 2 == 0) else -1.0
    strum_dir_k = 1.0 if ((step12 + 1) % 2 == 0) else -1.0
    strum_dir_r = 1.0 if ((step12 // 2) % 2 == 0) else -1.0

    # 3a. Mariutti (baixo entra firme a partir de ~32s; na intro de piano faz micro-apoio suave)
    amp_m = (5.5 + 8.5 * bass_v) if t_sec >= 30.0 else 1.6
    draw_strumming_arm_fk(frame, "mariutti", strum_dir_m * amp_m, step12)

    # 3b. Kiko Loureiro (base nos refrões + palhetada rápida explosiva no Solo 196s–221s!)
    if is_solo:
        solo_dir = 1.0 if (step12 % 2 == 0) else -1.0
        amp_k = 9.0 + 7.5 * lead_v
        ang_k = solo_dir * amp_k
    elif is_full_band:
        amp_k = 5.0 + 8.0 * (0.5 * bass_v + 0.5 * lead_v)
        ang_k = strum_dir_k * amp_k
    else:
        ang_k = math.sin(step12 * 0.35) * 2.0
    draw_strumming_arm_fk(frame, "kiko", ang_k, step12)

    # Oclusão Z-Order: ombro de couro preto do Andre fica NA FRENTE do cotovelo jeans do Kiko!
    ash = rig_assets["andre_shoulder_fg"]
    ax, ay, aw, ah = ash["roi"]
    a_alp = (ash["rgba"][:, :, 3:4].astype(np.float32)) / 255.0
    frame[ay : ay + ah, ax : ax + aw] = (
        ash["rgba"][:, :, :3].astype(np.float32) * a_alp + frame[ay : ay + ah, ax : ax + aw].astype(np.float32) * (1.0 - a_alp)
    ).astype(np.uint8)

    # 3c. Rafael Bittencourt (violão folk acompanha desde os versos iniciais e rasga nos refrões!)
    if is_intro:
        ang_r = math.sin(step12 * 0.45) * 3.2
    elif not is_full_band:
        ang_r = strum_dir_r * (4.5 + 5.5 * vocal_v)
    else:
        ang_r = strum_dir_r * (6.5 + 8.0 * bass_v)
    draw_strumming_arm_fk(frame, "rafael", ang_r, step12)

    # Oclusão Z-Order: braço esquerdo do Kiko no braço da superstrat fica NA FRENTE do cotovelo do Rafael!
    kfr = rig_assets["kiko_fret_fg"]
    kx, ky, kw, kh = kfr["roi"]
    k_alp = (kfr["rgba"][:, :, 3:4].astype(np.float32)) / 255.0
    frame[ky : ky + kh, kx : kx + kw] = (
        kfr["rgba"][:, :, :3].astype(np.float32) * k_alp + frame[ky : ky + kh, kx : kx + kw].astype(np.float32) * (1.0 - k_alp)
    ).astype(np.uint8)

    # 3d. Braço Esquerdo Expressivo do Andre Matos (sobrepõe naturalmente a frente do Kiko!)
    al_info = rig_assets["andre_left_rgba"]
    if is_high and "andre" in singers:
        # Abre/ergue expressivamente a mão esquerda nas notas altas ("Heathcliff, it's me, I'm Cathy!")
        ang_al = 8.5 + 7.5 * vocal_v + math.sin(step12 * 0.48) * 3.0
    elif "andre" in singers:
        ang_al = 2.0 + 6.0 * vocal_v + math.sin(step12 * 0.40) * 2.5
    else:
        ang_al = -3.5 + math.sin(step12 * 0.30) * 2.0
    paste_rotated_rgba_with_paper_shadow(
        frame,
        al_info["rgba"],
        al_info["roi"],
        al_info["pivot_local"],
        ang_al,
        shadow_offset=(3, 4),
        joint_mask_radius=18,
    )

    # 3e. Braço Direito + Microfone do Andre Matos + Cabo Contínuo Dinâmico!
    am_info = rig_assets["andre_mic_rgba"]
    if "andre" in singers:
        # Traz o microfone colado na boca (+2.5° anti-horário aproxima do rosto!)
        mic_deg = -2.2 * vocal_v + math.sin(step12 * 0.5) * 0.8
    else:
        # Na intro e no solo do Kiko, relaxa levemente o microfone (+4.5° p/ esquerda)
        mic_deg = 4.2 + math.sin(step12 * 0.28) * 1.0

    # Desenha primeiro o cabo saindo do plugue e depois a mão+microfone por cima!
    draw_dynamic_mic_cable(frame, am_info, mic_deg, step12)
    paste_rotated_rgba_with_paper_shadow(
        frame,
        am_info["rgba"],
        am_info["roi"],
        am_info["pivot_local"],
        mic_deg,
        shadow_offset=(2, 3),
        joint_mask_radius=20,
    )

    # 4. BOTAS PRETAS & TÊNIS BRANCO BATENDO NO PINO DO CALCANHAR (`heel_pivot`)!
    for idx_b, bname in enumerate(("mariutti", "andre", "kiko", "rafael")):
        b_info = rig_assets["boots"][bname]
        sign = b_info["lift_sign"]

        if is_intro:
            lift_mag = 0.0
        elif is_solo and bname == "kiko":
            # No solo, Kiko marca o tempo dobrado no pé!
            up_beat = (step12 % 2) == 1
            lift_mag = 0.0 if bass_v > 0.72 else (15.5 if up_beat else 0.0)
        else:
            up_beat = ((step12 + idx_b) % 4) in (1, 2)
            energy_scale = (0.65 + 0.45 * bass_v) if is_full_band else 0.42
            lift_mag = 0.0 if bass_v > 0.68 else (15.0 * energy_scale if up_beat else 0.0)

        tap_deg = sign * lift_mag
        sh_y = 5 if lift_mag > 4.0 else 2
        paste_rotated_rgba_with_paper_shadow(
            frame,
            b_info["rgba"],
            b_info["roi"],
            b_info["pivot_local"],
            tap_deg,
            shadow_offset=(2, sh_y),
            joint_mask_radius=14,
        )

    # 5. CÂMERA 1993 (`glide` + `40 cortes`) -> 1080x1920 Full HD
    h_raw, w_raw = frame.shape[:2]
    cx_n, cy_n, d_zoom = camera_pose_at_time(t_sec, step12, cam_tl)

    crop_w = w_raw / d_zoom
    crop_h = h_raw / d_zoom
    cx_px = float(np.clip(cx_n * w_raw, crop_w * 0.5, w_raw - crop_w * 0.5))
    cy_px = float(np.clip(cy_n * h_raw, crop_h * 0.5, h_raw - crop_h * 0.5))

    x0 = cx_px - crop_w * 0.5
    y0 = cy_px - crop_h * 0.5
    sx = 1080.0 / crop_w
    sy = 1920.0 / crop_h
    M_cam = np.array([[sx, 0.0, -x0 * sx], [0.0, sy, -y0 * sy]], dtype=np.float32)
    hd = cv2.warpAffine(frame, M_cam, (1080, 1920), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)

    # 6. Placa Superior SEMPRE em cima ("o nome da banda com a música para ficar em cima")!
    if show_banners:
        hd = draw_angra_top_plaque_1080x1920(hd, banner_assets, lyric_txt, step12, show_lyric=True)

    # 7. Flicker analógico de lâmpada de stop-motion (`FLICKER` do `paper.js`)
    flick = 1.0 - (0.014 + 0.013 * pm_jit(step12, 30))
    hd = cv2.convertScaleAbs(hd, alpha=flick, beta=0)
    return hd


# ---------------------------------------------------------------------------
# 9. PROVAS VISUAIS DE FUMAÇA (`--smoke-only`) E RENDERIZAÇÃO COMPLETA MP4
# ---------------------------------------------------------------------------
def save_angra_smoke_proofs(master_path: Path, cover_path: Path | None, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rig_assets = build_angra_marionette_rig(master_path)
    banner_assets = build_angra_banner_assets(cover_path)
    cam_tl = build_angra_1993_camera_timeline(221.12)

    clean_dbg = out_dir / "00_stage_clean_debug.jpg"
    cv2.imwrite(str(clean_dbg), rig_assets["stage_clean"], [cv2.IMWRITE_JPEG_QUALITY, 94])

    states = [
        ("1. INTRO PIANO (00:05)\nGlide Suave · Boca Fechada",       5.0,   1,  0.10, 0.05, 0.15),
        ("2. REFRAO AGUDO (00:51)\nHeathcliff! · Mao e Cabeca ↑",    51.0,  2,  0.92, 0.96, 0.85),
        ("3. BANDA ROCK (01:25)\nPes no Calcanhar + Palhetada FK",   85.0,  5,  0.35, 0.72, 0.65),
        ("4. SOLO KIKO (03:20)\nSpotlight 1.45x + Olhar no Kiko!",  200.5,  7,  0.55, 0.20, 0.98),
    ]

    cards: list[np.ndarray] = []
    saved: list[Path] = [clean_dbg]
    for idx, (label, t_s, st12, bv, vv, lv) in enumerate(states, 1):
        hd = render_angra_frame_12fps(st12, t_s, rig_assets, banner_assets, bv, vv, lv, cam_tl, show_banners=True)
        p = out_dir / f"angra_smoke_{idx}.jpg"
        cv2.imwrite(str(p), hd, [cv2.IMWRITE_JPEG_QUALITY, 94])
        saved.append(p)

        # Miniatura p/ folha de prova lado a lado (450x800 cada -> 1860x824)
        thumb = cv2.resize(hd, (450, 800), interpolation=cv2.INTER_AREA)
        pil_t = Image.fromarray(cv2.cvtColor(thumb, cv2.COLOR_BGR2RGB))
        dt = ImageDraw.Draw(pil_t, "RGBA")
        dt.rounded_rectangle([12, 718, 438, 790], radius=10, fill=(14, 14, 16, 232))
        f_lbl = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 20)
        for li, line in enumerate(label.split("\n")):
            dt.text((24, 725 + li * 29), line, fill=(250, 245, 232, 255), font=f_lbl)
        cards.append(cv2.cvtColor(np.asarray(pil_t), cv2.COLOR_RGB2BGR))

    pad = np.full((800, 12, 3), 20, dtype=np.uint8)
    row = np.hstack([cards[0], pad, cards[1], pad, cards[2], pad, cards[3]])
    sheet = cv2.copyMakeBorder(row, 14, 14, 14, 14, cv2.BORDER_CONSTANT, value=(20, 20, 22))
    sheet_path = out_dir / "08_quadro_angra_9x16_4_estados.jpg"
    cv2.imwrite(str(sheet_path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 94])
    saved.append(sheet_path)
    return saved


def render_angra_video_9x16(
    master_path: Path,
    audio_path: Path,
    output_mp4: Path,
    cover_path: Path | None = None,
    fps: int = 24,
    duration_limit: float = 0.0,
    show_banners: bool = True,
) -> Path:
    t_start = time.time()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    print("[1/4] Construindo chapa limpa cirúrgica e recortes RGBA do Angra (9:16)...", flush=True)
    rig_assets = build_angra_marionette_rig(master_path)
    banner_assets = build_angra_banner_assets(cover_path)

    print("[2/4] Analisando áudio real de 1993 (grave/bumbo, soprano do Andre e guitarra solo do Kiko)...", flush=True)
    tmp_wav, bass_env, vocal_env, lead_env, total_frames = analyze_angra_audio(audio_path, fps, duration_limit)
    total_sec = total_frames / float(fps)
    cam_tl = build_angra_1993_camera_timeline(total_sec)
    print(f"      Duração alvo: {total_sec:.2f}s ({total_frames} frames @ {fps}fps, atuação stop-motion 12fps 'em dois')", flush=True)

    tmp_silent = Path(tempfile.mktemp(suffix="_angra_9x16_silent.mp4"))
    ff_pipe = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", "1080x1920", "-r", str(fps),
            "-i", "-",
            "-an",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p",
            str(tmp_silent),
        ],
        stdin=subprocess.PIPE,
    )
    assert ff_pipe.stdin is not None

    print("[3/4] Renderizando quadros 1080x1920 a 12 fps ('em dois')...", flush=True)
    cached_hd: np.ndarray | None = None
    last_step12 = -1

    for f in range(total_frames):
        step12 = f // 2
        if step12 != last_step12 or cached_hd is None:
            f_rep = min(total_frames - 1, step12 * 2)
            t_sec = f_rep / float(fps)
            bv = float(bass_env[f_rep : min(total_frames, f_rep + 2)].max())
            vv = float(vocal_env[f_rep : min(total_frames, f_rep + 2)].mean())
            lv = float(lead_env[f_rep : min(total_frames, f_rep + 2)].max())
            cached_hd = render_angra_frame_12fps(
                step12=step12,
                t_sec=t_sec,
                rig_assets=rig_assets,
                banner_assets=banner_assets,
                bass_v=bv,
                vocal_v=vv,
                lead_v=lv,
                cam_tl=cam_tl,
                show_banners=show_banners,
            )
            last_step12 = step12

        ff_pipe.stdin.write(cached_hd.tobytes())
        if f > 0 and f % (fps * 20) == 0:
            pct = (f / total_frames) * 100.0
            print(f"      -> {f}/{total_frames} frames ({pct:.1f}%) | {time.time() - t_start:.1f}s", flush=True)

    ff_pipe.stdin.close()
    rc = ff_pipe.wait()
    if rc != 0:
        raise RuntimeError(f"FFmpeg video pipe falhou com código {rc}")

    print("[4/4] Multiplexando áudio original c/ normalização EBU R128 (-14 LUFS)...", flush=True)
    mux_cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(tmp_silent), "-i", str(audio_path)]
    if duration_limit > 0:
        mux_cmd += ["-t", f"{duration_limit:.3f}"]
    mux_cmd += [
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy",
        "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        "-shortest",
        str(output_mp4),
    ]
    subprocess.run(mux_cmd, check=True)

    for p in (tmp_wav, tmp_silent):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            pass

    mb = output_mp4.stat().st_size / (1024 * 1024)
    print(f"[CONCLUÍDO] {output_mp4} ({mb:.2f} MB) em {time.time() - t_start:.1f}s!", flush=True)
    return output_mp4


def main() -> int:
    ap = argparse.ArgumentParser(description="Renderizador 9:16 Marionete FK + Papermorph — Angra Wuthering Heights (1993)")
    ap.add_argument("--master-9x16", default="assets/frames_aprovacao/angra_9x16_banda_de_papel_master.jpg")
    ap.add_argument("--audio", default="inbox/angra_wuthering_heights_1993.mp4")
    ap.add_argument("--cover", default="assets/frames_aprovacao/angels_cry_cover.jpg")
    ap.add_argument("--output", default="remakes/angra_9x16_marionete_wuthering_heights.mp4")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--duration", type=float, default=0.0)
    ap.add_argument("--no-banners", action="store_true")
    ap.add_argument("--smoke-only", action="store_true")
    ap.add_argument("--smoke-dir", default="remakes/_smoke_angra_9x16")
    args = ap.parse_args()

    master_p = Path(args.master_9x16)
    cover_p = Path(args.cover) if args.cover else None

    if args.smoke_only:
        paths = save_angra_smoke_proofs(master_p, cover_p, Path(args.smoke_dir))
        for p in paths:
            print("Saved smoke proof:", p)
        return 0

    render_angra_video_9x16(
        master_path=master_p,
        audio_path=Path(args.audio),
        output_mp4=Path(args.output),
        cover_path=cover_p,
        fps=args.fps,
        duration_limit=args.duration,
        show_banners=not args.no_banners,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
