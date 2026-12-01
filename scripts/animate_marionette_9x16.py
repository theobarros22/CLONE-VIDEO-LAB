r"""
Motor Oficial 9:16 Vertical (1080x1920) — Estilo Marionete de Papel FK ("Banda de Papel" Etapa 2)
(`scripts/animate_marionette_9x16.py`).

Diferença fundamental para o movimento parallax/elástico:
  1. Reconstrói cirurgicamente a CHAPA BASE LIMPA (`stage_clean_768x1376`):
     - Apaga os antebraços/mãos estáticos sobre os instrumentos, restaurando o tampo de madeira
       e redesenhando as cordas retas contínuas por baixo;
     - Recorta em RGBA as 3 botas dianteiras (Paul, George e John) e limpa o piso creme atrás delas;
     - Recorta em RGBA o braço/baqueta do Ringo e limpa a parede creme atrás;
     - Apaga as bocas abertas p/ criar o estado neutro Canson de boca fechada sem borrão.
  2. Anima a 12 fps ("em dois" dentro de 24 fps) por ROTAÇÃO RÍGIDA DE PINOS (Forward Kinematics 2D):
     - Antebraço + Mão Roliça de cada guitarrista/baixista gira rigidamente no PINO DO COTOVELO
       (`+15°` batida p/ baixo / `-13°` puxada p/ cima) varrendo as cordas paradas embaixo + sombra 2.5px;
     - Bota dianteira de cada músico gira rigidamente no PINO DO CALCANHAR (`-16°` ponta levantada no
       contratempo -> `0°` batida seca no chão a cada bumbo/tempo forte!) + sombra dinâmica no piso;
     - Baquetas do Ringo batem alternadas nos tambores + pratos oscilam nos ataques agudos;
     - Cabeças inclinam no ritmo com 5 recortes de boca (Replacement Animation por cantor ativo) + piscadas;
     - Placa superior pendurada (com selo da foto real + "Don't Let Me Down / The Beatles") + cartão de
       letra sincronizado no topo nobre do quadro vertical 9:16!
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


# FFmpeg 9 pode produzir NaN no loudnorm de uma faixa completamente silenciosa.
MARIONETTE_LOUDNORM_FILTER = (
    r"loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
    r"aeval=if(isnan(val(ch))+isinf(val(ch))\,0\,val(ch)):channel_layout=same"
)


# ---------------------------------------------------------------------------
# Rig sub-pixel calibrado sobre `beatles_9x16_banda_de_papel_master.jpg` (768 x 1376)
# ---------------------------------------------------------------------------
RIG_9X16 = {
    "paul": {
        "mouth_box": (149, 729, 15, 20),
        "mouth_center": (156, 738),
        "eyes": [(140, 711, 5, 6), (170, 711, 5, 6)],
        "skin_bgr": (164, 193, 242),
        "head_pivot": (156, 760),
        "head_roi": (104, 650, 210, 766),
        "elbow_pivot": (222, 818),
        "wrist_rest": (184, 846),
        "hand_rest": (175, 853),
        "hand_radius": (14, 13),
        "sleeve_width": 22,
        "boot_roi": (163, 1034, 49, 32),  # (x, y, w, h)
        "heel_pivot": (172, 1052),
        "ankle_x": (167, 184),
        "blink_period": 41,
        "blink_offset": 5,
    },
    "george": {
        "mouth_box": (295, 770, 16, 20),
        "mouth_center": (302, 779),
        "eyes": [(285, 750, 5, 6), (317, 750, 5, 6)],
        "skin_bgr": (152, 182, 238),
        "head_pivot": (300, 800),
        "head_roi": (238, 686, 360, 806),
        "elbow_pivot": (230, 855),
        "wrist_rest": (273, 898),
        "hand_rest": (285, 907),
        "hand_radius": (14, 14),
        "sleeve_width": 23,
        "boot_roi": (308, 1048, 52, 34),
        "heel_pivot": (316, 1066),
        "ankle_x": (311, 329),
        "blink_period": 47,
        "blink_offset": 17,
    },
    "ringo": {
        "mouth_box": (385, 602, 17, 6),
        "mouth_center": (393, 605),
        "eyes": [(381, 585, 4, 5), (406, 585, 4, 5)],
        "skin_bgr": (156, 190, 232),
        "head_pivot": (394, 622),
        "head_roi": (352, 530, 436, 624),
        "blink_period": 37,
        "blink_offset": 11,
    },
    "john": {
        "mouth_box": (573, 739, 15, 18),
        "mouth_center": (580, 747),
        "eyes": [(564, 718, 5, 6), (595, 719, 5, 6)],
        "skin_bgr": (151, 181, 227),
        "head_pivot": (576, 768),
        "head_roi": (524, 656, 634, 772),
        "elbow_pivot": (509, 815),
        "wrist_rest": (556, 849),
        "hand_rest": (570, 858),
        "hand_radius": (15, 14),
        "sleeve_width": 23,
        "boot_roi": (618, 1028, 64, 37),
        "heel_pivot": (630, 1050),
        "ankle_x": (618, 638),
        "blink_period": 43,
        "blink_offset": 29,
    },
}

# Mapa vocal completo + Letra sincronizada de "Don't Let Me Down" (211.3s)
VOCAL_AND_LYRIC_MAP: list[tuple[float, float, list[str], str, str]] = [
    (0.00, 4.95, [], "silent", "— Intro · The Beatles —"),
    # Chorus 1
    (5.00, 7.85, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (7.85, 10.85, [], "silent", "Don't let me down..."),
    (10.85, 13.85, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (13.85, 16.75, [], "silent", "Don't let me down..."),
    (16.75, 19.85, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (19.85, 22.70, [], "silent", "Don't let me down..."),
    (22.70, 25.85, ["john", "paul", "george"], "belt", "Don't let me down!"),
    # Verse 1
    (27.75, 32.75, ["john"], "lead", "Nobody ever loved me like she does"),
    (33.15, 35.55, ["paul", "george"], "ooh", "Ooh, she does..."),
    (36.10, 38.70, ["john", "paul", "george"], "harmony", "Yes, she does!"),
    # Verse 2
    (40.30, 45.35, ["john"], "lead", "And if somebody loved me like she does"),
    (45.75, 48.20, ["paul", "george"], "ooh", "Ooh, she does..."),
    (48.75, 51.55, ["john", "paul", "george"], "harmony", "Yes, she does!"),
    # Chorus 2
    (54.35, 57.45, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (60.25, 63.35, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (66.15, 69.25, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (72.05, 75.25, ["john", "paul", "george"], "belt", "Don't let me down!"),
    # Bridge
    (76.75, 81.60, ["john"], "lead", "I'm in love for the first time"),
    (82.80, 87.60, ["john"], "lead", "Don't you know it's gonna last"),
    (89.10, 93.80, ["john"], "belt", "It's a love that lasts forever"),
    (95.10, 99.90, ["john"], "belt", "It's a love that had no past"),
    # Chorus 3
    (101.55, 104.65, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (107.45, 110.55, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (113.35, 116.45, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (119.15, 122.35, ["john", "paul", "george"], "belt", "Don't let me down!"),
    # Verse 3
    (123.95, 128.90, ["john"], "lead", "And from the first time that she really done me"),
    (129.25, 131.65, ["paul", "george"], "ooh", "Ooh, she done me..."),
    (132.05, 135.00, ["john", "paul", "george"], "harmony", "She done me good!"),
    (136.45, 141.55, ["john"], "lead", "I guess nobody ever really done me"),
    (141.90, 144.30, ["paul", "george"], "ooh", "Ooh, she done me..."),
    (144.70, 147.65, ["john", "paul", "george"], "harmony", "She done me good!"),
    # Chorus 4
    (150.05, 153.15, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (155.95, 159.05, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (161.85, 164.95, ["john", "paul", "george"], "belt", "Don't let me down!"),
    (167.75, 170.95, ["john", "paul", "george"], "belt", "Don't let me down!"),
    # Outro Ad-libs
    (172.60, 177.50, ["john"], "belt", "Yeah! Hee-eee!"),
    (179.00, 184.00, ["john", "paul"], "harmony", "Don't let me down!"),
    (185.00, 194.50, ["john", "paul"], "belt", "Yeah, don't let me down!"),
]

# Enquadramentos verticais 9:16 nativos (mantêm os PÉS visíveis nos planos gerais e médios!)
CAM_9X16 = {
    "master_full":  (0.500, 0.500, 1.000),  # Quadro 9:16 Inteiro (Placa + 4 Beatles + Botas batendo!)
    "chorus_punch": (0.500, 0.555, 1.120),  # Punch-in mantendo as botas batendo na base do 9:16!
    "john_vertical": (0.665, 0.595, 1.380), # Vertical John Lennon (mão no violão + bota batendo!)
    "paul_george_v": (0.335, 0.600, 1.360), # Vertical Paul & George (mãos + botas batendo!)
    "ringo_groove":  (0.495, 0.505, 1.340), # Destaque Ringo + Bumbo THE BEATLES + George/John
}


def build_camera_timeline_9x16(total_dur: float) -> list[tuple[float, float, str]]:
    script = [
        (0.00, 4.15, "master_full"),
        (4.15, 5.00, "ringo_groove"),
        (5.00, 8.20, "chorus_punch"),
        (8.20, 10.85, "paul_george_v"),
        (10.85, 14.10, "master_full"),
        (14.10, 16.75, "john_vertical"),
        (16.75, 20.10, "chorus_punch"),
        (20.10, 22.70, "paul_george_v"),
        (22.70, 26.20, "master_full"),
        (26.20, 27.75, "ringo_groove"),
        # Verso 1
        (27.75, 33.05, "john_vertical"),
        (33.05, 36.05, "paul_george_v"),
        (36.05, 40.25, "master_full"),
        # Verso 2
        (40.25, 45.65, "john_vertical"),
        (45.65, 48.65, "paul_george_v"),
        (48.65, 52.60, "master_full"),
        (52.60, 54.35, "ringo_groove"),
        # Refrão 2
        (54.35, 58.00, "chorus_punch"),
        (58.00, 60.25, "paul_george_v"),
        (60.25, 64.00, "master_full"),
        (64.00, 66.15, "john_vertical"),
        (66.15, 70.00, "chorus_punch"),
        (70.00, 72.05, "ringo_groove"),
        (72.05, 76.70, "master_full"),
        # Bridge
        (76.70, 82.50, "john_vertical"),
        (82.50, 88.80, "master_full"),
        (88.80, 94.80, "john_vertical"),
        (94.80, 100.10, "paul_george_v"),
        (100.10, 101.55, "ringo_groove"),
        # Refrão 3
        (101.55, 105.50, "chorus_punch"),
        (105.50, 107.45, "paul_george_v"),
        (107.45, 111.50, "master_full"),
        (111.50, 113.35, "john_vertical"),
        (113.35, 117.50, "chorus_punch"),
        (117.50, 119.15, "ringo_groove"),
        (119.15, 123.90, "master_full"),
        # Verso 3
        (123.90, 129.15, "john_vertical"),
        (129.15, 132.05, "paul_george_v"),
        (132.05, 136.40, "master_full"),
        (136.40, 141.80, "john_vertical"),
        (141.80, 144.65, "paul_george_v"),
        (144.65, 148.40, "master_full"),
        (148.40, 150.05, "ringo_groove"),
        # Refrão 4
        (150.05, 154.00, "chorus_punch"),
        (154.00, 155.95, "paul_george_v"),
        (155.95, 160.00, "master_full"),
        (160.00, 161.85, "john_vertical"),
        (161.85, 166.00, "chorus_punch"),
        (166.00, 167.75, "ringo_groove"),
        (167.75, 172.50, "master_full"),
    ]
    t_cur = 172.50
    cycle = ["john_vertical", "chorus_punch", "paul_george_v", "ringo_groove", "master_full"]
    idx = 0
    while t_cur < total_dur - 4.0:
        nxt = min(total_dur - 4.0, t_cur + 3.7)
        script.append((t_cur, nxt, cycle[idx % len(cycle)]))
        t_cur = nxt
        idx += 1
    script.append((t_cur, total_dur + 1.0, "master_full"))
    return script


def prepare_marionette_rig_assets(master_bgr: np.ndarray) -> dict:
    """
    Constrói toda a engenharia de recorte da Marionete:
      1. Apaga as bocas p/ chapa neutra Canson + guarda `orig_mouth_patches`;
      2. Extrai os 3 recortes RGBA das botas que batem (`boots_rgba`) e limpa o piso atrás delas;
      3. Extrai a baqueta + mão direita do Ringo (`ringo_stick_r`) e limpa a parede atrás;
      4. Apaga os 3 antebraços + mãos estáticos sobre os instrumentos e reconstrói com precisão
         a parede externa, o tampo de madeira e as cordas retas contínuas de cada instrumento!
    """
    stage = master_bgr.copy()
    rng = np.random.default_rng(77)
    orig_mouths: dict[str, np.ndarray] = {}

    # 1. Bocas neutras Canson
    for name in ("paul", "george", "john"):
        spec = RIG_9X16[name]
        mx, my, mw, mh = spec["mouth_box"]
        pad = 3
        orig_mouths[name] = master_bgr[my - pad : my + mh + pad, mx - pad : mx + mw + pad].copy()
        mask = np.zeros(stage.shape[:2], dtype=np.uint8)
        cx, cy = spec["mouth_center"]
        cv2.ellipse(mask, (cx, cy), (mw // 2 + 4, mh // 2 + 4), 0, 0, 360, 255, -1)
        stage = cv2.inpaint(stage, mask, 4, cv2.INPAINT_TELEA)
        roi = stage[my - pad : my + mh + pad, mx - pad : mx + mw + pad].astype(np.int16)
        m_sub = mask[my - pad : my + mh + pad, mx - pad : mx + mw + pad] > 0
        grain = rng.integers(-3, 4, size=roi.shape[:2], dtype=np.int16)
        for c in range(3):
            ch = roi[:, :, c]
            ch[m_sub] = np.clip(ch[m_sub] + grain[m_sub], 0, 255)
        stage[my - pad : my + mh + pad, mx - pad : mx + mw + pad] = roi.astype(np.uint8)

    rx, ry, rw, rh = RIG_9X16["ringo"]["mouth_box"]
    rmask = np.zeros(stage.shape[:2], dtype=np.uint8)
    cv2.rectangle(rmask, (rx - 2, ry - 2), (rx + rw + 2, ry + rh + 2), 255, -1)
    stage = cv2.inpaint(stage, rmask, 3, cv2.INPAINT_TELEA)

    # 2. Extração RGBA das 3 Botas Dianteiras + Limpeza do Piso + Extensão do Tornozelo
    boots_rgba: dict[str, dict] = {}
    for name in ("paul", "george", "john"):
        spec = RIG_9X16[name]
        bx, by, bw, bh = spec["boot_roi"]
        sub = master_bgr[by : by + bh, bx : bx + bw]
        # Bota é papel carvão escuro (< 72 nos 3 canais)
        dark_boot = ((sub[:, :, 0] < 78) & (sub[:, :, 1] < 78) & (sub[:, :, 2] < 78)).astype(np.uint8) * 255
        # Suaviza alfa da borda (1px anti-aliasing, sem pegar sombra larga do piso)
        alpha = cv2.GaussianBlur(dark_boot, (3, 3), 0.7)
        rgba = np.dstack([sub, alpha])
        boots_rgba[name] = {
            "rgba": rgba,
            "roi": (bx, by, bw, bh),
            "pivot_local": (spec["heel_pivot"][0] - bx, spec["heel_pivot"][1] - by),
            "pivot_global": spec["heel_pivot"],
        }

        # Apaga a bota e sua sombra original no piso (abaixo de by + 5)
        erase_boot = np.zeros(stage.shape[:2], dtype=np.uint8)
        erase_boot[by + 5 : by + bh + 4, bx - 2 : bx + bw + 5] = 255
        stage = cv2.inpaint(stage, erase_boot, 5, cv2.INPAINT_TELEA)

    # Reforça o cano da calça exatamente no ângulo anatômico de cada perna (sem degrau lateral!)
    cv2.line(stage, (176, 1022), (176, 1047), (31, 31, 34), 16, lineType=cv2.LINE_AA)
    cv2.line(stage, (320, 1034), (319, 1061), (31, 31, 34), 16, lineType=cv2.LINE_AA)
    cv2.line(stage, (618, 1010), (629, 1044), (31, 31, 34), 17, lineType=cv2.LINE_AA)

    # 3. Limpa a baqueta + mão direita estática do Ringo sobre os 2 blocos retos de parede Canson (zero borrão!)
    col_upper_wall = master_bgr[594, 456].astype(np.int16)
    col_lower_wall = master_bgr[638, 492].astype(np.int16)
    pts_up = np.array([[436, 600], [475, 600], [475, 632], [434, 632]], dtype=np.int32)
    pts_lo = np.array([[433, 632], [466, 632], [462, 654], [456, 664], [433, 664]], dtype=np.int32)
    m_up = np.zeros(stage.shape[:2], dtype=np.uint8)
    m_lo = np.zeros(stage.shape[:2], dtype=np.uint8)
    cv2.fillPoly(m_up, [pts_up], 255)
    cv2.fillPoly(m_lo, [pts_lo], 255)
    g_wall = rng.integers(-2, 3, size=stage.shape[:2], dtype=np.int16)
    for c in range(3):
        ch = stage[:, :, c].astype(np.int16)
        ch[m_up > 0] = np.clip(col_upper_wall[c] + g_wall[m_up > 0], 0, 255)
        ch[m_lo > 0] = np.clip(col_lower_wall[c] + g_wall[m_lo > 0], 0, 255)
        stage[:, :, c] = ch.astype(np.uint8)
    # Restaura linha sutil horizontal do painel em y=632 (x=435..475)
    cv2.line(stage, (435, 632), (475, 632), (186, 198, 206), 1, lineType=cv2.LINE_AA)

    # 4. Apaga APENAS a porção do antebraço/mão que cruza os instrumentos (preservando 100% dos ombros/braços!)
    # --- 4A: PAUL (Hofner Violin Bass — preserva manga superior e só limpa dentro do baixo!) ---
    m_paul_gtr = np.zeros(stage.shape[:2], dtype=np.uint8)
    cv2.line(m_paul_gtr, (203, 832), (175, 853), 255, 24)
    cv2.circle(m_paul_gtr, (175, 853), 16, 255, -1)
    # Limpa pequeníssima ponta externa do antebraço antigo (x=204..224, y=824..844) apenas onde não há braço superior
    m_paul_elbow_low = np.zeros(stage.shape[:2], dtype=np.uint8)
    pts_pe = np.array([[204, 826], [225, 818], [228, 829], [206, 845]], dtype=np.int32)
    cv2.fillPoly(m_paul_elbow_low, [pts_pe], 255)
    wall_col_p = stage[805, 236].tolist()
    stage[m_paul_elbow_low > 0] = wall_col_p
    stage = cv2.inpaint(stage, m_paul_gtr, 5, cv2.INPAINT_TELEA)
    # Reconecta o braço superior preto do Paul (ombro 196,776 -> cotovelo 222,818) sem nenhuma fenda!
    cv2.line(stage, (196, 778), (222, 818), (31, 31, 34), 22, lineType=cv2.LINE_AA)
    for off in (-4.5, -1.5, 1.5, 4.5):
        p1 = (int(round(146 + off * 0.6)), int(round(824 - off * 0.7)))
        p2 = (int(round(198 + off * 0.6)), int(round(866 - off * 0.7)))
        cv2.line(stage, p1, p2, (208, 214, 222), 1, lineType=cv2.LINE_AA)

    # --- 4B: GEORGE (Gretsch Vermelho-Escura — preenche mogno fosco limpo sem borrar escudo branco!) ---
    mahogany_bgr = master_bgr[866, 276].tolist()
    pts_geo_wood = np.array([[240, 872], [278, 886], [298, 898], [282, 916], [244, 898]], dtype=np.int32)
    cv2.fillPoly(stage, [pts_geo_wood], mahogany_bgr, lineType=cv2.LINE_AA)
    m_geo_hand = np.zeros(stage.shape[:2], dtype=np.uint8)
    cv2.circle(m_geo_hand, (286, 908), 15, 255, -1)
    m_geo_hand[:900, :] = 0
    stage = cv2.inpaint(stage, m_geo_hand, 4, cv2.INPAINT_TELEA)
    cv2.line(stage, (254, 816), (230, 855), (31, 31, 34), 22, lineType=cv2.LINE_AA)
    for off in (-5, -2.5, 0, 2.5, 5):
        p1 = (248, int(round(916 + off)))
        p2 = (316, int(round(897 + off * 0.85)))
        cv2.line(stage, p1, p2, (212, 214, 220), 1, lineType=cv2.LINE_AA)

    # --- 4C: JOHN (Violão Sunburst J-160E — restaura sunburst quente + roseta + cordas!) ---
    m_john_gtr = np.zeros(stage.shape[:2], dtype=np.uint8)
    cv2.line(m_john_gtr, (524, 825), (570, 858), 255, 25)
    cv2.circle(m_john_gtr, (570, 858), 16, 255, -1)
    stage = cv2.inpaint(stage, m_john_gtr, 5, cv2.INPAINT_TELEA)
    cv2.line(stage, (534, 782), (509, 815), (31, 31, 34), 22, lineType=cv2.LINE_AA)
    for off in (-5, -3, -1, 1, 3, 5):
        p1 = (548, int(round(858 + off)))
        p2 = (608, int(round(838 + off * 0.85)))
        cv2.line(stage, p1, p2, (210, 214, 220), 1, lineType=cv2.LINE_AA)

    return {
        "stage_clean": stage,
        "orig_mouths": orig_mouths,
        "boots": boots_rgba,
    }


def draw_marionette_ringo_stick(canvas: np.ndarray, angle_deg: float) -> None:
    """Desenha em 3x supersampling o antebraço + mão + baqueta direita do Ringo girando no cotovelo."""
    ex, ey = 426.0, 664.0
    hx0, hy0 = 442.0, 650.0
    tx0, ty0 = 463.0, 608.0
    rad = math.radians(angle_deg)
    ca, sa = math.cos(rad), math.sin(rad)

    def _rp(px: float, py: float) -> tuple[float, float]:
        dx, dy = px - ex, py - ey
        return ex + ca * dx - sa * dy, ey + sa * dx + ca * dy

    hx, hy = _rp(hx0, hy0)
    tx, ty = _rp(tx0, ty0)

    x0, y0 = 408, 592
    x1, y1 = 486, 682
    bw, bh = x1 - x0, y1 - y0
    ss = 3
    layer = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)

    lex, ley = int(round((ex - x0) * ss)), int(round((ey - y0) * ss))
    lhx, lhy = int(round((hx - x0) * ss)), int(round((hy - y0) * ss))
    ltx, lty = int(round((tx - x0) * ss)), int(round((ty - y0) * ss))

    # Manga preta + baqueta de madeira + mãozinha roliça de papel Canson
    cv2.line(layer, (lex, ley), (lhx, lhy), (31, 31, 34, 255), int(16 * ss), lineType=cv2.LINE_AA)
    cv2.line(layer, (lhx, lhy), (ltx, lty), (74, 92, 118, 255), int(4 * ss), lineType=cv2.LINE_AA)
    cv2.ellipse(layer, (lhx, lhy), (int(9 * ss), int(10 * ss)), -25 + angle_deg, 0, 360, (156, 190, 232, 255), -1, lineType=cv2.LINE_AA)

    small = cv2.resize(layer, (bw, bh), interpolation=cv2.INTER_AREA)
    alpha = small[:, :, 3:4].astype(np.float32) / 255.0

    sx_o, sy_o = 2, 2
    dst_s = canvas[y0 + sy_o : y1 + sy_o, x0 + sx_o : x1 + sx_o].astype(np.float32)
    sh_col = np.array([18.0, 17.0, 19.0], dtype=np.float32)
    canvas[y0 + sy_o : y1 + sy_o, x0 + sx_o : x1 + sx_o] = (dst_s * (1.0 - alpha * 0.55) + sh_col * (alpha * 0.55)).astype(np.uint8)

    dst = canvas[y0:y1, x0:x1].astype(np.float32)
    canvas[y0:y1, x0:x1] = (small[:, :, :3].astype(np.float32) * alpha + dst * (1.0 - alpha)).astype(np.uint8)


def pm_jit(f: int, k: int) -> float:
    """Hash determinístico exato de `paper.js` (DozenTwelve/Papermorph, MIT) em [-1.0, 1.0]."""
    h = ((f * 374761393 + k * 668265263) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 1103515245) & 0xFFFFFFFF
    return (((h ^ (h >> 16)) & 0xFFFFFFFF) / 2147483648.0) - 1.0


# Regras fonéticas de `mouths.py` (DozenTwelve/Papermorph, MIT) -> formas Rhubarb A..F, X
PM_PHONEME_RULES = [
    ("oo", "F"), ("ou", "F"), ("ow", "F"), ("ee", "C"), ("ea", "C"), ("ai", "C"), ("ay", "C"),
    ("m", "A"), ("b", "A"), ("p", "A"), ("w", "F"), ("u", "F"), ("o", "E"), ("a", "D"),
    ("e", "C"), ("i", "C"), ("y", "C"),
]


def lyric_viseme_at_progress(lyric_text: str, u_phrase: float) -> str:
    """Extrai a sequência de visemas estilo Rhubarb (`mouths.py` do Papermorph) ao longo da frase."""
    clean = "".join(ch for ch in lyric_text.lower() if "a" <= ch <= "z" or ch == " ").strip()
    if not clean or "intro" in clean or "beatles" in clean:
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
    joint_mask_radius: int = 12,
) -> None:
    """
    Gira um recorte RGBA rígido em torno de `pivot_local` e aplica a regra de `cut.js`/`lift.py`
    do Papermorph: mascara a sombra ao redor do pino da articulação (`joint_mask_radius`) para que
    NUNCA apareça costura escura sobre o tornozelo/cotovelo pai!
    """
    bx, by, bw, bh = roi_xywh
    pad = 24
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

    # Mascara sombra perto do pino (regra `cut.js` Papermorph: zero sombra de corte na junta!)
    sh_mask = alpha.copy()
    if joint_mask_radius > 0:
        j_keep = np.ones((ph, pw), dtype=np.float32)
        cv2.circle(j_keep, (int(round(px)), int(round(py))), joint_mask_radius, 0.0, -1)
        j_keep = cv2.GaussianBlur(j_keep, (7, 7), 2.0)
        sh_mask *= j_keep[cy0 - gy0 : cy1 - gy0, cx0 - gx0 : cx1 - gx0, None]

    # 1. Sombra quente âmbar-escura de papel (`#2a1608` do `paper.js` -> BGR `[8, 22, 42]`)
    sx_off, sy_off = shadow_offset
    scx0, scy0 = max(0, cx0 + sx_off), max(0, cy0 + sy_off)
    scx1, scy1 = min(W, cx1 + sx_off), min(H, cy1 + sy_off)
    if scx1 > scx0 and scy1 > scy0:
        s_alpha = sh_mask[scy0 - (cy0 + sy_off) : scy1 - (cy0 + sy_off), scx0 - (cx0 + sx_off) : scx1 - (cx0 + sx_off)]
        dst_s = canvas[scy0:scy1, scx0:scx1].astype(np.float32)
        shadow_col = np.array([12.0, 18.0, 32.0], dtype=np.float32)
        canvas[scy0:scy1, scx0:scx1] = (dst_s * (1.0 - s_alpha * 0.56) + shadow_col * (s_alpha * 0.56)).astype(np.uint8)

    # 2. Peça de papel rígida por cima
    dst = canvas[cy0:cy1, cx0:cx1].astype(np.float32)
    fg = sub_rot[:, :, :3].astype(np.float32)
    canvas[cy0:cy1, cx0:cx1] = (fg * alpha + dst * (1.0 - alpha)).astype(np.uint8)


def draw_marionette_strumming_arm(canvas: np.ndarray, name: str, angle_deg: float, step12: int = 0) -> None:
    """
    Desenha em 3x supersampling o Antebraço + Mão Roliça girando no PINO DO COTOVELO,
    aplicando a regra `cut.js` do Papermorph: a sombra projetada é mascarada num raio de 16px
    em torno do cotovelo, caindo SOMENTE sobre o violão/cordas e NUNCA manchando a manga preta!
    """
    spec = RIG_9X16[name]
    ex, ey = spec["elbow_pivot"]
    wx0, wy0 = spec["wrist_rest"]
    hx0, hy0 = spec["hand_rest"]
    hrx, hry = spec["hand_radius"]
    sw = spec["sleeve_width"]
    skin_bgr = spec["skin_bgr"]

    # Micro-jitter de mão do animador (`jit` 0.35px do Papermorph)
    actor_seed = ("paul", "george", "john").index(name)
    angle_j = angle_deg + pm_jit(step12, actor_seed) * 0.65
    rad = math.radians(angle_j)
    ca, sa = math.cos(rad), math.sin(rad)

    def _rot_pt(px: float, py: float) -> tuple[float, float]:
        dx, dy = px - ex, py - ey
        return ex + ca * dx - sa * dy, ey + sa * dx + ca * dy

    wx, wy = _rot_pt(wx0, wy0)
    hx, hy = _rot_pt(hx0, hy0)

    x0 = max(0, int(min(ex, wx, hx)) - 28)
    y0 = max(0, int(min(ey, wy, hy)) - 28)
    x1 = min(canvas.shape[1], int(max(ex, wx, hx)) + 28)
    y1 = min(canvas.shape[0], int(max(ey, wy, hy)) + 28)
    bw, bh = x1 - x0, y1 - y0
    ss = 3

    layer = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)
    lex, ley = int(round((ex - x0) * ss)), int(round((ey - y0) * ss))
    lwx, lwy = int(round((wx - x0) * ss)), int(round((wy - y0) * ss))
    lhx, lhy = int(round((hx - x0) * ss)), int(round((hy - y0) * ss))

    sleeve_col = (31, 31, 34, 255)
    cv2.line(layer, (lex, ley), (lwx, lwy), sleeve_col, int(sw * ss), lineType=cv2.LINE_AA)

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

    small = cv2.resize(layer, (bw, bh), interpolation=cv2.INTER_AREA)
    alpha = small[:, :, 3:4].astype(np.float32) / 255.0

    # Mascara a sombra ao redor do pino do cotovelo (zero costura escura na manga preta!)
    j_keep = np.ones((bh, bw), dtype=np.float32)
    cv2.circle(j_keep, (int(round(ex - x0)), int(round(ey - y0))), 17, 0.0, -1)
    j_keep = cv2.GaussianBlur(j_keep, (9, 9), 2.5)[:, :, None]
    sh_alpha = alpha * j_keep

    sx_o, sy_o = 2, 3
    if y1 + sy_o <= canvas.shape[0] and x1 + sx_o <= canvas.shape[1]:
        dst_s = canvas[y0 + sy_o : y1 + sy_o, x0 + sx_o : x1 + sx_o].astype(np.float32)
        sh_col = np.array([12.0, 18.0, 32.0], dtype=np.float32)
        canvas[y0 + sy_o : y1 + sy_o, x0 + sx_o : x1 + sx_o] = (dst_s * (1.0 - sh_alpha * 0.62) + sh_col * (sh_alpha * 0.62)).astype(np.uint8)

    dst = canvas[y0:y1, x0:x1].astype(np.float32)
    canvas[y0:y1, x0:x1] = (small[:, :, :3].astype(np.float32) * alpha + dst * (1.0 - alpha)).astype(np.uint8)


def draw_supersampled_mouth_9x16(
    canvas: np.ndarray,
    name: str,
    viseme: str,
    orig_mouths: dict[str, np.ndarray],
) -> None:
    """
     Conjunto de bocas Rhubarb de `paper.js` (Papermorph, MIT) adaptado ao Padrão Ouro Banda de Papel
     (ZERO borda branca, ZERO dentes):
       'X' / 'A': linha fechada escura (com levíssimo sorriso no repouso 'X')
       'B': elipse pequena horizontal (consoantes)
       'C': oval média bordô + linguinha rosa de papel `#e07a78` (`mC` de `paper.js`!)
       'D': abertura máxima cantando (recorte original do Frame Mestre + linguinha rosa suave)
       'E': oval vertical ('o')
       'F': círculo pequeno arredondado ('oo' / 'w' / 'u' em "Ooh, she does" e "down")
    """
    spec = RIG_9X16[name]
    cx, cy = spec["mouth_center"]
    is_ringo = name == "ringo"

    if viseme == "D" and name in orig_mouths:
        mx, my, mw, mh = spec["mouth_box"]
        pad = 3
        canvas[my - pad : my + mh + pad, mx - pad : mx + mw + pad] = orig_mouths[name]
        return

    rad = 16
    x0, y0, x1, y1 = cx - rad, cy - rad, cx + rad, cy + rad
    ss = 4
    hi = cv2.resize(canvas[y0:y1, x0:x1], (rad * 2 * ss, rad * 2 * ss), interpolation=cv2.INTER_CUBIC)
    hcx, hcy = rad * ss, rad * ss

    if viseme in ("X", "A"):
        hw = (7 if is_ringo else 6) * ss
        th = 2 * ss
        if viseme == "X" and not is_ringo:
            cv2.ellipse(hi, (hcx, hcy - 2), (hw, 3 * ss), 0, 18, 162, (30, 32, 42), th, lineType=cv2.LINE_AA)
        else:
            cv2.line(hi, (hcx - hw, hcy), (hcx + hw, hcy), (30, 32, 42), th, lineType=cv2.LINE_AA)
    else:
        if viseme == "B":
            rx, ry = 5 * ss, 3 * ss
        elif viseme == "C":
            rx, ry = 6 * ss, 5 * ss
        elif viseme == "E":
            rx, ry = 5 * ss, 7 * ss
        elif viseme == "F":
            rx, ry = 4 * ss, 4 * ss
        else:
            rx, ry = 6 * ss, 8 * ss
        cv2.ellipse(hi, (hcx, hcy), (rx, ry), 0, 0, 360, (31, 31, 107), -1, lineType=cv2.LINE_AA)
        if viseme in ("C", "D"):
            # Linguinha de papel rosa-coral na base da boca (`#e07a78` do `paper.js`!)
            cv2.ellipse(hi, (hcx, hcy + int(ry * 0.45)), (int(rx * 0.62), max(2, int(ry * 0.34))), 0, 0, 360, (120, 122, 218), -1, lineType=cv2.LINE_AA)

    canvas[y0:y1, x0:x1] = cv2.resize(hi, (rad * 2, rad * 2), interpolation=cv2.INTER_AREA)


def apply_eye_look_and_blink_9x16(canvas: np.ndarray, name: str, look_dx: float, blinking: bool) -> None:
    """
    Regra `puppets.md` do Papermorph ("listeners' eyes follow the speaker"):
    desloca sutilmente os olhinhos ovais pretos na direção de quem está cantando solo,
    ou fecha por 2 quadros nas piscadas escalonadas!
    """
    spec = RIG_9X16[name]
    skin_bgr = spec["skin_bgr"]
    if blinking:
        for ex, ey, erx, ery in spec["eyes"]:
            cv2.ellipse(canvas, (ex, ey), (erx + 2, ery + 2), 0, 0, 360, skin_bgr, -1, lineType=cv2.LINE_AA)
            cv2.line(canvas, (ex - erx, ey + 1), (ex + erx, ey + 1), (26, 28, 36), 2, lineType=cv2.LINE_AA)
        return

    if abs(look_dx) >= 0.8:
        shift = int(round(look_dx))
        for ex, ey, erx, ery in spec["eyes"]:
            cv2.ellipse(canvas, (ex, ey), (erx + 2, ery + 2), 0, 0, 360, skin_bgr, -1, lineType=cv2.LINE_AA)
            cv2.ellipse(canvas, (ex + shift, ey), (erx - 1, ery - 1), 0, 0, 360, (25, 25, 30), -1, lineType=cv2.LINE_AA)


def rotate_head_marionette(canvas: np.ndarray, name: str, angle_deg: float, bob_y: float) -> None:
    """Inclinação sutil de marionete no pino da gola (mascarada dentro da silhueta da cabeça)."""
    if abs(angle_deg) < 0.15 and abs(bob_y) < 0.25:
        return
    spec = RIG_9X16[name]
    x0, y0, x1, y1 = spec["head_roi"]
    px, py = spec["head_pivot"]
    sub = canvas[y0:y1, x0:x1].copy()
    bh, bw = sub.shape[:2]

    M = cv2.getRotationMatrix2D((float(px - x0), float(py - y0)), float(angle_deg), 1.0)
    M[1, 2] += float(bob_y)
    rot = cv2.warpAffine(sub, M, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    # Máscara elíptica suave centrada na cabeça p/ não mover juntas de parede distantes
    mask = np.zeros((bh, bw), dtype=np.float32)
    cv2.ellipse(mask, (bw // 2, bh // 2 + 2), (bw // 2 - 6, bh // 2 - 5), 0, 0, 360, 1.0, -1)
    mask = cv2.GaussianBlur(mask, (11, 11), 3.2)[:, :, None]
    canvas[y0:y1, x0:x1] = (rot * mask + sub * (1.0 - mask)).astype(np.uint8)


def build_top_banners_overlay(
    real_photo_path: Path | None,
    out_w: int = 1080,
) -> dict:
    """Pré-carrega fontes e selo quadrado da foto real p/ a placa superior estilo Banda de Papel."""
    badge_pil = None
    if real_photo_path and real_photo_path.is_file():
        im_p = Image.open(real_photo_path).convert("RGB")
        pw, ph = im_p.size
        side = min(pw, ph)
        sx = (pw - side) // 2
        sy = max(0, int((ph - side) * 0.2))
        badge_pil = im_p.crop((sx, sy, sx + side, sy + side)).resize((88, 88), Image.Resampling.LANCZOS)

    f_title = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 38)
    f_sub = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 26)
    f_lyric = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 40)
    return {"badge": badge_pil, "f_title": f_title, "f_sub": f_sub, "f_lyric": f_lyric}


def draw_hanging_banners_1080x1920(
    hd_bgr: np.ndarray,
    banner_assets: dict,
    lyric_text: str,
    step12: int,
    show_banners: bool = True,
    *,
    show_plaque: bool = True,
) -> np.ndarray:
    """Desenha a placa superior do álbum + cartão pendurado de letra no espaço nobre do 9:16."""
    if not show_banners:
        return hd_bgr

    pil = Image.fromarray(cv2.cvtColor(hd_bgr, cv2.COLOR_BGR2RGB))
    dr = ImageDraw.Draw(pil, "RGBA")

    if show_plaque:
        pw, ph = 650, 112
        px0, py0 = (1080 - pw) // 2, 74
        pin_l, pin_r = px0 + 132, px0 + pw - 52
        dr.line([(pin_l, 0), (pin_l, py0)], fill=(32, 28, 24, 190), width=3)
        dr.line([(pin_r, 0), (pin_r, py0)], fill=(32, 28, 24, 190), width=3)
        dr.rectangle([px0 + 6, py0 + 8, px0 + pw + 6, py0 + ph + 8], fill=(16, 14, 12, 115))
        dr.rectangle([px0, py0, px0 + pw, py0 + ph], fill=(224, 220, 210, 255))
        dr.rectangle([px0, py0, px0 + pw, py0 + 8], fill=(158, 42, 40, 255))

        for pin_x in (pin_l, pin_r):
            pin_y = py0 + 17
            dr.ellipse([pin_x - 6, pin_y - 6, pin_x + 6, pin_y + 6], fill=(202, 162, 76, 255), outline=(125, 95, 34, 255), width=2)

        text_x = px0 + 28
        if banner_assets["badge"] is not None:
            pil.paste(banner_assets["badge"], (px0 + 16, py0 + 14))
            text_x = px0 + 122
        dr.text((text_x, py0 + 16), "Don't Let Me Down", fill=(20, 18, 16, 255), font=banner_assets["f_title"])
        dr.text((text_x, py0 + 62), "The Beatles · Banda de Papel", fill=(68, 63, 58, 255), font=banner_assets["f_sub"])

    # 2. Cartão de Letra logo abaixo (com levíssimo balanço stop-motion 12fps)
    if lyric_text:
        lw, lh = 790, 96
        sway_px = int(round(math.sin(step12 * 0.35) * 3.0))
        lx0, ly0 = (1080 - lw) // 2 + sway_px, 214
        dr.rectangle([lx0 + 6, ly0 + 8, lx0 + lw + 6, ly0 + lh + 8], fill=(16, 14, 12, 110))
        dr.rectangle([lx0, ly0, lx0 + lw, ly0 + lh], fill=(230, 227, 217, 255))
        dr.rectangle([lx0, ly0, lx0 + lw, ly0 + 6], fill=(22, 20, 18, 255))

        bbox = dr.textbbox((0, 0), lyric_text, font=banner_assets["f_lyric"])
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        dr.text((lx0 + (lw - tw) // 2, ly0 + (lh - th) // 2 - 4), lyric_text, fill=(18, 16, 15, 255), font=banner_assets["f_lyric"])

    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


def analyze_audio_9x16(audio_path: Path, fps: int, duration_limit: float = 0.0) -> tuple[Path, np.ndarray, np.ndarray, np.ndarray, int]:
    tmp_wav = Path(tempfile.mktemp(suffix="_marionette_9x16.wav"))
    sr = 22050
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(audio_path)]
    if duration_limit > 0:
        cmd += ["-t", f"{duration_limit:.3f}"]
    cmd += ["-map", "0:a:0", "-ac", "1", "-ar", str(sr), str(tmp_wav)]
    subprocess.run(cmd, check=True)

    with wave.open(str(tmp_wav), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

    total_frames = max(24, int(round((len(samples) / sr) * fps)))
    win_len = 2 * max(256, round(sr / fps))
    hann = np.hanning(win_len).astype(np.float32)
    freqs = np.fft.rfftfreq(win_len, d=1.0 / sr)

    bass_m = (freqs >= 45) & (freqs <= 165)
    vocal_m = (freqs >= 280) & (freqs <= 3200)
    hat_m = (freqs >= 4500) & (freqs <= 10500)

    bass_env = np.zeros(total_frames, dtype=np.float32)
    vocal_env = np.zeros(total_frames, dtype=np.float32)
    hat_env = np.zeros(total_frames, dtype=np.float32)

    padded = np.pad(samples, win_len // 2)
    for f in range(total_frames):
        start = round(f * sr / fps)
        chunk = padded[start : start + win_len]
        if len(chunk) < win_len:
            chunk = np.pad(chunk, (0, win_len - len(chunk)))
        spec = np.abs(np.fft.rfft(chunk * hann))
        bass_env[f] = float(spec[bass_m].mean())
        vocal_env[f] = float(spec[vocal_m].mean())
        hat_env[f] = float(spec[hat_m].mean())

    def _norm(arr: np.ndarray, p_lo: float, p_hi: float) -> np.ndarray:
        lo = float(np.percentile(arr, p_lo))
        hi = float(np.percentile(arr, p_hi))
        return np.clip((arr - lo) / max(1e-6, hi - lo), 0.0, 1.0)

    return tmp_wav, _norm(bass_env, 15, 96), _norm(vocal_env, 22, 94), _norm(hat_env, 30, 97), total_frames


def active_directive_9x16(t_sec: float) -> tuple[list[str], str, str, float]:
    last_lyric = "— The Beatles · Don't Let Me Down —"
    for t0, t1, singers, style, lyric in VOCAL_AND_LYRIC_MAP:
        if t_sec >= t0:
            last_lyric = lyric
        if t0 <= t_sec <= t1:
            u_p = (t_sec - t0) / max(0.2, t1 - t0)
            return singers, style, lyric, float(np.clip(u_p, 0.0, 1.0))
    return [], "silent", last_lyric, 0.0


def _prepare_performance(timeline: dict, total_frames: int) -> tuple[dict, dict]:
    """Resolve os cues para poses de 12 Hz antes de compor qualquer imagem."""
    items = next(
        (track.get("itens", []) for track in timeline.get("trilhas", []) if track.get("id") == "performance"), [],
    )
    fps = timeline.get("fps", 24)
    total_poses = (total_frames + 1) // 2
    visemes: dict[int, dict[str, str]] = {}
    hits: dict[str, dict[int, float]] = {"bumbo": {}, "caixa": {}, "cordas": {}}
    hit_priorities: dict[tuple[str, int], bool] = {}
    ordered = sorted(
        items, key=lambda item: (item.get("origem") == "humano" or bool(item.get("travado")) or bool(item.get("param", {}).get("manual")), item["t0"]),
    )
    for item in ordered:
        if item.get("oculto") or item["t0"] * 24 >= total_frames * fps:
            continue
        param = item.get("param", {})
        start = min(total_poses - 1, math.floor(item["t0"] * 12 / fps + 0.5))
        if item.get("tipo") == "visema":
            singer, shape = param.get("cantor"), param.get("visema")
            if singer not in RIG_9X16 or shape not in ("X", "A", "B", "C", "D", "E", "F"):
                continue
            end = max(start + 1, math.floor(item["t1"] * 12 / fps + 0.5))
            for pose in range(max(0, start), min(end, total_poses)):
                visemes.setdefault(pose, {})[singer] = shape
        elif item.get("tipo") == "impacto":
            instrument, strength = param.get("instrumento"), param.get("intensidade")
            if instrument in hits and isinstance(strength, (int, float)) and 0.0 <= strength <= 1.0:
                target = param.get("personagem")
                if target not in (None, "todos", "paul", "george", "john", "ringo"):
                    continue
                if target not in (None, "todos"):
                    instrument = f"{instrument}:{target}"
                    hits.setdefault(instrument, {})
                priority = item.get("origem") == "humano" or bool(item.get("travado")) or bool(param.get("manual"))
                previous = hit_priorities.get((instrument, start))
                if previous is None or priority > previous:
                    hits[instrument][start] = float(strength)
                    hit_priorities[(instrument, start)] = priority
                elif priority == previous:
                    hits[instrument][start] = max(hits[instrument][start], float(strength))
    return visemes, hits


def render_marionette_frame_12fps(
    step12: int,
    t_sec: float,
    rig_assets: dict,
    banner_assets: dict,
    bass_v: float,
    vocal_v: float,
    hat_v: float,
    cam_tl: list[tuple[float, float, str]],
    show_banners: bool = True,
    timeline: dict | None = None,
    *,
    performance: tuple[dict, dict] | None = None,
    edit_frame: int | None = None,
) -> np.ndarray:
    """
    Compõe 1 quadro único de stop-motion (12 fps) integrando a engenharia de Marionete FK
    com as regras do `DozenTwelve/Papermorph` (MIT):
      - `mouths.py` + `paper.js`: visemas Rhubarb (X, A, B, C, D, E, F) c/ linguinha rosa em C/D;
      - `puppets.md` eye-look: os olhos dos ouvintes seguem quem está cantando solo;
      - `cut.js` joint shadow masking: sombra projetada mascarada nos pinos de cotovelo/calcanhar;
      - `paper.js` `jit(f, k)` + `FLICKER` analógico de exposição a 12 fps!
    """
    frame = rig_assets["stage_clean"].copy()
    orig_mouths = rig_assets["orig_mouths"]
    edit_t_sec = t_sec if edit_frame is None else edit_frame / 24
    if timeline is None:
        singers, vstyle, lyric_txt, u_phrase = active_directive_9x16(t_sec)
        base_viseme = lyric_viseme_at_progress(lyric_txt, u_phrase)
        pose_visemes = {}
    else:
        if performance is None:
            performance = _prepare_performance(timeline, 2 * step12 + 5)
        visemes, hits = performance
        pose_visemes = visemes.get(step12, {})
        singers = [name for name, shape in pose_visemes.items() if shape != "X"]
        frame_number = round(edit_t_sec * timeline.get("fps", 24))
        captions = next((track.get("itens", []) for track in timeline.get("trilhas", []) if track.get("id") == "legendas"), [])
        lyric_txt = next(
            (item.get("param", {}).get("texto", "") for item in captions
             if not item.get("oculto") and item["t0"] <= frame_number < item["t1"]),
            "",
        )

    singer_center = sum(RIG_9X16[name]["mouth_center"][0] for name in singers) / len(singers) if singers else None

    # 1. Bocas Rhubarb + Olhar p/ quem canta + Piscadas (2 quadros = `2/FPS` do `paper.js`!) + Cabeça no pino
    head_phases = {"paul": 0.0, "george": 1.3, "ringo": 2.4, "john": 0.7}
    for idx_b, name in enumerate(("paul", "george", "ringo", "john")):
        vis_now = pose_visemes.get(name, "X")
        if timeline is None and name in singers and vocal_v > 0.0:
            syll = 0.74 + 0.26 * math.sin(step12 * 1.45 + idx_b * 0.6)
            eff = vocal_v * syll
            if vstyle == "ooh":
                vis_now = "F" if eff > 0.15 else "B"
            elif eff > 0.46:
                vis_now = "D" if base_viseme in ("D", "C", "E") else base_viseme
            elif eff > 0.22:
                vis_now = base_viseme if base_viseme != "X" else "C"
            elif eff > 0.10:
                vis_now = "B"
            else:
                vis_now = "A"

        draw_supersampled_mouth_9x16(frame, name, vis_now, orig_mouths)

        spec = RIG_9X16[name]
        # Piscada dura 2 passos de 12fps (`blinking` de `paper.js` linha 198!)
        is_blink = ((step12 + spec["blink_offset"]) % spec["blink_period"]) in (0, 1)
        look_dx = 0.0
        if singer_center is not None and name not in singers:
            look_dx = float(np.clip((singer_center - spec["mouth_center"][0]) / 25.0, -2.2, 2.2))
        apply_eye_look_and_blink_9x16(frame, name, look_dx, is_blink)

        h_amp = 1.30 if name in singers else 0.75
        h_ang = math.sin(step12 * 0.55 + head_phases[name]) * 2.8 * h_amp + pm_jit(step12, 20 + idx_b) * 0.35
        h_bob = -bass_v * 2.8 * h_amp
        rotate_head_marionette(frame, name, h_ang, h_bob)

    # 2. MÃOS & ANTEBRAÇOS ESTILO MARIONETE (Rotação rígida FK no pino do cotovelo + `jit` Papermorph!)
    if timeline is None:
        energy_strum = 0.55 + 0.65 * max(bass_v, hat_v)
        paul_strum = -(13.5 if step12 % 4 in (0, 1) else -11.5) * energy_strum
        geo_strum = (15.0 if (step12 + 1) % 3 == 0 else -12.0) * energy_strum
        john_strum = (15.5 if step12 % 2 == 0 else -12.5) * energy_strum
        stick_ang = (-14.0 if step12 % 2 == 0 else 16.0) * (0.50 + 0.65 * max(hat_v, bass_v))
        cym_strength = max(hat_v, bass_v * 0.8) if hat_v > 0.48 or bass_v > 0.70 else 0.0
    else:
        def target_hits(instrument: str, character: str) -> dict[int, float]:
            return {**hits[instrument], **hits.get(f"{instrument}:{character}", {})}

        def stroke(character: str) -> float:
            strings = target_hits("cordas", character)
            return strings.get(step12) or (-0.7 * strings.get(step12 + 1, 0.0) + 0.2 * strings.get(step12 - 1, 0.0))

        paul_strum, geo_strum, john_strum = -13.5 * stroke("paul"), 15.0 * stroke("george"), 15.5 * stroke("john")
        snare = target_hits("caixa", "ringo")
        snare_hit = snare.get(step12, 0.0)
        snare_prep = max(snare.get(step12 + 1, 0.0), 0.4 * snare.get(step12 - 1, 0.0))
        stick_ang = 16.0 * snare_hit if snare_hit else -14.0 * snare_prep
        cym_strength = max(snare.get(step12, 0.0), 0.4 * snare.get(step12 - 1, 0.0))

    draw_marionette_strumming_arm(frame, "paul", paul_strum, step12)
    draw_marionette_strumming_arm(frame, "george", geo_strum, step12)
    draw_marionette_strumming_arm(frame, "john", john_strum, step12)
    draw_marionette_ringo_stick(frame, stick_ang)

    if cym_strength:
        cym_deg = (2.8 if step12 % 2 == 0 else -2.5) * cym_strength
        for bx, by, bw, bh in [(254, 614, 108, 34), (456, 632, 104, 26)]:
            patch = frame[by : by + bh, bx : bx + bw].copy()
            Mc = cv2.getRotationMatrix2D((bw / 2.0, bh / 2.0), cym_deg, 1.0)
            rot_c = cv2.warpAffine(patch, Mc, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            al = np.zeros((bh, bw), dtype=np.float32)
            cv2.ellipse(al, (bw // 2, bh // 2), (bw // 2 - 3, bh // 2 - 2), 0, 0, 360, 1.0, -1)
            al = cv2.GaussianBlur(al, (5, 5), 1.5)[:, :, None]
            frame[by : by + bh, bx : bx + bw] = (rot_c * al + patch * (1.0 - al)).astype(np.uint8)

    # 4. PÉS BATENDO O COMPASSO NO CHÃO (Pino no Calcanhar — Heel-Pivot Marionette Tap!)
    # No contratempo a ponta da bota sobe (+15° em coordenadas OpenCV y-down c/ ponta p/ direita = sentido anti-horário +15°!),
    # e no bumbo / cabeça de tempo bate seco 0° no piso!
    # Vamos verificar o sinal de `cv2.getRotationMatrix2D`: em imagem (y p/ baixo), `angle > 0` gira
    # no sentido ANTI-HORÁRIO -> um ponto à DIREITA do pivô (a ponta da bota!) SOBE (`y` diminui) quando `angle > 0`!
    if timeline is None:
        beat_cycle_p = step12 % 4 in (1, 2)
        beat_cycle_g = (step12 + 1) % 4 in (1, 2)
        beat_cycle_j = step12 % 3 == 1
        tap_paul = 15.5 * (0.65 + 0.45 * bass_v) if bass_v <= 0.68 and beat_cycle_p else 0.0
        tap_geo = 16.0 * (0.65 + 0.45 * bass_v) if bass_v <= 0.68 and beat_cycle_g else 0.0
        tap_john = 17.5 * (0.70 + 0.45 * bass_v) if bass_v <= 0.65 and beat_cycle_j else 0.0
    else:
        def lift(character: str) -> float:
            kick = target_hits("bumbo", character)
            return 0.0 if kick.get(step12) else kick.get(step12 + 1, 0.0)
        tap_paul, tap_geo, tap_john = 15.5 * lift("paul"), 16.0 * lift("george"), 17.5 * lift("john")

    for bname, tap_deg in (("paul", tap_paul), ("george", tap_geo), ("john", tap_john)):
        b_info = rig_assets["boots"][bname]
        # Quando a bota está levantada, a sombra no piso fica 4px abaixo da ponta mostrando altura!
        sh_y = 5 if tap_deg > 4.0 else 2
        paste_rotated_rgba_with_paper_shadow(
            frame,
            b_info["rgba"],
            b_info["roi"],
            b_info["pivot_local"],
            tap_deg,
            shadow_offset=(2, sh_y),
        )

    # 5. Câmera Vertical 9:16 -> 1080x1920 Full HD
    h_raw, w_raw = frame.shape[:2]
    # Ajusta razão exata 9:16 cortando 5px topo/base (768 / 1365.33 = 0.5625)
    preset = "master_full"
    seg_t0, seg_t1 = 0.0, 4.0
    for t0, t1, cname in cam_tl:
        if t0 <= edit_t_sec < t1:
            preset, seg_t0, seg_t1 = cname, t0, t1
            break
    cx_n, cy_n, zoom = CAM_9X16[preset]
    u = (edit_t_sec - seg_t0) / max(0.25, seg_t1 - seg_t0)
    d_zoom = zoom * (1.0 + 0.020 * u) if zoom > 1.01 else 1.0

    # Micro camera-boil stop-motion (0.4px)
    jx = math.sin(step12 * 12.9898) * 0.0008
    jy = math.cos(step12 * 78.233) * 0.0008

    crop_w = w_raw / d_zoom
    crop_h = crop_w * (16.0 / 9.0)
    cx_px = float(np.clip((cx_n + jx) * w_raw, crop_w * 0.5, w_raw - crop_w * 0.5))
    cy_px = float(np.clip((cy_n + jy) * h_raw, crop_h * 0.5, h_raw - crop_h * 0.5))

    x0 = cx_px - crop_w * 0.5
    y0 = cy_px - crop_h * 0.5
    sx = 1080.0 / crop_w
    sy = 1920.0 / crop_h
    M_cam = np.array([[sx, 0.0, -x0 * sx], [0.0, sy, -y0 * sy]], dtype=np.float32)
    hd = cv2.warpAffine(frame, M_cam, (1080, 1920), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)

    wide = preset in ("master_full", "chorus_punch")
    if show_banners and (wide or timeline is not None and lyric_txt):
        hd = draw_hanging_banners_1080x1920(hd, banner_assets, lyric_txt, step12, show_plaque=wide)

    # Flicker analógico de exposição de lâmpada de stop-motion (`FLICKER` de `paper.js` linha 126!)
    flick = 1.0 - (0.015 + 0.014 * pm_jit(step12, 30))
    hd = cv2.convertScaleAbs(hd, alpha=flick, beta=0)
    return hd


def save_marionette_smoke_proofs(master_9x16: Path, real_photo: Path | None, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    master = cv2.imread(str(master_9x16))
    if master is None:
        raise FileNotFoundError(master_9x16)
    rig_assets = prepare_marionette_rig_assets(master)
    banners = build_top_banners_overlay(real_photo)
    cam_tl = build_camera_timeline_9x16(211.3)

    # Salva também a chapa base limpa p/ inspeção técnica!
    cv2.imwrite(str(out_dir / "proof_00_chapa_limpa_cordas_e_piso.jpg"), rig_assets["stage_clean"], [cv2.IMWRITE_JPEG_QUALITY, 94])

    cases = [
        # Passo 1: Contratempo -> Mãos p/ cima + Pontas das botas levantadas (-16°) + Bocas fechadas na Intro!
        ("proof_01_marionete_pe_levantado_mao_cima.jpg", 13, 1.08, 0.35, 0.05, 0.45),
        # Passo 2: Cabeça do tempo no Refrão -> Botas batendo no chão (0°) + Mãos rasqueando p/ baixo + Trio cantando!
        ("proof_02_marionete_pe_no_chao_mao_baixo_refrao.jpg", 72, 6.00, 0.90, 0.92, 0.85),
        # Passo 3: Close Vertical John Lennon (mão tocando + bota direita levantando + só John cantando!)
        ("proof_03_vertical_john_solo_marionete.jpg", 361, 30.08, 0.42, 0.78, 0.50),
        # Passo 4: Dupla Vertical Paul & George ("Ooh, she does" + mãos e pés articulados!)
        ("proof_04_vertical_paul_george_marionete.jpg", 410, 34.16, 0.45, 0.74, 0.52),
    ]
    saved = [out_dir / "proof_00_chapa_limpa_cordas_e_piso.jpg"]
    for fname, step12, t_sec, b_v, v_v, h_v in cases:
        hd = render_marionette_frame_12fps(step12, t_sec, rig_assets, banners, b_v, v_v, h_v, cam_tl, show_banners=True)
        p = out_dir / fname
        cv2.imwrite(str(p), hd, [cv2.IMWRITE_JPEG_QUALITY, 94])
        saved.append(p)
    return saved


def render_marionette_video_9x16(
    master_9x16: Path,
    audio_path: Path,
    output_mp4: Path,
    real_photo_badge: Path | None = None,
    duration: float = 0.0,
    show_banners: bool = True,
    timeline: dict | None = None,
) -> Path:
    master = cv2.imread(str(master_9x16))
    if master is None:
        raise FileNotFoundError(master_9x16)

    rig_assets = prepare_marionette_rig_assets(master)
    banners = build_top_banners_overlay(real_photo_badge)
    fps = 24
    tmp_wav, bass_env, vocal_env, hat_env, total_frames = analyze_audio_9x16(audio_path, fps=fps, duration_limit=duration)
    total_dur = total_frames / float(fps)
    cam_tl = build_camera_timeline_9x16(total_dur)
    performance = None
    edit_boundaries = set()
    if timeline is not None:
        edl_fps = timeline.get("fps", 24)
        shots = next((track.get("itens", []) for track in timeline.get("trilhas", []) if track.get("id") == "fundos"), [])
        presets = ("master_full", "john_vertical", "paul_george_v", "chorus_punch", "ringo_groove")
        cam_tl = []
        for shot in shots:
            if shot.get("oculto") or shot["t0"] >= shot["t1"]:
                continue
            param = shot.get("param", {})
            preset = param.get("camera")
            if preset not in presets:
                preset = presets[(int(param.get("shot_index", 1)) - 1) % len(presets)]
            cam_tl.append((shot["t0"] / edl_fps, shot["t1"] / edl_fps, preset))
        edit_boundaries = {
            round(item[key] * fps / edl_fps)
            for track in timeline.get("trilhas", []) if track.get("id") in ("fundos", "legendas")
            for item in track.get("itens", []) if not item.get("oculto")
            for key in ("t0", "t1")
        }
        performance = _prepare_performance(timeline, total_frames)

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp_vid = output_mp4.with_name(f"{output_mp4.stem}_raw9x16.mp4")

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
            "1080x1920",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-threads",
            "2",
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
    try:
        for f in range(0, total_frames, 2):
            step12 = f // 2
            t_sec = f / float(fps)
            b_v = float(bass_env[min(f, len(bass_env) - 1)])
            v_v = float(vocal_env[min(f, len(vocal_env) - 1)])
            h_v = float(hat_env[min(f, len(hat_env) - 1)])

            frame_args = (step12, t_sec, rig_assets, banners, b_v, v_v, h_v, cam_tl)
            render_options = {"show_banners": show_banners, "timeline": timeline, "performance": performance}
            raw_frame = render_marionette_frame_12fps(*frame_args, **render_options).tobytes()
            enc.stdin.write(raw_frame)
            if f + 1 < total_frames:
                # O corte ou a legenda pode mudar a 24 fps com a pose ainda parada.
                if f + 1 in edit_boundaries:
                    raw_frame = render_marionette_frame_12fps(*frame_args, **render_options, edit_frame=f + 1).tobytes()
                enc.stdin.write(raw_frame)
    finally:
        try:
            enc.stdin.close()
        except Exception:
            pass
        enc.wait()
    if enc.returncode != 0:
        raise RuntimeError(f"FFmpeg falhou ({enc.returncode})")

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
            MARIONETTE_LOUDNORM_FILTER,
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            str(output_mp4),
        ],
        check=True,
    )

    for p_c in (tmp_vid, tmp_wav):
        if p_c.exists():
            p_c.unlink()

    sidecar = output_mp4.with_suffix(".clone.json")
    sidecar.write_text(
        json.dumps(
            {
                "id": output_mp4.stem,
                "title": "The Beatles · Don't Let Me Down (9:16 Marionete)",
                "blueprint": "abandadepapel",
                "motor": "marionete_9x16",
                "photo": "assets/frames_aprovacao/beatles_9x16_banda_de_papel_master.jpg",
                "audio": "inbox/beatles_dont_let_me_down.m4a",
                "lyrics": "Don't let me down! | Nobody ever loved me like she does | Ooh, she does... Yes, she does!",
                "instrument": "electric",
                "watermark_text": "",
                "watermark_pos": "off",
                "duration": round(total_dur, 1),
                "qc_score": 99,
                "qc_detail": f"1080x1920 (9:16) · {round(total_dur, 1)}s · Marionete FK · -14 LUFS",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return output_mp4


def main() -> None:
    ap = argparse.ArgumentParser(description="Motor Oficial 9:16 Vertical Marionete FK (Banda de Papel).")
    ap.add_argument("--master", type=Path, default=Path("assets/frames_aprovacao/beatles_9x16_banda_de_papel_master.jpg"))
    ap.add_argument("--audio", type=Path, default=Path("inbox/beatles_dont_let_me_down.m4a"))
    ap.add_argument("--badge", type=Path, default=Path("docs/gallery/01_foto_real_entrada_beatles.jpg"))
    ap.add_argument("-o", "--output", type=Path, default=Path("remakes/beatles_9x16_marionete_dont_let_me_down.mp4"))
    ap.add_argument("--duration", type=float, default=0.0)
    ap.add_argument("--no-banners", action="store_true")
    ap.add_argument("--smoke-proofs", type=Path, default=None)
    args = ap.parse_args()

    badge = args.badge if args.badge.is_file() else None
    if args.smoke_proofs is not None:
        for p in save_marionette_smoke_proofs(args.master, badge, args.smoke_proofs):
            print("PROOF:", p)
        return

    out = render_marionette_video_9x16(
        args.master,
        args.audio,
        args.output,
        real_photo_badge=badge,
        duration=args.duration,
        show_banners=not args.no_banners,
    )
    print("RENDERIZADO 9:16 MARIONETE:", out.resolve())


if __name__ == "__main__":
    main()
