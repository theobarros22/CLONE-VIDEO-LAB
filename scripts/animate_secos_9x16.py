#!/usr/bin/env python3
"""
ANIMAÇÃO VERTICAL 9:16 ESTILO MARIONETE REAL + PAPERMORPH — SECOS & MOLHADOS "SANGUE LATINO" (1973)
===================================================================================================
Motor dedicado ao 3º projeto oficial do Padrão Ouro "Banda de Papel" (`1080x1920` nativo, 12 fps "em dois"
dentro de container MP4 24 fps), integrando:

  1. Desmembramento Cirúrgico em Camadas Rígidas (`Cutout FK` — Zero Parallax Elástico):
     - Cabeça inteira pintada + cocar de penas do Ney Matogrosso recortada em RGBA girando no PINO DO PESCOÇO
       (`±5.5°`) sobre as pregas verticais lilases reconstruídas por propagação vertical (zero fantasma!);
     - Braço esquerdo dançante do Ney Matogrosso girando abaixo da braçadeira de contas vermelhas (`ney_armband_fg`
       como oclusão física natural sobre a junta!) desde a introdução hipnótica de baixo e ganzá (`0:00–0:28`);
     - Braço direito + microfone do Ney Matogrosso girando no cotovelo com CABO DE MICROFONE DINÂMICO EM BÉZIER
       (sombra curta 2px + balanço físico a 12 fps sobre cortina e palco terracota);
     - Antebraços + mãos da levada de violão de João Ricardo (manga de veludo preto) e Gerson Conrad (manga roxa
       + punho branco de babados anos 70!) girando no PINO DO COTOVELO sobre as cordas retas reconstruídas;
     - 4 botas em RGBA (bota esquerda João, botas esquerda e direita alternadas de dança do Ney, bota esquerda Gerson)
       girando no PINO DO CALCANHAR (`heel_pivot`), subindo no contratempo e batendo `0°` no baixo!

  2. Atuação Viva `DozenTwelve/Papermorph` (MIT) Preservando 100% das Maquiagens Históricas de 1973:
     - Preserva intactos o Kabuki alado do João Ricardo, as manchas negras/pintas do Ney Matogrosso e a meia-lua
       branca Pierrot + barba do Gerson Conrad, animando os olhinhos com `eye-look` + piscadas escalonadas;
     - Visemas fonéticos em português estilo Rhubarb (`X, A, B, C, D, E, F` c/ linguinha rosa em `C`/`D`) sobre o
       queixo branco fosco do Ney Matogrosso sincronizados verso a verso a *"Sangue Latino"*;
     - Placa superior pendurada SEMPRE visível no topo (`Sangue Latino · Secos & Molhados · 1973` + foto de 1973
       + 2 pinos de latão `tack` + cartão de letra), calibrada matematicamente para nunca encostar na pena alta!

  3. Coreografia Real de Câmera Aprendida do Vídeo Raro da TV Cultura (1973, `02:09`, 7 cortes teatrais + glide):
     - Plano Geral do Trio na intro dançada (`0:00–0:36`), corte p/ Close Teatral Flutuante no Ney (`0:36–1:40`,
       alternando enquadramentos c/ Gerson e João ao fundo), volta ao Trio (`1:40–1:53`), Close Final (`1:53–2:03`)
       e abertura suave no acorde final (`2:03–2:09`).
"""
from __future__ import annotations

import argparse
import json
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
# 1. GEOMETRIA MEDIDA POR CENTROIDES COMPUTACIONAIS NO MASTER 1080x1920
# ---------------------------------------------------------------------------
EYES_SECOS = {
    "joao": {
        "eyes": [(199, 850), (253, 850)],
        "rx_ry": (6, 9),
        "eye_col": (28, 26, 28),
    },
    "gerson": {
        "eyes": [(840, 851), (891, 851)],
        "rx_ry": (6, 9),
        "eye_col": (30, 26, 28),
    },
}

MOUTHS_SIDE_SECOS = {
    "joao": {
        "center": (227, 895),
        "clean_box": (212, 891, 242, 900),
        "skin_sample": (205, 895),
        "max_rx_ry": (11, 7),
    },
    "gerson": {
        "center": (866, 896),
        "clean_box": (853, 892, 879, 900),
        "skin_sample": (850, 898),
        "max_rx_ry": (10, 6),
    },
}

POSITIONS_X_SECOS = {"joao": 227.0, "ney": 543.0, "gerson": 866.0}

STRUM_SECOS = {
    "joao": {
        "elbow_pivot": (88.0, 1044.0),
        "wrist_rest": (140.0, 1094.0),
        "hand_rest": (158.0, 1110.0),
        "hand_radius": (19, 16),
        "sleeve_width": 31,
        "sleeve_bgr": (34, 35, 38),     # veludo preto fosco anos 70
        "cuff_style": "velvet",
        "skin_bgr": (132, 166, 214),    # pele bronzeada quente do João
        "bbox": (56, 1010, 212, 1162),
    },
    "gerson": {
        "elbow_pivot": (698.0, 1046.0),
        "wrist_rest": (786.0, 1078.0),
        "hand_rest": (812.0, 1095.0),
        "hand_radius": (18, 15),
        "sleeve_width": 32,
        "sleeve_bgr": (106, 52, 62),
        "cuff_style": "ruffle_white",
        "skin_bgr": (136, 168, 214),
        "bbox": (664, 1010, 864, 1148),
    },
}

BOOTS_SECOS = {
    "joao":   {"roi": (98,  1402, 100, 64), "heel_global": (182, 1444), "lift_sign": -1.0, "cut_y": 20},
    "ney_l":  {"roi": (366, 1562, 126, 90), "heel_global": (468, 1628), "lift_sign": -1.0, "cut_y": 26},
    "ney_r":  {"roi": (646, 1562, 128, 90), "heel_global": (668, 1628), "lift_sign": +1.0, "cut_y": 26},
    "gerson": {"roi": (756, 1394, 104, 66), "heel_global": (840, 1434), "lift_sign": -1.0, "cut_y": 20},
}

# Presets de câmera 9:16 calibrados matematicamente p/ que nem a ponta da pena alta do Ney (y=572)
# jamais encoste no cartão de letra (y_bottom = 298) mesmo nos closes teatrais de 1.36x!
CAM_SECOS = {
    "master_full":      (0.500, 0.500, 1.00),
    "trio_dance_l":     (0.475, 0.515, 1.08),
    "trio_dance_r":     (0.525, 0.515, 1.09),
    "chorus_trio":      (0.500, 0.520, 1.12),
    "ney_med":          (0.505, 0.530, 1.24),
    "ney_gerson_close": (0.560, 0.536, 1.34),
    "ney_joao_close":   (0.450, 0.536, 1.34),
    "ney_closeup":      (0.512, 0.538, 1.36),
    "joao_focus":       (0.370, 0.532, 1.26),
    "gerson_focus":     (0.640, 0.532, 1.26),
}


# ---------------------------------------------------------------------------
# 2. MAPA COMPLETO DE LETRA, DANÇA E INTERPRETAÇÃO ("SANGUE LATINO" · 0–129s)
# ---------------------------------------------------------------------------
VOCAL_AND_LYRIC_MAP: list[tuple[float, float, list[str], str, str]] = [
    (0.0,   18.8,  [],         "intro_bass_dance", "— Secos & Molhados · Sangue Latino (1973) —"),
    (18.9,  28.8,  [],         "intro_guitars",    "— Violões · João Ricardo & Gerson Conrad —"),
    # Estrofe 1
    (28.9,  34.2,  ["ney"],    "verse",            "Jurei mentiras e sigo sozinho"),
    (35.8,  40.4,  ["ney"],    "high_sustained",   "Assumo os pecados..."),
    (41.5,  46.8,  ["ney"],    "verse",            "Os ventos do norte não movem moinhos"),
    (48.6,  54.0,  ["ney"],                    "verse",            "E o que me resta é só um gemido"),
    (55.5,  61.4,  ["ney", "joao", "gerson"],  "chorus_build",     "Minha vida, meus mortos, meus caminhos tortos"),
    # Refrão 1
    (61.8,  68.0,  ["ney"],                    "high_sustained",   "Meu sangue latino..."),
    (68.3,  74.4,  ["ney"],                    "high_sustained",   "Minh'alma cativa..."),
    # Estrofe 2
    (75.8,  82.5,  ["ney"],                    "verse",            "Rompi tratados, traí os ritos"),
    (84.0,  89.8,  ["ney"],                    "verse",            "Quebrei a lança, lancei no espaço"),
    (90.8,  97.2,  ["ney"],                    "high_sustained",   "Um grito, um desabafo!"),
    (98.6,  104.0, ["ney"],                    "verse",            "E o que me importa é não estar vencido"),
    # Refrão Final
    (104.8, 113.0, ["ney", "joao", "gerson"],  "chorus_build",     "Minha vida, meus mortos, meus caminhos tortos"),
    (113.3, 118.4, ["ney"],    "high_sustained",   "Meu sangue latino..."),
    (118.7, 123.3, ["ney"],    "high_sustained",   "Minh'alma cativa..."),
    (123.4, 130.0, [],         "outro_chord",      "— Secos & Molhados · 1973 —"),
]


def build_secos_1973_camera_timeline(total_sec: float) -> list[tuple[float, float, str, str]]:
    """
    Fiel aos 7 cortes teatrais reais medidos no vídeo da TV Cultura de 1973 (`36.6s`, `100.4s`, `113.4s`, `123.5s`)
    combinados com o deslize flutuante de pedestal (`pan P90 = 3.12 px/step`).
    """
    return [
        # 0:00–0:36.6: Plano Geral do Trio na intro dançada de baixo/ganzá + entrada dos violões
        (0.0,   10.0,  "master_full",      "glide"),
        (10.0,  18.9,  "trio_dance_r",     "glide"),
        (18.9,  28.9,  "trio_dance_l",     "glide"),
        (28.9,  36.6,  "ney_med",          "glide"),
        # 0:36.6–1:40.4: Corte real da TV Cultura p/ Close Teatral Flutuante no Ney Matogrosso!
        (36.6,  46.8,  "ney_gerson_close", "cut"),
        (46.8,  55.5,  "ney_joao_close",   "glide"),
        (55.5,  61.8,  "chorus_trio",      "cut"),
        (61.8,  74.6,  "ney_closeup",      "cut"),
        (74.6,  83.5,  "joao_focus",       "cut"),
        (83.5,  90.8,  "gerson_focus",     "glide"),
        (90.8,  100.4, "ney_closeup",      "cut"),
        # 1:40.4–1:53.4: Corte real de volta ao Plano Geral do Trio dançando juntos!
        (100.4, 106.5, "master_full",      "cut"),
        (106.5, 113.4, "chorus_trio",      "glide"),
        # 1:53.4–2:03.4: Close Final apaixonado em "Meu sangue latino / Minh'alma cativa"
        (113.4, 123.4, "ney_closeup",      "cut"),
        (123.4, max(130.0, total_sec + 1.0), "master_full", "glide"),
    ]


# ---------------------------------------------------------------------------
# 3. FUNÇÕES PAPERMORPH (`jit`, VISEMAS EM PORTUGUÊS, SOMBRA MASCARADA `cut.js`)
# ---------------------------------------------------------------------------
def pm_jit(f: int, k: int) -> float:
    h = ((f * 374761393 + k * 668265263) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 1103515245) & 0xFFFFFFFF
    return (((h ^ (h >> 16)) & 0xFFFFFFFF) / 2147483648.0) - 1.0


PT_PHONEME_RULES = [
    ("ão", "E"), ("õ", "E"), ("ou", "F"), ("ô", "E"), ("ó", "D"),
    ("á", "D"), ("é", "C"), ("ê", "C"), ("í", "C"), ("ú", "F"),
    ("m", "A"), ("b", "A"), ("p", "A"), ("v", "B"), ("f", "B"),
    ("u", "F"), ("o", "E"), ("a", "D"), ("e", "C"), ("i", "C"),
]


def pt_lyric_viseme_at_progress(lyric_text: str, u_phrase: float) -> str:
    low = lyric_text.lower().strip()
    if not low or low.startswith("—"):
        return "X"
    clean = "".join(ch for ch in low if ch.isalpha() or ch == " ")
    seq: list[str] = []
    i = 0
    while i < len(clean):
        if clean[i] == " ":
            seq.append("B")
            i += 1
            continue
        matched = False
        for pat, vis in PT_PHONEME_RULES:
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
    bx, by, bw, bh = roi_xywh
    pad = 42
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
        shadow_col = np.array([14.0, 18.0, 36.0], dtype=np.float32)
        canvas[scy0:scy1, scx0:scx1] = (dst_s * (1.0 - s_alpha * 0.52) + shadow_col * (s_alpha * 0.52)).astype(np.uint8)

    dst = canvas[cy0:cy1, cx0:cx1].astype(np.float32)
    fg = sub_rot[:, :, :3].astype(np.float32)
    canvas[cy0:cy1, cx0:cx1] = (fg * alpha + dst * (1.0 - alpha)).astype(np.uint8)


# ---------------------------------------------------------------------------
# 4. CONSTRUÇÃO CIRÚRGICA DA CHAPA LIMPA + SPRITES RÍGIDOS RGBA (1973)
# ---------------------------------------------------------------------------
def build_secos_marionette_rig(master_path: Path) -> dict:
    raw = cv2.imread(str(master_path))
    if raw is None:
        raise FileNotFoundError(f"Frame Mestre 9:16 não encontrado: {master_path}")
    if raw.shape[:2] != (1920, 1080):
        h0, w0 = raw.shape[:2]
        sc = max(1080.0 / w0, 1920.0 / h0)
        nw, nh = round(w0 * sc), round(h0 * sc)
        rs = cv2.resize(raw, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
        ox, oy = (nw - 1080) // 2, (nh - 1920) // 2
        raw = rs[oy : oy + 1920, ox : ox + 1080].copy()

    stage = raw.copy()
    rng = np.random.default_rng(1973)

    # Amostra cor exata da túnica roxa do Gerson e pele
    STRUM_SECOS["gerson"]["sleeve_bgr"] = tuple(int(v) for v in np.median(raw[1020:1045, 705:735].reshape(-1, 3), axis=0))

    # ------------------------------------------------------------------
    # A) EXTRAI AS 4 BOTAS DE DANÇA / PALCO E LIMPA O PISO TERRACOTA
    # ------------------------------------------------------------------
    boots_rgba: dict[str, dict] = {}
    for bname, bspec in BOOTS_SECOS.items():
        bx, by, bw, bh = bspec["roi"]
        sub = raw[by : by + bh, bx : bx + bw].copy()
        # Amostra o piso terracota NA MESMA FAIXA VERTICAL `y` ao lado da ponta da bota (respeita o degradê do palco!)
        if bspec["lift_sign"] < 0:
            fl_x0 = max(4, bx - 24)
            floor_patch = raw[by + bh - 22 : by + bh - 4, fl_x0 : fl_x0 + 18]
        else:
            fl_x0 = min(1056, bx + bw + 4)
            floor_patch = raw[by + bh - 22 : by + bh - 4, fl_x0 : fl_x0 + 18]
        floor_med = np.median(floor_patch.reshape(-1, 3), axis=0).astype(np.float32)
        diff = np.linalg.norm(sub.astype(np.float32) - floor_med[None, None, :], axis=2)
        mask = (diff > 24.0).astype(np.uint8) * 255

        cut_y = bspec["cut_y"]
        mask[:cut_y, :] = 0
        mask[:, :6] = 0
        mask[:, -6:] = 0
        mask[-4:, :] = 0
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        mask = cv2.GaussianBlur(mask, (3, 3), 0.7)

        hx, hy = bspec["heel_global"]
        boots_rgba[bname] = {
            "rgba": np.dstack([sub, mask]),
            "roi": (bx, by, bw, bh),
            "pivot_local": (float(hx - bx), float(hy - by)),
            "lift_sign": bspec["lift_sign"],
        }

        erase_m = (mask > 18).astype(np.float32)
        erase_m[: cut_y + 15, :] = 0.0
        if bspec["lift_sign"] < 0:
            erase_m[:, max(0, int(hx - bx) - 8) :] = 0.0
        else:
            erase_m[:, : min(bw, int(hx - bx) + 8)] = 0.0
        erase_m = cv2.dilate(erase_m, np.ones((7, 7), np.uint8), iterations=1)
        erase_m[: cut_y + 13, :] = 0.0
        erase_m = cv2.GaussianBlur(erase_m, (7, 7), 2.0)[:, :, None]
        # Usa a própria linha horizontal do piso ao lado p/ preservar o degradê vertical exato do palco!
        if bspec["lift_sign"] < 0:
            fl_col_strip = np.median(raw[by : by + bh, max(2, bx - 22) : max(8, bx - 6)].astype(np.float32), axis=1)
        else:
            fl_col_strip = np.median(raw[by : by + bh, min(1058, bx + bw + 6) : min(1076, bx + bw + 22)].astype(np.float32), axis=1)
        clean_fl = np.tile(fl_col_strip[:, None, :], (1, bw, 1))
        cur_sub = stage[by : by + bh, bx : bx + bw].astype(np.float32)
        stage[by : by + bh, bx : bx + bw] = (clean_fl * erase_m + cur_sub * (1.0 - erase_m)).astype(np.uint8)

    # ------------------------------------------------------------------
    # B) REMOVE 100% DO CABO ESTÁTICO DO MICROFONE DO NEY (y=1100..1645, x=0..410)
    #    PROTEGENDO O PEDESTAL PRATEADO DO JOÃO (x=305..325)!
    # ------------------------------------------------------------------
    cab_roi = stage[1100:1648, 0:410]
    blur_bg = cv2.medianBlur(cab_roi, 15)
    cab_diff = np.linalg.norm(cab_roi.astype(np.float32) - blur_bg.astype(np.float32), axis=2)
    cab_gray = cv2.cvtColor(cab_roi, cv2.COLOR_BGR2GRAY)
    cab_mask = ((cab_diff > 13.0) & (cab_gray < 135)).astype(np.uint8) * 255
    thick_dark = cv2.erode((cab_gray < 95).astype(np.uint8) * 255, np.ones((11, 11), np.uint8))
    thick_dark = cv2.dilate(thick_dark, np.ones((15, 15), np.uint8))
    cab_mask[thick_dark > 0] = 0
    cab_mask = cv2.dilate(cab_mask, np.ones((5, 5), np.uint8), iterations=1)
    full_cab = np.zeros(stage.shape[:2], dtype=np.uint8)
    full_cab[1100:1648, 0:410] = cab_mask
    # Traça explicitamente o caminho do cabo estático onde ele passa perto da haste/rodapé e no piso (x=140..360)
    cv2.polylines(
        full_cab,
        [np.array([[368, 1138], [358, 1265], [344, 1385], [334, 1472], [292, 1552], [210, 1605], [140, 1620], [0, 1624]], np.int32)],
        False,
        255,
        19,
    )
    # Protege apenas a haste fina (x=308..322) e o disco prateado da base (y=1510..1528, x=268..355)
    full_cab[1100:1510, 308:322] = 0
    full_cab[1510:1528, 268:355] = 0
    full_cab[1340:1648, 368:420] = 0
    stage = cv2.inpaint(stage, full_cab, 7, cv2.INPAINT_TELEA)

    # ------------------------------------------------------------------
    # C) EXTRAI BRAÇADEIRA DE CONTAS VERMELHAS (`ney_armband_fg`) + BRAÇO
    #    ESQUERDO DANÇANTE DO NEY (`ney_left_rgba`) COM PROPAGAÇÃO VERTICAL
    #    PERFEITA DAS PREGAS DA CORTINA LILÁS POR TRÁS!
    # ------------------------------------------------------------------
    # 1. Braçadeira de contas vermelhas (cobre a junta em x=600..692, y=1048..1108!)
    ab_x, ab_y, ab_w, ab_h = 598, 1046, 98, 66
    ab_sub = raw[ab_y : ab_y + ab_h, ab_x : ab_x + ab_w].copy()
    b_a, g_a, r_a = ab_sub[:, :, 0].astype(int), ab_sub[:, :, 1].astype(int), ab_sub[:, :, 2].astype(int)
    ab_m = ((r_a - b_a > 68) & (r_a > 105)).astype(np.uint8) * 255
    ab_m = cv2.morphologyEx(ab_m, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    ab_m = cv2.GaussianBlur(ab_m, (3, 3), 0.6)
    ney_armband_fg = {"rgba": np.dstack([ab_sub, ab_m]), "roi": (ab_x, ab_y, ab_w, ab_h)}

    # 2. Antebraço + mão aberta dançante do Ney (abaixo da braçadeira vermelha: x=604..800, y=1066..1268)
    nl_x, nl_y, nl_w, nl_h = 604, 1066, 198, 204
    nl_sub = raw[nl_y : nl_y + nl_h, nl_x : nl_x + nl_w].copy()
    nl_poly = np.zeros((nl_h, nl_w), dtype=np.uint8)
    cv2.fillPoly(
        nl_poly,
        [np.array([
            [616 - nl_x, 1094 - nl_y],
            [678 - nl_x, 1072 - nl_y],
            [776 - nl_x, 1188 - nl_y],
            [798 - nl_x, 1196 - nl_y],
            [798 - nl_x, 1262 - nl_y],
            [736 - nl_x, 1264 - nl_y],
            [698 - nl_x, 1208 - nl_y],
        ], np.int32)],
        255,
    )
    b_n, g_n, r_n = nl_sub[:, :, 0].astype(int), nl_sub[:, :, 1].astype(int), nl_sub[:, :, 2].astype(int)
    is_tan = (r_n - b_n > 34) & (r_n > 150) & (nl_poly > 0)
    # Exclui apenas o bojo real do violão do Gerson (sem cortar a ponta do polegar do Ney em x=775, y=1190!)
    guitar_excl = np.zeros((nl_h, nl_w), dtype=np.uint8)
    cv2.ellipse(guitar_excl, (818 - nl_x, 1102 - nl_y), (72, 66), -25, 0, 360, 255, -1)
    nl_mask = (is_tan & (guitar_excl == 0)).astype(np.uint8) * 255
    nl_mask = cv2.morphologyEx(nl_mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    ney_left_rgba = {
        "rgba": np.dstack([nl_sub, cv2.GaussianBlur(nl_mask, (3, 3), 0.7)]),
        "roi": (nl_x, nl_y, nl_w, nl_h),
        "pivot_local": (654.0 - nl_x, 1086.0 - nl_y),
    }

    # Apaga 100% do braço + sombra na axila usando `inpaint` + filtro puramente vertical `(1, 65)`
    # -> preserva 100% das pregas horizontais E 100% do brilho local do refletor de palco (zero mancha de tom)!
    nl_erase = cv2.dilate(nl_mask, np.ones((15, 15), np.uint8), iterations=1)
    nl_erase[1096 - nl_y : 1178 - nl_y, 626 - nl_x : 656 - nl_x] = 255
    nl_erase[: (1088 - nl_y), : (684 - nl_x)] = 0
    nl_erase[guitar_excl > 0] = 0
    nl_erase[:, : (625 - nl_x)] = 0
    full_nl_m = np.zeros(stage.shape[:2], dtype=np.uint8)
    full_nl_m[nl_y : nl_y + nl_h, nl_x : nl_x + nl_w] = nl_erase
    inp_nl = cv2.inpaint(stage, full_nl_m, 9, cv2.INPAINT_TELEA)
    # Filtro 1D estritamente vertical (largura=1, altura=65) reconstitui as pregas verticais exatas sem borrar na horizontal!
    vert_pleats_nl = cv2.GaussianBlur(inp_nl[nl_y - 40 : nl_y + nl_h + 20, nl_x : nl_x + nl_w], (1, 65), 0)[40 : 40 + nl_h]
    nl_f = (cv2.GaussianBlur(nl_erase, (7, 7), 1.8).astype(np.float32) / 255.0)[:, :, None]
    cur_nl = stage[nl_y : nl_y + nl_h, nl_x : nl_x + nl_w].astype(np.float32)
    stage[nl_y : nl_y + nl_h, nl_x : nl_x + nl_w] = (vert_pleats_nl.astype(np.float32) * nl_f + cur_nl * (1.0 - nl_f)).astype(np.uint8)

    # ------------------------------------------------------------------
    # D) EXTRAI A CABEÇA PINTADA KABUKI + PENAS ALTAS DO NEY MATOGROSSO
    #    (CROMA QUENTE R - B > 24 + PONTAS ESCURAS < 80 -> ZERO CORTINA SELECIONADA!)
    # ------------------------------------------------------------------
    nh_x, nh_y, nh_w, nh_h = 408, 560, 282, 418
    nh_sub = raw[nh_y : nh_y + nh_h, nh_x : nh_x + nh_w].copy()
    b_h, g_h, r_h = nh_sub[:, :, 0].astype(int), nh_sub[:, :, 1].astype(int), nh_sub[:, :, 2].astype(int)
    # Polígono de guarda justo ao redor do cabelo + 3 penas do Ney (bloqueia 100% os vales escuros das pregas ao redor!)
    guard_poly = np.zeros((nh_h, nh_w), dtype=np.uint8)
    cv2.fillPoly(
        guard_poly,
        [np.array([
            [412 - nh_x, 895 - nh_y],
            [418 - nh_x, 765 - nh_y],
            [470 - nh_x, 718 - nh_y],
            [536 - nh_x, 715 - nh_y],
            [562 - nh_x, 566 - nh_y],
            [626 - nh_x, 566 - nh_y],
            [676 - nh_x, 696 - nh_y],
            [676 - nh_x, 965 - nh_y],
            [416 - nh_x, 965 - nh_y],
        ], np.int32)],
        255,
    )
    nh_mask = ((((r_h - b_h > 24) | ((r_h < 80) & (g_h < 76) & (b_h < 82))) & (guard_poly > 0)).astype(np.uint8)) * 255
    # Preenche 100% sólido o oval interno do rosto branco Kabuki!
    cv2.ellipse(nh_mask, (543 - nh_x, 868 - nh_y), (78, 92), 0, 0, 360, 255, -1)
    mic_excl = np.zeros((nh_h, nh_w), dtype=np.uint8)
    cv2.fillPoly(
        mic_excl,
        [np.array([
            [0, 936 - nh_y],
            [494 - nh_x, 936 - nh_y],
            [498 - nh_x, nh_h],
            [0, nh_h],
        ], np.int32)],
        255,
    )
    nh_mask[mic_excl > 0] = 0
    nh_mask[968 - nh_y :, :] = 0
    nh_mask = cv2.morphologyEx(nh_mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    num_c, lbl_c, st_c, _ = cv2.connectedComponentsWithStats(nh_mask)
    if num_c > 1:
        biggest = 1 + int(np.argmax(st_c[1:, cv2.CC_STAT_AREA]))
        nh_mask = np.where(lbl_c == biggest, 255, 0).astype(np.uint8)
    nh_mask_clean = cv2.erode(nh_mask, np.ones((3, 3), np.uint8), iterations=1)

    white_kabuki = np.median(raw[916:942, 504:518].reshape(-1, 3), axis=0).astype(np.int32)
    mx_l, my_l = 543 - nh_x, 925 - nh_y
    cv2.ellipse(
        nh_sub,
        (mx_l, my_l),
        (22, 26),
        0,
        0,
        360,
        (int(white_kabuki[0]), int(white_kabuki[1]), int(white_kabuki[2])),
        -1,
        lineType=cv2.LINE_AA,
    )
    ney_head_rgba = {
        "rgba": np.dstack([nh_sub, cv2.GaussianBlur(nh_mask_clean, (3, 3), 0.7)]),
        "roi": (nh_x, nh_y, nh_w, nh_h),
        "pivot_local": (543.0 - nh_x, 968.0 - nh_y),
        "mouth_local": (mx_l, my_l),
        "eye_l_local": (510 - nh_x, 878 - nh_y),
        "eye_r_local": (576 - nh_x, 878 - nh_y),
    }

    # Reconstrói a cortina atrás das penas/cabelos do Ney c/ `inpaint` + filtro vertical `(1, 75)` (brilho de refletor 100% exato!)
    nh_erase = cv2.dilate(nh_mask, np.ones((13, 13), np.uint8), iterations=1)
    nh_erase[956 - nh_y :, :] = 0
    nh_erase[mic_excl > 0] = 0
    full_nh_m = np.zeros(stage.shape[:2], dtype=np.uint8)
    full_nh_m[nh_y : nh_y + nh_h, nh_x : nh_x + nh_w] = nh_erase
    inp_nh = cv2.inpaint(stage, full_nh_m, 9, cv2.INPAINT_TELEA)
    vert_pleats_nh = cv2.GaussianBlur(inp_nh[nh_y - 50 : nh_y + nh_h + 10, nh_x : nh_x + nh_w], (1, 75), 0)[50 : 50 + nh_h]
    nh_f = (cv2.GaussianBlur(nh_erase, (7, 7), 1.8).astype(np.float32) / 255.0)[:, :, None]
    cur_nh = stage[nh_y : nh_y + nh_h, nh_x : nh_x + nh_w].astype(np.float32)
    stage[nh_y : nh_y + nh_h, nh_x : nh_x + nh_w] = (vert_pleats_nh.astype(np.float32) * nh_f + cur_nh * (1.0 - nh_f)).astype(np.uint8)

    # ------------------------------------------------------------------
    # E) EXTRAI O BRAÇO DIREITO + MÃO + MICROFONE DO NEY MATOGROSSO!
    # ------------------------------------------------------------------
    nm_x, nm_y, nm_w, nm_h = 362, 940, 140, 198
    nm_sub = raw[nm_y : nm_y + nm_h, nm_x : nm_x + nm_w].copy()
    nm_poly = np.zeros((nm_h, nm_w), dtype=np.uint8)
    cv2.fillPoly(
        nm_poly,
        [np.array([
            [368 - nm_x, 1118 - nm_y],
            [408 - nm_x, 982 - nm_y],
            [458 - nm_x, 944 - nm_y],
            [496 - nm_x, 968 - nm_y],
            [468 - nm_x, 1020 - nm_y],
            [412 - nm_x, 1130 - nm_y],
        ], np.int32)],
        255,
    )
    ney_mic_rgba = {
        "rgba": np.dstack([nm_sub, cv2.GaussianBlur(nm_poly, (3, 3), 0.8)]),
        "roi": (nm_x, nm_y, nm_w, nm_h),
        "pivot_local": (388.0 - nm_x, 1110.0 - nm_y),
        "pivot_global": (388.0, 1110.0),
        "plug_global": (408.0, 1034.0),
    }

    # ------------------------------------------------------------------
    # F) LIMPA AS MÃOS DE PALHETADA E RECONSTRÓI OS 2 VIOLÕES + CORDAS RETAS!
    # ------------------------------------------------------------------
    # 1. Violão folk do João Ricardo: reconstrói camisa preta apenas acima do bojo (y<=1066) + tampo loiro + 6 cordas!
    cv2.fillPoly(stage, [np.array([[98, 1024], [156, 1024], [164, 1068], [98, 1068]], np.int32)], (34, 35, 38))
    j_wood = tuple(int(v) for v in np.median(raw[1135:1165, 115:155].reshape(-1, 3), axis=0))
    cv2.ellipse(stage, (148, 1106), (48, 34), -24, 0, 360, j_wood, -1, lineType=cv2.LINE_AA)
    cv2.circle(stage, (222, 1083), 24, (26, 30, 38), -1, lineType=cv2.LINE_AA)
    for s_idx in range(6):
        off = (s_idx - 2.5) * 2.5
        p1 = (int(round(166 + off * 0.45)), int(round(1110 + off * 0.88)))
        p2 = (int(round(304 + off * 0.45)), int(round(1042 + off * 0.88)))
        cv2.line(stage, p1, p2, (194, 204, 214), 1, lineType=cv2.LINE_AA)

    # 2. Violão de 12 cordas do Gerson Conrad: preserva o triângulo de cortina na dobra do cotovelo + reconstrói tampo + boca + cordas!
    g_wood = tuple(int(v) for v in np.median(raw[1128:1160, 745:785].reshape(-1, 3), axis=0))
    cv2.ellipse(stage, (802, 1102), (60, 45), -26, 0, 360, g_wood, -1, lineType=cv2.LINE_AA)
    cv2.circle(stage, (851, 1070), 24, (24, 28, 36), -1, lineType=cv2.LINE_AA)
    for s_idx in range(6):
        off = (s_idx - 2.5) * 2.6
        p1 = (int(round(798 + off * 0.50)), int(round(1106 + off * 0.85)))
        p2 = (int(round(978 + off * 0.50)), int(round(982 + off * 0.85)))
        cv2.line(stage, p1, p2, (196, 206, 216), 1, lineType=cv2.LINE_AA)

    # ------------------------------------------------------------------
    # G) PREPARA PATCHES CÍRCULARES LOCAIS DOS OLHOS DE JOÃO E GERSON
    #    (PRESERVANDO 100% DO KABUKI ALADO E DA MEIA-LUA PIERROT!)
    # ------------------------------------------------------------------
    eye_bg_cols: dict[str, list[tuple[int, int, int]]] = {}
    for ename, espec in EYES_SECOS.items():
        cols = []
        for ex, ey in espec["eyes"]:
            # Amostra anel externo a 9..13px do centro do olho (pega cinza Kabuki, pele ou branco Pierrot individualmente!)
            ring_patch = raw[ey - 13 : ey + 14, ex - 13 : ex + 14]
            yy, xx = np.ogrid[-13:14, -13:14]
            ring_m = (xx * xx + yy * yy >= 81) & (xx * xx + yy * yy <= 169)
            c_med = np.median(ring_patch[ring_m], axis=0).astype(int)
            cols.append((int(c_med[0]), int(c_med[1]), int(c_med[2])))
            cv2.ellipse(stage, (ex, ey), (8, 11), 0, 0, 360, cols[-1], -1, lineType=cv2.LINE_AA)
        eye_bg_cols[ename] = cols

    # H) LIMPA A LINHA DE BOCA DE JOÃO RICARDO E GERSON CONRAD PRESERVANDO BIGODE E BARBA!
    side_mouth_skins: dict[str, tuple[int, int, int]] = {}
    for mname, mspec in MOUTHS_SIDE_SECOS.items():
        sx, sy = mspec["skin_sample"]
        sp = raw[sy - 2 : sy + 3, sx - 2 : sx + 3]
        s_bgr = tuple(int(v) for v in np.median(sp.reshape(-1, 3), axis=0))
        side_mouth_skins[mname] = (s_bgr[0], s_bgr[1], s_bgr[2])
        x0, y0, x1, y1 = mspec["clean_box"]
        cv2.ellipse(
            stage,
            mspec["center"],
            ((x1 - x0) // 2, (y1 - y0) // 2 + 1),
            0,
            0,
            360,
            side_mouth_skins[mname],
            -1,
            lineType=cv2.LINE_AA,
        )

    return {
        "stage_clean": stage,
        "boots": boots_rgba,
        "ney_armband_fg": ney_armband_fg,
        "ney_left_rgba": ney_left_rgba,
        "ney_head_rgba": ney_head_rgba,
        "ney_mic_rgba": ney_mic_rgba,
        "eye_bg_cols": eye_bg_cols,
        "side_mouth_skins": side_mouth_skins,
    }


# ---------------------------------------------------------------------------
# 5. DESENHO DOS BRAÇOS FK, CABO DE MICROFONE, CABEÇA DO NEY E OLHOS
# ---------------------------------------------------------------------------
def draw_secos_strumming_arm_fk(canvas: np.ndarray, name: str, angle_deg: float, step12: int) -> None:
    spec = STRUM_SECOS[name]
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

    # 1. Manga (veludo preto do João ou túnica roxa do Gerson)
    cv2.line(
        layer,
        (lex, ley),
        (lwx, lwy),
        (int(slv_bgr[0]), int(slv_bgr[1]), int(slv_bgr[2]), 255),
        int(sw * ss),
        lineType=cv2.LINE_AA,
    )

    # 2. Punho branco de babados anos 70 do Gerson Conrad!
    hand_angle = math.degrees(math.atan2(hy - ey, hx - ex))
    if spec["cuff_style"] == "ruffle_white":
        perp = math.radians(hand_angle + 90.0)
        for k_r in (-2, -1, 0, 1, 2):
            rx_p = int(round(lwx + math.cos(perp) * k_r * 5.2 * ss))
            ry_p = int(round(lwy + math.sin(perp) * k_r * 5.2 * ss))
            cv2.circle(layer, (rx_p, ry_p), int(6.8 * ss), (242, 240, 236, 255), -1, lineType=cv2.LINE_AA)

    # 3. Mãozinha roliça bronzeada de papel Canson + polegar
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

    # Máscara `cut.js` Papermorph na junta do cotovelo
    sh_alpha = alpha.copy()
    j_keep = np.ones((bh, bw), dtype=np.float32)
    cv2.circle(j_keep, (int(round(ex - x0)), int(round(ey - y0))), 18, 0.0, -1)
    j_keep = cv2.GaussianBlur(j_keep, (9, 9), 2.8)
    sh_alpha *= j_keep[:, :, None]

    sx_o, sy_o = 3, 4
    dst_s = canvas[y0 + sy_o : y1 + sy_o, x0 + sx_o : x1 + sx_o].astype(np.float32)
    sh_col = np.array([14.0, 18.0, 36.0], dtype=np.float32)
    canvas[y0 + sy_o : y1 + sy_o, x0 + sx_o : x1 + sx_o] = (dst_s * (1.0 - sh_alpha * 0.54) + sh_col * (sh_alpha * 0.54)).astype(np.uint8)

    dst = canvas[y0:y1, x0:x1].astype(np.float32)
    fg = small[:, :, :3].astype(np.float32)
    canvas[y0:y1, x0:x1] = (fg * alpha + dst * (1.0 - alpha)).astype(np.uint8)


def render_ney_kabuki_head_with_viseme(
    canvas: np.ndarray,
    head_info: dict,
    head_deg: float,
    viseme: str,
    blink: bool,
    step12: int,
) -> None:
    """
    Desenha os visemas Rhubarb (`X..F` c/ linguinha rosa em `C`/`D`) e piscada direto no sprite RGBA
    da cabeça Kabuki + penas do Ney Matogrosso, e depois gira o conjunto inteiro no pino do pescoço!
    """
    rgba = head_info["rgba"].copy()
    rgb = rgba[:, :, :3].copy()
    mx, my = head_info["mouth_local"]

    maroon = (38, 30, 106)       # bordô escuro Kabuki `#6a1e26`
    lip_line = (34, 28, 56)      # traço escuro de batom Kabuki no silêncio/dança
    tongue_bgr = (124, 126, 228) # linguinha rosa de papel `#e47e7c`

    if viseme == "X":
        cv2.line(rgb, (mx - 13, my), (mx + 13, my), lip_line, 4, lineType=cv2.LINE_AA)
    elif viseme == "A":
        cv2.ellipse(rgb, (mx, my - 1), (13, 5), 0, 10, 170, lip_line, 4, lineType=cv2.LINE_AA)
    elif viseme == "B":
        cv2.ellipse(rgb, (mx, my), (11, 7), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
    elif viseme == "C":
        cv2.ellipse(rgb, (mx, my), (15, 11), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
        m_mask = np.zeros(rgb.shape[:2], dtype=np.uint8)
        cv2.ellipse(m_mask, (mx, my), (13, 9), 0, 0, 360, 255, -1)
        t_l = rgb.copy()
        cv2.ellipse(t_l, (mx, my + 7), (9, 6), 0, 0, 360, tongue_bgr, -1, lineType=cv2.LINE_AA)
        rgb[m_mask > 0] = t_l[m_mask > 0]
    elif viseme == "D":
        cv2.ellipse(rgb, (mx, my + 1), (16, 19), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
        m_mask = np.zeros(rgb.shape[:2], dtype=np.uint8)
        cv2.ellipse(m_mask, (mx, my + 1), (14, 17), 0, 0, 360, 255, -1)
        t_l = rgb.copy()
        cv2.ellipse(t_l, (mx, my + 13), (10, 8), 0, 0, 360, tongue_bgr, -1, lineType=cv2.LINE_AA)
        rgb[m_mask > 0] = t_l[m_mask > 0]
    elif viseme == "E":
        cv2.ellipse(rgb, (mx, my + 1), (13, 16), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
    else:  # "F"
        cv2.ellipse(rgb, (mx, my + 1), (10, 12), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)

    if blink:
        for ex, ey in (head_info["eye_l_local"], head_info["eye_r_local"]):
            cv2.ellipse(rgb, (ex, ey), (9, 12), 0, 0, 360, (34, 34, 38), -1, lineType=cv2.LINE_AA)

    rgba[:, :, :3] = rgb
    paste_rotated_rgba_with_paper_shadow(
        canvas,
        rgba,
        head_info["roi"],
        head_info["pivot_local"],
        head_deg,
        shadow_offset=(2, 3),
        joint_mask_radius=24,
    )


def render_side_musician_mouth(canvas: np.ndarray, name: str, viseme: str, dy_nod: float = 0.0) -> None:
    """Desenha visema estilo Rhubarb/Papermorph (`X..F` sem borda branca) para João Ricardo ou Gerson Conrad."""
    mspec = MOUTHS_SIDE_SECOS[name]
    mx, my0 = mspec["center"]
    my = int(round(my0 + dy_nod * 0.45))
    max_rx, max_ry = mspec["max_rx_ry"]
    maroon = (36, 30, 102)
    lip_line = (38, 42, 64)
    tongue_bgr = (124, 126, 228)

    if viseme in ("X", "A"):
        hw = max_rx - (1 if viseme == "A" else 0)
        cv2.line(canvas, (mx - hw, my), (mx + hw, my), lip_line, 2, lineType=cv2.LINE_AA)
        return

    scales = {
        "B": (0.68, 0.45),
        "C": (0.86, 0.72),
        "D": (1.00, 1.00),
        "E": (0.78, 0.88),
        "F": (0.62, 0.76),
    }
    sx, sy = scales.get(viseme, (0.75, 0.65))
    rx = max(3, int(round(max_rx * sx)))
    ry = max(2, int(round(max_ry * sy)))
    cv2.ellipse(canvas, (mx, my), (rx, ry), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
    if viseme in ("C", "D") and ry >= 4:
        m_mask = np.zeros(canvas.shape[:2], dtype=np.uint8)
        cv2.ellipse(m_mask, (mx, my), (max(2, rx - 1), max(2, ry - 1)), 0, 0, 360, 255, -1)
        t_layer = canvas.copy()
        cv2.ellipse(t_layer, (mx, my + max(2, ry // 2 + 1)), (max(2, rx - 3), max(2, ry // 2)), 0, 0, 360, tongue_bgr, -1, lineType=cv2.LINE_AA)
        canvas[m_mask > 0] = t_layer[m_mask > 0]


def draw_ney_mic_cable(canvas: np.ndarray, mic_info: dict, mic_deg: float, step12: int) -> None:
    px, py = mic_info["pivot_global"]
    gx0, gy0 = mic_info["plug_global"]
    rad = math.radians(-mic_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    dx, dy = gx0 - px, gy0 - py
    p0 = np.array([px + ca * dx - sa * dy, py + sa * dx + ca * dy], dtype=np.float32)

    sway = math.sin(step12 * 0.44) * 6.0 + pm_jit(step12, 93) * 0.6
    ts = np.linspace(0.0, 1.0, 48, dtype=np.float32)
    pts_a = (
        ((1 - ts) ** 3)[:, None] * p0
        + (3 * ((1 - ts) ** 2) * ts)[:, None] * np.array([362.0, 1118.0], dtype=np.float32)
        + (3 * (1 - ts) * (ts ** 2))[:, None] * np.array([364.0 + sway * 0.6, 1245.0], dtype=np.float32)
        + (ts ** 3)[:, None] * np.array([368.0 + sway * 0.8, 1410.0], dtype=np.float32)
    )
    q0 = pts_a[-1]
    pts_b = (
        ((1 - ts) ** 3)[:, None] * q0
        + (3 * ((1 - ts) ** 2) * ts)[:, None] * np.array([362.0 + sway, 1528.0], dtype=np.float32)
        + (3 * (1 - ts) * (ts ** 2))[:, None] * np.array([235.0 + sway * 0.35, 1622.0], dtype=np.float32)
        + (ts ** 3)[:, None] * np.array([0.0, 1626.0], dtype=np.float32)
    )
    pts = np.vstack([pts_a[:-1], pts_b]).astype(np.int32)

    pts_sh = pts + np.array([[2, 3]], dtype=np.int32)
    sh_layer = canvas.copy()
    cv2.polylines(sh_layer, [pts_sh], False, (20, 18, 32), 5, lineType=cv2.LINE_AA)
    cv2.addWeighted(sh_layer, 0.38, canvas, 0.62, 0.0, dst=canvas)
    cv2.polylines(canvas, [pts], False, (52, 46, 54), 5, lineType=cv2.LINE_AA)
    cv2.polylines(canvas, [pts], False, (84, 76, 86), 2, lineType=cv2.LINE_AA)


# ---------------------------------------------------------------------------
# 6. PLACA SUPERIOR PENDURADA (`Sangue Latino · Secos & Molhados · 1973`)
# ---------------------------------------------------------------------------
def build_secos_banner_assets(badge_path: Path | None) -> dict:
    font_bold = r"C:\Windows\Fonts\segoeuib.ttf"
    font_semi = r"C:\Windows\Fonts\seguisb.ttf"
    f_title = ImageFont.truetype(font_bold, 40)
    f_sub = ImageFont.truetype(font_semi, 24)
    f_lyric = ImageFont.truetype(font_bold, 30)

    badge = None
    if badge_path and badge_path.exists():
        badge = Image.open(badge_path).convert("RGB").resize((94, 94), Image.Resampling.LANCZOS)

    return {"f_title": f_title, "f_sub": f_sub, "f_lyric": f_lyric, "badge": badge}


def draw_secos_top_plaque_1080x1920(
    hd_bgr: np.ndarray,
    banner_assets: dict,
    lyric_text: str,
    step12: int,
    show_lyric: bool = True,
) -> np.ndarray:
    pil = Image.fromarray(cv2.cvtColor(hd_bgr, cv2.COLOR_BGR2RGB))
    dr = ImageDraw.Draw(pil, "RGBA")

    pw, ph = 690, 124
    sway_p = int(round(math.sin(step12 * 0.22) * 1.5))
    px0, py0 = (1080 - pw) // 2 + sway_p, 64
    pin_l, pin_r = px0 + 136, px0 + pw - 44

    dr.line([(pin_l, 0), (pin_l, py0)], fill=(32, 28, 24, 190), width=3)
    dr.line([(pin_r, 0), (pin_r, py0)], fill=(32, 28, 24, 190), width=3)
    dr.rectangle([px0 + 6, py0 + 8, px0 + pw + 6, py0 + ph + 8], fill=(16, 14, 12, 118))
    dr.rectangle([px0, py0, px0 + pw, py0 + ph], fill=(232, 226, 214, 255))
    dr.rectangle([px0, py0, px0 + pw, py0 + 8], fill=(156, 54, 40, 255))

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
        tx = px0 + 132
    else:
        tx = px0 + 28

    dr.text((tx, py0 + 26), "Sangue Latino", fill=(22, 18, 16, 255), font=banner_assets["f_title"])
    dr.text((tx, py0 + 76), "Secos & Molhados · 1973", fill=(142, 48, 36, 255), font=banner_assets["f_sub"])

    if show_lyric and lyric_text:
        lw, lh = 842, 88
        sway_l = int(round(math.sin(step12 * 0.36 + 0.7) * 2.5))
        lx0, ly0 = (1080 - lw) // 2 + sway_l, 208
        dr.rectangle([lx0 + 6, ly0 + 8, lx0 + lw + 6, ly0 + lh + 8], fill=(16, 14, 12, 110))
        dr.rectangle([lx0, ly0, lx0 + lw, ly0 + lh], fill=(236, 231, 220, 255))
        dr.rectangle([lx0, ly0, lx0 + lw, ly0 + 6], fill=(24, 20, 18, 255))

        bbox = dr.textbbox((0, 0), lyric_text, font=banner_assets["f_lyric"])
        tw_t = bbox[2] - bbox[0]
        th_t = bbox[3] - bbox[1]
        dr.text((lx0 + (lw - tw_t) // 2, ly0 + (lh - th_t) // 2 - 4), lyric_text, fill=(20, 16, 15, 255), font=banner_assets["f_lyric"])

    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


# ---------------------------------------------------------------------------
# 7. ANÁLISE DE ÁUDIO (BAIXO HIPNÓTICO, VOZ DO NEY E GANZÁ/VIOLÕES)
# ---------------------------------------------------------------------------
def analyze_secos_audio(audio_path: Path, fps: int, duration_limit: float = 0.0) -> tuple[Path, np.ndarray, np.ndarray, np.ndarray, int]:
    with tempfile.NamedTemporaryFile(suffix="_secos_9x16.wav", delete=False) as temporary:
        tmp_wav = Path(temporary.name)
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

    bass_m = (freqs >= 45) & (freqs <= 185)
    vocal_m = (freqs >= 340) & (freqs <= 3300)
    shaker_m = (freqs >= 4200) & (freqs <= 10500)

    bass_env = np.zeros(total_frames, dtype=np.float32)
    vocal_env = np.zeros(total_frames, dtype=np.float32)
    shaker_env = np.zeros(total_frames, dtype=np.float32)

    for f in range(total_frames):
        center = f * hop
        i0 = max(0, center - win_len // 2)
        chunk = samples[i0 : i0 + win_len]
        if len(chunk) < win_len:
            chunk = np.pad(chunk, (0, win_len - len(chunk)))
        spec = np.abs(np.fft.rfft(chunk * hann))
        bass_env[f] = float(spec[bass_m].mean())
        vocal_env[f] = float(spec[vocal_m].mean())
        shaker_env[f] = float(spec[shaker_m].mean())

    def _norm(arr: np.ndarray, p_lo: float, p_hi: float) -> np.ndarray:
        lo = float(np.percentile(arr, p_lo))
        hi = float(np.percentile(arr, p_hi))
        return np.clip((arr - lo) / max(1e-6, hi - lo), 0.0, 1.0)

    return tmp_wav, _norm(bass_env, 12, 96), _norm(vocal_env, 18, 95), _norm(shaker_env, 18, 96), total_frames


def active_secos_directive(t_sec: float) -> tuple[list[str], str, str, float]:
    last_lyric = "— Secos & Molhados · Sangue Latino (1973) —"
    for t0, t1, singers, style, lyric in VOCAL_AND_LYRIC_MAP:
        if t_sec >= t0:
            last_lyric = lyric
        if t0 <= t_sec <= t1:
            u_p = (t_sec - t0) / max(0.2, t1 - t0)
            return singers, style, lyric, float(np.clip(u_p, 0.0, 1.0))
    return [], "silent", last_lyric, 0.0


def camera_pose_secos(t_sec: float, step12: int, cam_tl: list[tuple[float, float, str, str]]) -> tuple[float, float, float]:
    idx = 0
    for i, (t0, t1, _, _) in enumerate(cam_tl):
        if t0 <= t_sec < t1:
            idx = i
            break
    t0, t1, cname, mode = cam_tl[idx]
    u = float(np.clip((t_sec - t0) / max(0.25, t1 - t0), 0.0, 1.0))
    cx0, cy0, zm0 = CAM_SECOS[cname]

    if mode == "glide" and idx + 1 < len(cam_tl):
        nxt_name = cam_tl[idx + 1][2]
        cx1, cy1, zm1 = CAM_SECOS[nxt_name]
        s = u * u * (3.0 - 2.0 * u)
        cx = cx0 + (cx1 - cx0) * s
        cy = cy0 + (cy1 - cy0) * s
        zm = zm0 + (zm1 - zm0) * s
    else:
        # Câmera de pedestal flutuante TV Cultura 1973 (`pan P90 = 3.12 px/step`)
        float_x = math.sin(t_sec * 0.58) * 0.011
        float_y = math.cos(t_sec * 0.45) * 0.004
        cx = cx0 + float_x
        cy = cy0 + float_y
        zm = zm0 * (1.0 + 0.018 * u) if zm0 > 1.02 else 1.0 + 0.010 * math.sin(t_sec * 0.35)

    cx += pm_jit(step12, 71) * 0.0007
    cy += pm_jit(step12, 72) * 0.0007
    return cx, cy, zm


# ---------------------------------------------------------------------------
# 8. COMPOSITOR DE CADA QUADRO STOP-MOTION 12 FPS ("EM DOIS")
# ---------------------------------------------------------------------------
def prepare_secos_performance(timeline: dict, total_frames: int) -> tuple[dict, dict]:
    fps = float(timeline.get("fps", 24))
    if fps <= 0 or total_frames <= 0:
        raise ValueError("FPS ou duração inválidos.")
    poses = (total_frames + 1) // 2
    visemes, hits, priorities = {}, {}, {}
    cues = next((t.get("itens", []) for t in timeline.get("trilhas", []) if t.get("id") == "performance"), [])
    ordered = sorted(cues, key=lambda c: (bool(c.get("travado") or c.get("origem") == "humano" or c.get("param", {}).get("manual")), c["t0"]))
    for cue in ordered:
        if cue.get("oculto") or cue["t0"] * 24 >= total_frames * fps:
            continue
        start = min(poses - 1, max(0, math.floor(cue["t0"] * 12 / fps + .5)))
        param = cue.get("param", {})
        if cue.get("tipo") == "visema":
            singer, shape = param.get("cantor"), param.get("visema")
            if singer not in ("ney", "joao", "gerson") or shape not in ("X", "A", "B", "C", "D", "E", "F"):
                raise ValueError("Cantor ou visema inválido no rig Secos (use ney, joao ou gerson).")
            end = max(start + 1, math.floor(cue["t1"] * 12 / fps + .5))
            for pose in range(start, min(end, poses)):
                visemes.setdefault(pose, {})[singer] = shape
        elif cue.get("tipo") == "impacto":
            instrument, target, strength = param.get("instrumento"), param.get("personagem", "todos"), param.get("intensidade")
            if instrument not in ("bumbo", "cordas", "caixa") or target not in ("todos", "ney", "joao", "gerson") or not isinstance(strength, (int, float)) or not 0 <= strength <= 1:
                raise ValueError("Movimento do rig Secos inválido.")
            key = f"{instrument}:{target}"
            priority = bool(cue.get("travado") or cue.get("origem") == "humano" or param.get("manual"))
            previous = priorities.get((key, start))
            if previous is None or priority > previous:
                hits.setdefault(key, {})[start] = float(strength)
                priorities[(key, start)] = priority
            elif priority == previous:
                hits[key][start] = max(hits[key][start], float(strength))
    return visemes, hits


def render_secos_frame_12fps(
    step12: int,
    t_sec: float,
    rig_assets: dict,
    banner_assets: dict,
    bass_v: float,
    vocal_v: float,
    shaker_v: float,
    cam_tl: list[tuple[float, float, str, str]],
    show_banners: bool = True,
    performance: tuple[dict, dict] | None = None,
) -> np.ndarray:
    frame = rig_assets["stage_clean"].copy()
    singers, style, lyric_txt, u_phrase = active_secos_directive(t_sec)
    phoneme_vis = pt_lyric_viseme_at_progress(lyric_txt, u_phrase)
    if performance is not None:
        singers = [name for name, shape in performance[0].get(step12, {}).items() if shape not in ("X", "A")]

    guitars_active = t_sec >= 18.8 and style != "outro_chord"
    is_dance_intro = t_sec < 28.8
    is_high = style == "high_sustained"

    # 1. Olhos e Bocas de João Ricardo & Gerson Conrad (`eye-look` acoplado ao cantor ativo + visemas independentes!)
    blink_j = ((step12 + 13) % 56) in (0, 1)
    blink_g = ((step12 + 37) % 60) in (0, 1)
    active_set = set(singers) if singers else {"ney"}
    for ename, is_bl in (("joao", blink_j), ("gerson", blink_g)):
        espec = EYES_SECOS[ename]
        rx, ry = espec["rx_ry"]
        ecol = espec["eye_col"]
        if ename in singers and len(singers) == 1:
            g_dx = 0.0
        else:
            others = [POSITIONS_X_SECOS[s] for s in active_set if s != ename and s in POSITIONS_X_SECOS]
            target_x = sum(others) / len(others) if others else POSITIONS_X_SECOS["ney"]
            g_dx = 2.8 if target_x > POSITIONS_X_SECOS[ename] + 40 else (-2.8 if target_x < POSITIONS_X_SECOS[ename] - 40 else 0.0)
        nod_y = math.sin(step12 * 0.68 + (0.0 if ename == "joao" else 1.4)) * (2.2 * bass_v + 0.8)
        for ex0, ey0 in espec["eyes"]:
            ec = (int(round(ex0 + g_dx + pm_jit(step12, ex0) * 0.3)), int(round(ey0 + nod_y)))
            if is_bl:
                cv2.line(frame, (ec[0] - rx - 1, ec[1]), (ec[0] + rx + 1, ec[1]), ecol, 3, lineType=cv2.LINE_AA)
            else:
                cv2.ellipse(frame, ec, (rx, ry), 0, 0, 360, ecol, -1, lineType=cv2.LINE_AA)

        if performance is not None:
            vis_side = performance[0].get(step12, {}).get(ename, "X")
        elif ename in singers and vocal_v > 0.22:
            vis_side = "B" if vocal_v < 0.34 else ("C" if phoneme_vis == "D" else phoneme_vis)
        else:
            vis_side = "X"
        render_side_musician_mouth(frame, ename, vis_side, dy_nod=nod_y)

    # 2. Violões Rígidos no Pino do Cotovelo (João Ricardo à esquerda + Gerson Conrad à direita!)
    strum_dir_j = 1.0 if (step12 % 2 == 0) else -1.0
    strum_dir_g = 1.0 if ((step12 + 1) % 2 == 0) else -1.0
    if guitars_active:
        amp_j = 5.5 + 8.5 * (0.55 * vocal_v + 0.45 * shaker_v)
        amp_g = 6.0 + 8.5 * (0.50 * vocal_v + 0.50 * shaker_v)
        ang_j = strum_dir_j * amp_j
        ang_g = strum_dir_g * amp_g
    else:
        # Durante a intro de baixo/ganzá (0:00–0:18.8), mãos apoiam c/ levíssimo balanço no pulso do ganzá
        ang_j = math.sin(step12 * 0.52) * (2.2 + 2.0 * shaker_v)
        ang_g = math.cos(step12 * 0.52) * (2.2 + 2.0 * shaker_v)

    def hit(instrument: str, character: str, pose: int) -> float:
        if performance is None:
            return 0.0
        hits = performance[1]
        return hits.get(f"{instrument}:{character}", {}).get(pose, hits.get(f"{instrument}:todos", {}).get(pose, 0.0))

    if performance is not None:
        ang_j = 14.0 * hit("cordas", "joao", step12)
        ang_g = 14.0 * hit("cordas", "gerson", step12)
    draw_secos_strumming_arm_fk(frame, "joao", ang_j, step12)
    draw_secos_strumming_arm_fk(frame, "gerson", ang_g, step12)

    # 3. Braço Esquerdo Expressivo & Dançante do Ney Matogrosso + Oclusão da Braçadeira Vermelha!
    nl_info = rig_assets["ney_left_rgba"]
    if is_dance_intro:
        # Dança sinuosa icônica na introdução de baixo e ganzá!
        ang_nl = 6.0 + math.sin(step12 * 0.56) * (12.0 + 5.0 * bass_v)
    elif is_high and "ney" in singers:
        # Abre dramaticamente o braço em "Assumo os pecados", "Meu sangue latino", "Minh'alma cativa"!
        ang_nl = 11.0 + 7.5 * vocal_v + math.sin(step12 * 0.45) * 3.5
    elif "ney" in singers:
        ang_nl = 3.5 + math.sin(step12 * 0.48) * (7.0 + 4.0 * vocal_v)
    else:
        ang_nl = -2.0 + math.sin(step12 * 0.35) * 2.5

    paste_rotated_rgba_with_paper_shadow(
        frame,
        nl_info["rgba"],
        nl_info["roi"],
        nl_info["pivot_local"],
        ang_nl,
        shadow_offset=(3, 4),
        joint_mask_radius=18,
    )
    # Braçadeira de contas vermelhas por cima da junta!
    ab = rig_assets["ney_armband_fg"]
    abx, aby, abw, abh = ab["roi"]
    ab_alp = (ab["rgba"][:, :, 3:4].astype(np.float32)) / 255.0
    frame[aby : aby + abh, abx : abx + abw] = (
        ab["rgba"][:, :, :3].astype(np.float32) * ab_alp + frame[aby : aby + abh, abx : abx + abw].astype(np.float32) * (1.0 - ab_alp)
    ).astype(np.uint8)

    # 4. Cabeça Kabuki + Penas Altas do Ney Matogrosso no Pino do Pescoço + Visemas em Português!
    blink_ney = ((step12 + 25) % 54) in (0, 1)
    if is_dance_intro:
        head_deg = math.sin(step12 * 0.56) * (4.8 + 2.2 * bass_v)
        vis_ney = "A" if bass_v > 0.78 else "X"
    elif "ney" in singers and vocal_v > 0.14:
        if is_high:
            # Inclina expressivamente a cabeça e a pena nos versos sustentados ("Meu sangue latino...")!
            head_deg = -4.2 - 2.2 * vocal_v + math.sin(step12 * 0.50) * 1.6
            vis_ney = "D" if (vocal_v > 0.55 and phoneme_vis in ("C", "D", "E")) else phoneme_vis
        else:
            head_deg = math.sin(step12 * 0.54) * 3.4 - 1.2 * vocal_v
            vis_ney = "B" if vocal_v < 0.26 else phoneme_vis
        if vis_ney == "D" and (step12 % 5 == 3):
            vis_ney = "E"
    else:
        head_deg = math.sin(step12 * 0.44) * 2.5
        vis_ney = "X"

    if performance is not None:
        vis_ney = performance[0].get(step12, {}).get("ney", "X")
    render_ney_kabuki_head_with_viseme(frame, rig_assets["ney_head_rgba"], head_deg, vis_ney, blink_ney, step12)

    # 5. Braço Direito + Microfone do Ney (na frente do queixo!) + Cabo Contínuo em Bézier!
    nm_info = rig_assets["ney_mic_rgba"]
    if "ney" in singers:
        mic_deg = -1.8 * vocal_v + math.sin(step12 * 0.48) * 0.9
    elif is_dance_intro:
        mic_deg = 4.5 + math.sin(step12 * 0.56 + 1.1) * 2.4
    else:
        mic_deg = 3.5 + math.sin(step12 * 0.30) * 1.0

    draw_ney_mic_cable(frame, nm_info, mic_deg, step12)
    paste_rotated_rgba_with_paper_shadow(
        frame,
        nm_info["rgba"],
        nm_info["roi"],
        nm_info["pivot_local"],
        mic_deg,
        shadow_offset=(2, 3),
        joint_mask_radius=20,
    )

    # 6. Botas Batendo o Baixo Hipnótico no Pino do Calcanhar (`heel_pivot`)!
    for idx_b, bname in enumerate(("joao", "ney_l", "ney_r", "gerson")):
        b_info = rig_assets["boots"][bname]
        sign = b_info["lift_sign"]
        if style == "outro_chord":
            lift_mag = 0.0
        elif bname == "ney_l":
            # Bota esquerda do Ney alterna na dança da intro e nos refrões!
            active_l = is_dance_intro or style in ("chorus_build", "high_sustained")
            up_b = (step12 % 4) == 3
            lift_mag = 0.0 if (not active_l or bass_v > 0.70) else (13.5 * (0.6 + 0.4 * bass_v) if up_b else 0.0)
        else:
            up_b = ((step12 + idx_b) % 4) in (1, 2)
            lift_mag = 0.0 if bass_v > 0.68 else (15.0 * (0.62 + 0.42 * bass_v) if up_b else 0.0)

        if performance is not None:
            character = "ney" if bname.startswith("ney_") else bname
            lift_mag = 0.0 if hit("bumbo", character, step12) else 15.0 * hit("bumbo", character, step12 + 1)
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

    # 7. Câmera TV Cultura 1973 -> 1080x1920 Full HD
    h_raw, w_raw = frame.shape[:2]
    cx_n, cy_n, d_zoom = camera_pose_secos(t_sec, step12, cam_tl)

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

    if show_banners:
        hd = draw_secos_top_plaque_1080x1920(hd, banner_assets, lyric_txt, step12, show_lyric=True)

    flick = 1.0 - (0.014 + 0.013 * pm_jit(step12, 30))
    hd = cv2.convertScaleAbs(hd, alpha=flick, beta=0)
    return hd


# ---------------------------------------------------------------------------
# 9. PROVAS VISUAIS (`--smoke-only`) E RENDERIZAÇÃO COMPLETA MP4
# ---------------------------------------------------------------------------
def save_secos_smoke_proofs(master_path: Path, badge_path: Path | None, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rig_assets = build_secos_marionette_rig(master_path)
    banner_assets = build_secos_banner_assets(badge_path)
    cam_tl = build_secos_1973_camera_timeline(129.2)

    clean_dbg = out_dir / "00_stage_clean_debug.jpg"
    cv2.imwrite(str(clean_dbg), rig_assets["stage_clean"], [cv2.IMWRITE_JPEG_QUALITY, 94])

    states = [
        ("1. INTRO DANCA (00:12)\nBaixo + Ganza · Braco e Pena!",      12.0,  1,  0.85, 0.15, 0.92),
        ("2. CLOSE 1973 (00:38)\nAssumo os pecados... · Corte TV",     37.5,  3,  0.45, 0.88, 0.65),
        ("3. SANGUE LATINO (01:05)\nClose + Cabeca ↑ + Lingua Rosa",   65.5,  2,  0.30, 0.92, 0.45),
        ("4. VOLTA AO TRIO (01:48)\nVioloes FK + Pes no Calcanhar!",  108.5,  5,  0.35, 0.82, 0.68),
    ]

    cards: list[np.ndarray] = []
    saved: list[Path] = [clean_dbg]
    for idx, (label, t_s, st12, bv, vv, sv) in enumerate(states, 1):
        hd = render_secos_frame_12fps(st12, t_s, rig_assets, banner_assets, bv, vv, sv, cam_tl, show_banners=True)
        p = out_dir / f"secos_smoke_{idx}.jpg"
        cv2.imwrite(str(p), hd, [cv2.IMWRITE_JPEG_QUALITY, 94])
        saved.append(p)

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
    sheet_path = out_dir / "08_quadro_secos_9x16_4_estados.jpg"
    cv2.imwrite(str(sheet_path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 94])
    saved.append(sheet_path)
    return saved


def render_secos_video_9x16(
    master_path: Path,
    audio_path: Path,
    output_mp4: Path,
    badge_path: Path | None = None,
    fps: int = 24,
    duration_limit: float = 0.0,
    show_banners: bool = True,
    timeline: dict | None = None,
) -> Path:
    if fps != 24:
        raise ValueError("O rig Secos exige 24 fps com poses em 12 fps.")
    t_start = time.time()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    print("[1/4] Construindo chapa limpa cirúrgica e recortes RGBA do Secos & Molhados (9:16)...", flush=True)
    rig_assets = build_secos_marionette_rig(master_path)
    banner_assets = build_secos_banner_assets(badge_path)

    print("[2/4] Analisando áudio real de 1973 (baixo, voz do Ney e ganzá/violões)...", flush=True)
    tmp_wav, bass_env, vocal_env, shaker_env, total_frames = analyze_secos_audio(audio_path, fps, duration_limit)
    total_sec = total_frames / float(fps)
    cam_tl = build_secos_1973_camera_timeline(total_sec)
    performance = prepare_secos_performance(timeline, total_frames) if timeline is not None else None
    print(f"      Duração alvo: {total_sec:.2f}s ({total_frames} frames @ {fps}fps, atuação stop-motion 12fps 'em dois')", flush=True)

    with tempfile.NamedTemporaryFile(suffix="_secos_9x16_silent.mp4", delete=False) as temporary:
        tmp_silent = Path(temporary.name)
    ff_pipe = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", "1080x1920", "-r", str(fps),
            "-i", "-",
            "-an",
            "-c:v", "libx264", "-threads", "2", "-preset", "fast", "-crf", "18",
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
            sv = float(shaker_env[f_rep : min(total_frames, f_rep + 2)].max())
            cached_hd = render_secos_frame_12fps(
                step12=step12,
                t_sec=t_sec,
                rig_assets=rig_assets,
                banner_assets=banner_assets,
                bass_v=bv,
                vocal_v=vv,
                shaker_v=sv,
                cam_tl=cam_tl,
                show_banners=show_banners,
                performance=performance,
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
    ap = argparse.ArgumentParser(description="Renderizador 9:16 Marionete FK + Papermorph — Secos & Molhados Sangue Latino (1973)")
    ap.add_argument("--master-9x16", default="assets/frames_aprovacao/secos_9x16_banda_de_papel_master.jpg")
    ap.add_argument("--audio", default="inbox/secos_e_molhados_sangue_latino.mp4")
    ap.add_argument("--badge", default="assets/frames_aprovacao/secos_badge_1973.jpg")
    ap.add_argument("--output", default="remakes/secos_9x16_marionete_sangue_latino.mp4")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--duration", type=float, default=0.0)
    ap.add_argument("--timeline", type=Path, help="EDL JSON para visemas e movimentos do trio")
    ap.add_argument("--no-banners", action="store_true")
    ap.add_argument("--smoke-only", action="store_true")
    ap.add_argument("--smoke-dir", default="remakes/_smoke_secos_9x16")
    args = ap.parse_args()

    master_p = Path(args.master_9x16)
    badge_p = Path(args.badge) if args.badge else None

    if args.smoke_only:
        paths = save_secos_smoke_proofs(master_p, badge_p, Path(args.smoke_dir))
        for p in paths:
            print("Saved smoke proof:", p)
        return 0

    render_secos_video_9x16(
        master_path=master_p,
        audio_path=Path(args.audio),
        output_mp4=Path(args.output),
        badge_path=badge_p,
        fps=args.fps,
        duration_limit=args.duration,
        show_banners=not args.no_banners,
        timeline=json.loads(args.timeline.read_text(encoding="utf-8")) if args.timeline else None,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
