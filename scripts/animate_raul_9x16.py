#!/usr/bin/env python3
"""
ANIMAÇÃO VERTICAL 9:16 ESTILO MARIONETE REAL + PAPERMORPH — RAUL SEIXAS "ALUGA-SE" (1980)
=========================================================================================
Motor dedicado ao 4º projeto oficial do Padrão Ouro "Banda de Papel" (`1080x1920` nativo, 12 fps "em dois"
dentro de container MP4 24 fps), integrando:

  1. Desmembramento Cirúrgico em Camadas Rígidas (`Cutout FK` — Zero Parallax Elástico):
     - Antebraço direito + punho + mão apontando o indicador c/ anel (`raul_right_forearm_rgba`) girando
       no PINO DO COTOVELO `(308, 952)` com cobertura fixa da manga superior (`raul_right_upper_cover`)
       sobre a junta (zero costura no cotovelo!);
     - Mão esquerda roliça no braço da guitarra semi-acústica (`raul_left_hand_rgba`) fazendo vibrato/ataque
       sobre a escala de jacarandá e as 6 cordas retas reconstruídas;
     - Cabeça inteira em papel Canson (boina vermelha + cachos + óculos aviador c/ reflexo + barba) girando
       no PINO DO PESCOÇO `(536, 922)` sobre a parede dupla de Canson reconstruída linha a linha;
     - Duas botas de couro (`boot_l` e `boot_r`) girando no PINO DO CALCANHAR (`(476, 1674)` e `(598, 1674)`)
       com cobertura fixa dos canos das botas sobre o tornozelo e reconstrução em perspectiva exata das
       tábuas do piso de madeira!

  2. Atuação Viva `DozenTwelve/Papermorph` (MIT) + Suporte Completo a `--timeline` EDL:
     - Visemas fonéticos em português estilo Rhubarb (`X, A, B, C, D, E, F` c/ linguinha rosa em `C`/`D`)
       sincronizados verso a verso com as paradas secas (*stop-time*) e refrões explosivos de *"Aluga-se"*;
     - Placa superior pendurada com 2 pinos de latão `tack` (`Aluga-se · Raul Seixas · Abre-te Sésamo (1980)`)
       + cartão de letra sincronizado, sempre livres acima da boina vermelha.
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

try:
    from rig_mask_qc import inspect_alpha
except ImportError:
    from scripts.rig_mask_qc import inspect_alpha


# ---------------------------------------------------------------------------
# 1. GEOMETRIA CALIBRADA EM PIXELS NO FRAME MESTRE 1080x1920
# ---------------------------------------------------------------------------
BOOTS_RAUL = {
    "boot_l": {
        "roi": (320, 1598, 186, 112),
        "heel_global": (476, 1674),
        "lift_sign": -1.0,  # ponta p/ esquerda: ângulo negativo gira horário e levanta a ponta!
        "cut_y": 22,
        "shaft_roi": (396, 1516, 106, 108),
    },
    "boot_r": {
        "roi": (570, 1598, 196, 112),
        "heel_global": (598, 1674),
        "lift_sign": +1.0,  # ponta p/ direita: ângulo positivo gira anti-horário e levanta a ponta!
        "cut_y": 22,
        "shaft_roi": (572, 1516, 108, 108),
    },
}

CAM_RAUL = {
    "master_full":     (0.500, 0.500, 1.00),
    "studio_groove":   (0.495, 0.495, 1.08),
    "verse_point":     (0.455, 0.485, 1.18),
    "chorus_punch":    (0.500, 0.488, 1.22),
    "raul_closeup":    (0.495, 0.472, 1.26),
    "guitar_solo":     (0.545, 0.502, 1.18),
    "boots_stomp":     (0.500, 0.512, 1.10),
}


# ---------------------------------------------------------------------------
# 2. MAPA COMPLETO DE LETRA, PARADAS SECAS E SOLOS ("ALUGA-SE" · 0–150.9s)
# ---------------------------------------------------------------------------
VOCAL_AND_LYRIC_MAP_RAUL: list[tuple[float, float, list[str], str, str]] = [
    (0.0,   3.5,   [],        "drum_intro",     "— Raul Seixas · Aluga-se (1980) —"),
    (3.5,   17.2,  [],        "guitar_solo",    "— Riff Rasgado de Guitarra · Raulzito! —"),
    # Estrofe 1 (Stop-Time: canta seco e a banda explode nas pausas!)
    (17.3,  19.9,  ["raul"],  "verse_stop",     "A solução pro nosso povo eu vou dar"),
    (21.0,  23.6,  ["raul"],  "verse_stop",     "Negócio bom assim ninguém nunca viu"),
    (24.5,  27.0,  ["raul"],  "verse_stop",     "Tá tudo pronto aqui, é só vim pegar!"),
    (27.8,  31.2,  ["raul"],  "scream_build",   "A solução é alugar o Brasil! Uuuuh!"),
    # Refrão 1
    (31.3,  34.2,  ["raul"],  "chorus",         "Nós não vamos pagar nada!"),
    (34.5,  37.2,  ["raul"],  "chorus",         "Nós não vamos pagar nada!"),
    (37.3,  41.2,  ["raul"],  "chorus_free",    "É tudo free! Tá na hora, agora é free!"),
    (41.4,  45.8,  ["raul"],  "chorus",         "Vamo embora, dar lugar pros gringo entrar"),
    (46.0,  52.4,  ["raul"],  "scream_build",   "Esse imóvel tá pra alugar! Aaaah!"),
    # Estrofe 2 (Stop-Time)
    (52.8,  55.6,  ["raul"],  "verse_stop",     "Os estrangeiros, eu sei que eles vão gostar"),
    (56.2,  58.8,  ["raul"],  "verse_stop",     "Tem o Atlântico, tem vista pro mar!"),
    (59.6,  62.4,  ["raul"],  "verse_stop",     "A Amazônia é o jardim do quintal"),
    (63.0,  66.5,  ["raul"],  "scream_build",   "E o dólar deles paga o nosso mingau!"),
    # Refrão 2
    (66.6,  69.5,  ["raul"],  "chorus",         "Nós não vamos pagar nada!"),
    (69.8,  72.5,  ["raul"],  "chorus",         "Nós não vamos pagar nada!"),
    (72.6,  76.6,  ["raul"],  "chorus_free",    "É tudo free! Tá na hora, agora é free!"),
    (76.8,  81.2,  ["raul"],  "chorus",         "Vamo embora, dar lugar pros gringo entrar"),
    (81.4,  87.5,  ["raul"],  "scream_build",   "Pois esse imóvel está pra alugar! Ei!"),
    # Solo Central + Grito "Grande solução!"
    (87.6,  96.2,  [],        "guitar_solo",    "— Solo de Guitarra · Abre-te Sésamo —"),
    (96.3,  98.3,  ["raul"],  "scream_build",   "Grande solução!"),
    (98.4,  100.9, ["raul"],  "scream_build",   "Ui! Ei!"),
    # Refrão 3
    (101.0, 104.0, ["raul"],  "chorus",         "Nós não vamos pagar nada!"),
    (104.3, 107.2, ["raul"],  "chorus",         "Nós não vamos pagar nada!"),
    (107.3, 111.5, ["raul"],  "chorus_free",    "Agora é free! Tá na hora, é tudo free!"),
    (111.6, 116.2, ["raul"],  "chorus",         "Vamo embora, dar lugar pros outro entrar"),
    (116.4, 123.5, ["raul"],  "scream_build",   "Pois esse imóvel tá pra alugar! Aaaah!"),
    # Refrão Final 4 + Clímax
    (123.6, 126.6, ["raul"],  "chorus",         "Nós não vamos pagar nada! Uuuh!"),
    (126.8, 129.6, ["raul"],  "chorus",         "Nós não vamos pagar nada!"),
    (129.7, 134.0, ["raul"],  "chorus_free",    "Agora é free! Tá na hora, é tudo free!"),
    (134.1, 138.6, ["raul"],  "chorus",         "Vamo embora, dar lugar pros gringo entrar"),
    (138.8, 145.0, ["raul"],  "scream_build",   "Está pra alugar, meu Deus! Aaaah!"),
    (145.1, 151.0, ["raul"],  "chorus",         "Nós não vamos pagar nada..."),
]


def build_raul_camera_timeline(total_sec: float) -> list[tuple[float, float, str, str]]:
    return [
        (0.0,   3.5,   "master_full",   "glide"),
        (3.5,   10.5,  "guitar_solo",   "cut"),
        (10.5,  17.3,  "studio_groove", "glide"),
        (17.3,  24.5,  "verse_point",   "cut"),
        (24.5,  31.3,  "raul_closeup",  "glide"),
        (31.3,  41.4,  "chorus_punch",  "cut"),
        (41.4,  52.8,  "master_full",   "cut"),
        (52.8,  59.6,  "verse_point",   "cut"),
        (59.6,  66.6,  "raul_closeup",  "glide"),
        (66.6,  76.8,  "chorus_punch",  "cut"),
        (76.8,  87.6,  "boots_stomp",   "cut"),
        (87.6,  96.2,  "guitar_solo",   "cut"),
        (96.2,  101.0, "raul_closeup",  "cut"),
        (101.0, 111.6, "chorus_punch",  "cut"),
        (111.6, 123.6, "master_full",   "glide"),
        (123.6, 138.8, "chorus_punch",  "cut"),
        (138.8, 145.1, "raul_closeup",  "cut"),
        (145.1, max(152.0, total_sec + 1.0), "master_full", "glide"),
    ]


# ---------------------------------------------------------------------------
# 3. FUNÇÕES PAPERMORPH (`jit`, VISEMAS PT-BR, COMPOSIÇÃO C/ SOMBRA MASCARADA)
# ---------------------------------------------------------------------------
def pm_jit(f: int, k: int) -> float:
    h = ((f * 374761393 + k * 668265263) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 1103515245) & 0xFFFFFFFF
    return (((h ^ (h >> 16)) & 0xFFFFFFFF) / 2147483648.0) - 1.0


PT_PHONEME_RULES = [
    ("ão", "E"), ("õ", "E"), ("ou", "F"), ("ô", "E"), ("ó", "D"),
    ("á", "D"), ("é", "C"), ("ê", "C"), ("í", "B"), ("ú", "F"),
    ("m", "A"), ("b", "A"), ("p", "A"), ("v", "F"), ("f", "F"),
    ("u", "F"), ("o", "E"), ("a", "D"), ("e", "C"), ("i", "B"),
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
    dx_shift: float = 0.0,
    dy_shift: float = 0.0,
    shadow_offset: tuple[int, int] = (2, 3),
    joint_mask_radius: int = 16,
) -> None:
    bx, by, bw, bh = roi_xywh
    pad = 48
    pw, ph = bw + pad * 2, bh + pad * 2
    buf = np.zeros((ph, pw, 4), dtype=np.uint8)
    buf[pad : pad + bh, pad : pad + bw] = rgba

    px, py = pivot_local[0] + pad, pivot_local[1] + pad
    M = cv2.getRotationMatrix2D((float(px), float(py)), float(angle_deg), 1.0)
    M[0, 2] += float(dx_shift)
    M[1, 2] += float(dy_shift)

    # Pré-multiplica alfa para bordas 100% limpas sem halo escuro
    alpha_src = buf[:, :, 3].astype(np.float32) / 255.0
    premult = buf[:, :, :3].astype(np.float32) * alpha_src[:, :, None]
    rot_rgb = cv2.warpAffine(premult, M, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    rot_alp = cv2.warpAffine(alpha_src, M, (pw, ph), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0.0)

    gx0, gy0 = bx - pad, by - pad
    H, W = canvas.shape[:2]
    cx0, cy0 = max(0, gx0), max(0, gy0)
    cx1, cy1 = min(W, gx0 + pw), min(H, gy0 + ph)
    if cx1 <= cx0 or cy1 <= cy0:
        return

    sub_rgb = rot_rgb[cy0 - gy0 : cy1 - gy0, cx0 - gx0 : cx1 - gx0]
    alpha = rot_alp[cy0 - gy0 : cy1 - gy0, cx0 - gx0 : cx1 - gx0, None]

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
        shadow_col = np.array([12.0, 22.0, 38.0], dtype=np.float32)
        canvas[scy0:scy1, scx0:scx1] = (dst_s * (1.0 - s_alpha * 0.46) + shadow_col * (s_alpha * 0.46)).astype(np.uint8)

    dst = canvas[cy0:cy1, cx0:cx1].astype(np.float32)
    canvas[cy0:cy1, cx0:cx1] = np.clip(sub_rgb + dst * (1.0 - alpha), 0, 255).astype(np.uint8)


def composite_static_rgba(canvas: np.ndarray, rgba: np.ndarray, roi_xywh: tuple[int, int, int, int]) -> None:
    bx, by, bw, bh = roi_xywh
    alp = (rgba[:, :, 3:4].astype(np.float32)) / 255.0
    dst = canvas[by : by + bh, bx : bx + bw].astype(np.float32)
    fg = rgba[:, :, :3].astype(np.float32)
    canvas[by : by + bh, bx : bx + bw] = (fg * alp + dst * (1.0 - alp)).astype(np.uint8)


# ---------------------------------------------------------------------------
# 4. CONSTRUÇÃO DA CHAPA LIMPA + PEÇAS RÍGIDAS RGBA VERIFICADAS POR `rig_mask_qc`
# ---------------------------------------------------------------------------
def build_raul_marionette_rig(master_path: Path) -> dict:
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
    qc_report: dict[str, dict] = {}

    # ------------------------------------------------------------------
    # A) BOTAS DE COURO (`boot_l` e `boot_r`) + COBERTURA FIXA DOS CANOS
    #    + RECONSTRUÇÃO EM PERSPECTIVA EXATA DAS TÁBUAS DE MADEIRA!
    # ------------------------------------------------------------------
    boots_rgba: dict[str, dict] = {}
    vanish_x, vanish_y = 540.0, 760.0  # ponto de fuga das tábuas de madeira do palco
    for bname, bspec in BOOTS_RAUL.items():
        bx, by, bw, bh = bspec["roi"]
        sub = raw[by : by + bh, bx : bx + bw].copy()
        # A bota e sua sola são marrom-escuro/preto (Luma < 102), enquanto o piso caramelo tem R > 135, G > 90!
        b_ch, g_ch, r_ch = sub[:, :, 0].astype(int), sub[:, :, 1].astype(int), sub[:, :, 2].astype(int)
        is_boot = (r_ch < 126) & ((r_ch - b_ch) < 58)
        mask = is_boot.astype(np.uint8) * 255
        cut_y = bspec["cut_y"]
        mask[:cut_y, :] = 0
        mask[:, :4] = 0
        mask[:, -4:] = 0
        mask[-3:, :] = 0
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        num_c, lbl_c, st_c, _ = cv2.connectedComponentsWithStats(mask)
        if num_c > 1:
            biggest = 1 + int(np.argmax(st_c[1:, cv2.CC_STAT_AREA]))
            mask = np.where(lbl_c == biggest, 255, 0).astype(np.uint8)
        qc_report[bname] = inspect_alpha(mask)
        mask_soft = cv2.GaussianBlur(mask, (3, 3), 0.7)

        # Camada fixa do cano da bota + barra da calça jeans por cima da dobra do tornozelo!
        sx0, sy0, sw0, sh0 = bspec["shaft_roi"]
        sh_sub = raw[sy0 : sy0 + sh0, sx0 : sx0 + sw0].copy()
        sb, sg, sr = sh_sub[:, :, 0].astype(int), sh_sub[:, :, 1].astype(int), sh_sub[:, :, 2].astype(int)
        # Jeans azul (b > r - 15) ou couro marrom escuro do cano (sr < 122)
        sh_mask = (((sr < 124) & ((sr - sb) < 58)) | (sb > sr - 10)).astype(np.uint8) * 255
        # Suaviza a borda inferior da cobertura (em y = sy0 + sh0 - 10) para fundir com o peito do pé
        sh_mask[-6:, :] = 0
        sh_mask[:, :3] = 0
        sh_mask[:, -3:] = 0
        sh_mask = cv2.GaussianBlur(sh_mask, (5, 5), 1.1)

        hx, hy = bspec["heel_global"]
        boots_rgba[bname] = {
            "rgba": np.dstack([sub, mask_soft]),
            "roi": (bx, by, bw, bh),
            "pivot_local": (float(hx - bx), float(hy - by)),
            "lift_sign": bspec["lift_sign"],
            "shaft_cover": {"rgba": np.dstack([sh_sub, sh_mask]), "roi": (sx0, sy0, sw0, sh0)},
        }

        # Reconstrói as tábuas de madeira sob a metade dianteira da bota combinando inpaint local + sulcos em perspectiva!
        erase_u8 = cv2.dilate(mask, np.ones((15, 15), np.uint8), iterations=1)
        erase_u8[: cut_y + 12, :] = 0
        if bspec["lift_sign"] < 0:
            erase_u8[:, max(0, int(hx - bx) - 10) :] = 0
        else:
            erase_u8[:, : min(bw, int(hx - bx) + 10)] = 0
        full_boot_m = np.zeros(stage.shape[:2], dtype=np.uint8)
        full_boot_m[by : by + bh, bx : bx + bw] = erase_u8
        inp_boot = cv2.inpaint(stage, full_boot_m, 9, cv2.INPAINT_TELEA)[by : by + bh, bx : bx + bw].astype(np.float32)

        y_ref = 1720.0
        ref_row = np.median(raw[1714:1728, :].astype(np.float32), axis=0)
        ref_smooth = cv2.GaussianBlur(ref_row[None, :, :], (31, 1), 0)[0]
        grooves_only = ref_row - ref_smooth  # extrai apenas os sulcos escuros das tábuas!
        plank_patch = inp_boot.copy()
        for ly in range(bh):
            gy = float(by + ly)
            ratio = (y_ref - vanish_y) / max(80.0, gy - vanish_y)
            xs_global = np.arange(bx, bx + bw, dtype=np.float32)
            x_proj = np.clip(vanish_x + (xs_global - vanish_x) * ratio, 0.0, 1079.0)
            x_idx = np.round(x_proj).astype(int)
            plank_patch[ly, :, :] = inp_boot[ly, :, :] + grooves_only[x_idx] * 0.92

        erase_m = (cv2.GaussianBlur(erase_u8, (7, 7), 1.8).astype(np.float32) / 255.0)[:, :, None]
        cur_sub = stage[by : by + bh, bx : bx + bw].astype(np.float32)
        stage[by : by + bh, bx : bx + bw] = np.clip(plank_patch * erase_m + cur_sub * (1.0 - erase_m), 0, 255).astype(np.uint8)

    # ------------------------------------------------------------------
    # B) ANTEBRAÇO DIREITO + PUNHO + DEDO INDICADOR APONTANDO COM ANEL!
    #    (`elbow_pivot = (308, 952)` + `upper_sleeve_cover` cobrindo a dobra!)
    # ------------------------------------------------------------------
    ra_x, ra_y, ra_w, ra_h = 182, 654, 166, 352
    ra_sub = raw[ra_y : ra_y + ra_h, ra_x : ra_x + ra_w].copy()
    # Parede de Canson creme à esquerda do braço (`x = 172..184`) dá a referência exata linha a linha!
    wall_ref_ra = np.median(raw[ra_y : ra_y + ra_h, 172:184].astype(np.float32), axis=1)  # (ra_h, 3)
    diff_ra = np.max(np.abs(ra_sub.astype(np.float32) - wall_ref_ra[:, None, :]), axis=2)

    guard_ra = np.zeros((ra_h, ra_w), dtype=np.uint8)
    cv2.fillPoly(
        guard_ra,
        [np.array([
            [188 - ra_x, 730 - ra_y],
            [248 - ra_x, 658 - ra_y],
            [286 - ra_x, 660 - ra_y],
            [308 - ra_x, 756 - ra_y],
            [338 - ra_x, 916 - ra_y],
            [334 - ra_x, 988 - ra_y],
            [260 - ra_x, 990 - ra_y],
            [218 - ra_x, 860 - ra_y],
        ], np.int32)],
        255,
    )
    # Remove sombra projetada escura fininha na parede (`Luma < 175` mas fora da manga/mão) usando erosão leve + fecho
    b_r, g_r, r_r = ra_sub[:, :, 0].astype(int), ra_sub[:, :, 1].astype(int), ra_sub[:, :, 2].astype(int)
    # Pele pêssego, manga cáqui, anel escuro — exclui a sombra bege escura na parede (onde r-b é ~28 e r está entre 130..185 logo à direita de x=290)
    raw_mask_ra = ((diff_ra > 20.0) & (guard_ra > 0)).astype(np.uint8) * 255
    # Corta na linha diagonal do cotovelo `(308, 952)` para separar antebraço da manga horizontal!
    yy_ra, xx_ra = np.indices((ra_h, ra_w))
    elbow_lx, elbow_ly = 308.0 - ra_x, 952.0 - ra_y
    proj_elbow = (xx_ra - elbow_lx) * 0.76 + (yy_ra - elbow_ly) * 0.65
    forearm_mask = np.where(proj_elbow < 14.0, raw_mask_ra, 0).astype(np.uint8)
    forearm_mask[:, :4] = 0
    forearm_mask[:, -4:] = 0
    forearm_mask[:4, :] = 0
    forearm_mask[-4:, :] = 0
    forearm_mask = cv2.morphologyEx(forearm_mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    forearm_mask = cv2.morphologyEx(forearm_mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    num_ra, lbl_ra, st_ra, _ = cv2.connectedComponentsWithStats(forearm_mask)
    if num_ra > 1:
        big_ra = 1 + int(np.argmax(st_ra[1:, cv2.CC_STAT_AREA]))
        forearm_mask = np.where(lbl_ra == big_ra, 255, 0).astype(np.uint8)
    qc_report["right_forearm"] = inspect_alpha(forearm_mask)

    raul_right_forearm = {
        "rgba": np.dstack([ra_sub, cv2.GaussianBlur(forearm_mask, (3, 3), 0.7)]),
        "roi": (ra_x, ra_y, ra_w, ra_h),
        "pivot_local": (elbow_lx, elbow_ly),
    }

    # Cobertura fixa da manga horizontal superior (`x = 292..406, y = 908..1008`) por cima do pino do cotovelo!
    uc_x, uc_y, uc_w, uc_h = 292, 908, 114, 100
    uc_sub = raw[uc_y : uc_y + uc_h, uc_x : uc_x + uc_w].copy()
    wall_uc = np.median(raw[uc_y : uc_y + uc_h, 172:186].astype(np.float32), axis=1)
    uc_diff = np.max(np.abs(uc_sub.astype(np.float32) - wall_uc[:, None, :]), axis=2)
    yy_uc, xx_uc = np.indices((uc_h, uc_w))
    proj_uc = ((xx_uc + uc_x) - 308.0) * 0.85 + ((yy_uc + uc_y) - 952.0) * 0.52
    uc_mask = ((uc_diff > 22.0) & (proj_uc > 2.0) & ((yy_uc + uc_y) > 914)).astype(np.uint8) * 255
    # Não inclui fios pretos da barba no canto superior direito da ROI (`y < 918`)
    uc_mask[:8, :] = 0
    uc_mask[:, :3] = 0
    uc_mask = cv2.GaussianBlur(uc_mask, (5, 5), 1.1)
    raul_upper_sleeve_cover = {"rgba": np.dstack([uc_sub, uc_mask]), "roi": (uc_x, uc_y, uc_w, uc_h)}

    # Limpa o antebraço direito da chapa `stage` preenchendo com a textura exata da parede de Canson creme!
    erase_ra = cv2.dilate(forearm_mask, np.ones((15, 15), np.uint8), iterations=1)
    erase_ra = np.where(proj_elbow < 8.0, erase_ra, 0).astype(np.uint8)
    # Protege cachos de cabelo do Raul à direita de x=332
    erase_ra[:, max(0, 330 - ra_x) :] = 0
    erase_ra_f = (cv2.GaussianBlur(erase_ra, (7, 7), 1.8).astype(np.float32) / 255.0)[:, :, None]
    wall_tile_ra = np.tile(wall_ref_ra[:, None, :], (1, ra_w, 1))
    # Preserva granulação fininha do papel somando micro-ruído de textura medido na parede
    grain_ra = raw[ra_y : ra_y + ra_h, 170:186].astype(np.float32) - wall_ref_ra[:, None, :]
    grain_tiled = np.tile(grain_ra, (1, (ra_w // 16) + 2, 1))[:, :ra_w, :]
    clean_wall_ra = np.clip(wall_tile_ra + grain_tiled * 0.65, 0, 255)
    cur_ra = stage[ra_y : ra_y + ra_h, ra_x : ra_x + ra_w].astype(np.float32)
    stage[ra_y : ra_y + ra_h, ra_x : ra_x + ra_w] = (clean_wall_ra * erase_ra_f + cur_ra * (1.0 - erase_ra_f)).astype(np.uint8)

    # ------------------------------------------------------------------
    # C) MÃO ESQUERDA NO BRAÇO DA GUITARRA (`raul_left_hand_rgba`)
    #    SOBRE ESCALA DE JACARANDÁ + CORDAS RETAS RECONSTRUÍDAS!
    # ------------------------------------------------------------------
    lh_x, lh_y, lh_w, lh_h = 758, 1050, 106, 98
    lh_sub = raw[lh_y : lh_y + lh_h, lh_x : lh_x + lh_w].copy()
    b_l, g_l, r_l = lh_sub[:, :, 0].astype(int), lh_sub[:, :, 1].astype(int), lh_sub[:, :, 2].astype(int)
    # A mão pêssego tem R > 180 e R - B > 42, bem distinta da escala marrom-escura, parede bege e manga cáqui!
    lh_mask = ((r_l > 172) & ((r_l - b_l) > 42) & ((r_l - g_l) > 16)).astype(np.uint8) * 255
    lh_mask[:3, :] = 0
    lh_mask[-3:, :] = 0
    lh_mask[:, :3] = 0
    lh_mask[:, -3:] = 0
    lh_mask = cv2.morphologyEx(lh_mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    num_lh, lbl_lh, st_lh, _ = cv2.connectedComponentsWithStats(lh_mask)
    if num_lh > 1:
        big_lh = 1 + int(np.argmax(st_lh[1:, cv2.CC_STAT_AREA]))
        lh_mask = np.where(lbl_lh == big_lh, 255, 0).astype(np.uint8)
    qc_report["left_hand"] = inspect_alpha(lh_mask)

    raul_left_hand = {
        "rgba": np.dstack([lh_sub, cv2.GaussianBlur(lh_mask, (3, 3), 0.7)]),
        "roi": (lh_x, lh_y, lh_w, lh_h),
        "pivot_local": (804.0 - lh_x, 1126.0 - lh_y),
    }

    # Reconstrói na chapa `stage` apenas a região exata sob a mão esquerda (`lh_mask`) p/ vibrato limpo sem marcar fora do braço!
    lh_dil = cv2.dilate(lh_mask, np.ones((9, 9), np.uint8))
    full_lh_m = np.zeros(stage.shape[:2], dtype=np.uint8)
    full_lh_m[lh_y : lh_y + lh_h, lh_x : lh_x + lh_w] = lh_dil
    stage_inp_lh = cv2.inpaint(stage, full_lh_m, 7, cv2.INPAINT_TELEA)
    fret_overlay = stage_inp_lh.copy()
    fret_poly = np.array([[750, 1084], [868, 1026], [886, 1060], [768, 1120]], np.int32)
    cv2.fillPoly(fret_overlay, [fret_poly], (44, 52, 68), lineType=cv2.LINE_AA)
    cv2.line(fret_overlay, (750, 1084), (868, 1026), (196, 214, 228), 2, lineType=cv2.LINE_AA)
    cv2.line(fret_overlay, (768, 1120), (886, 1060), (196, 214, 228), 2, lineType=cv2.LINE_AA)
    for s_idx in range(6):
        t_s = (s_idx + 0.6) / 6.2
        p1 = (int(round(750 + 18 * t_s)), int(round(1084 + 36 * t_s)))
        p2 = (int(round(868 + 18 * t_s)), int(round(1026 + 34 * t_s)))
        cv2.line(fret_overlay, p1, p2, (206, 212, 218), 1, lineType=cv2.LINE_AA)
    lh_f = (cv2.GaussianBlur(lh_dil, (5, 5), 1.2).astype(np.float32) / 255.0)[:, :, None]
    stage[lh_y : lh_y + lh_h, lh_x : lh_x + lh_w] = (
        fret_overlay[lh_y : lh_y + lh_h, lh_x : lh_x + lh_w].astype(np.float32) * lh_f
        + stage[lh_y : lh_y + lh_h, lh_x : lh_x + lh_w].astype(np.float32) * (1.0 - lh_f)
    ).astype(np.uint8)

    # ------------------------------------------------------------------
    # D) CABEÇA + BOINA VERMELHA + ÓCULOS AVIADOR + BARBA (`raul_head_rgba`)
    #    GIRANDO NO PINO DO PESCOÇO `(536, 922)`!
    # ------------------------------------------------------------------
    hd_x, hd_y, hd_w, hd_h = 326, 486, 434, 474
    hd_sub = raw[hd_y : hd_y + hd_h, hd_x : hd_x + hd_w].copy()
    # Amostra SOMENTE a faixa direita limpa do painel (`x = 782..834`, 100% livre do braço direito erguido!)
    wall_hd = np.median(raw[hd_y : hd_y + hd_h, 782:834].astype(np.float32), axis=1)
    diff_hd = np.max(np.abs(hd_sub.astype(np.float32) - wall_hd[:, None, :]), axis=2)

    guard_hd = np.zeros((hd_h, hd_w), dtype=np.uint8)
    cv2.fillPoly(
        guard_hd,
        [np.array([
            [350 - hd_x, 620 - hd_y],
            [450 - hd_x, 515 - hd_y],
            [525 - hd_x, 492 - hd_y],
            [620 - hd_x, 530 - hd_y],
            [718 - hd_x, 625 - hd_y],
            [750 - hd_x, 780 - hd_y],
            [726 - hd_x, 895 - hd_y],
            [638 - hd_x, 938 - hd_y],
            [536 - hd_x, 948 - hd_y],
            [434 - hd_x, 934 - hd_y],
            [356 - hd_x, 868 - hd_y],
            [334 - hd_x, 756 - hd_y],
        ], np.int32)],
        255,
    )
    hd_mask = ((diff_hd > 24.0) & (guard_hd > 0)).astype(np.uint8) * 255
    # Garante preenchimento 100% sólido no interior do rosto/óculos/barba
    cv2.ellipse(hd_mask, (536 - hd_x, 750 - hd_y), (145, 165), 0, 0, 360, 255, -1)
    # Exclui ombros cáqui abaixo de y=906 nas laterais (`x < 438` ou `x > 632`) e abaixo de y=950 no centro
    yy_hd, xx_hd = np.indices((hd_h, hd_w))
    gy_hd, gx_hd = yy_hd + hd_y, xx_hd + hd_x
    shoulder_excl = ((gy_hd > 904) & ((gx_hd < 438) | (gx_hd > 632))) | (gy_hd > 950)
    hd_mask[shoulder_excl] = 0
    hd_mask[:4, :] = 0
    hd_mask[-4:, :] = 0
    hd_mask[:, :4] = 0
    hd_mask[:, -4:] = 0
    hd_mask = cv2.morphologyEx(hd_mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    num_hd, lbl_hd, st_hd, _ = cv2.connectedComponentsWithStats(hd_mask)
    if num_hd > 1:
        big_hd = 1 + int(np.argmax(st_hd[1:, cv2.CC_STAT_AREA]))
        hd_mask = np.where(lbl_hd == big_hd, 255, 0).astype(np.uint8)
    qc_report["head_beret"] = inspect_alpha(hd_mask)

    # Limpa 100% do traço bordô + sombra original da boca dentro da abertura da barba (`x=500..572, y=821..839`)!
    skin_patch = raw[814:820, 516:556]
    skin_bgr = tuple(int(v) for v in np.median(skin_patch.reshape(-1, 3), axis=0))
    mx_l, my_l = 536 - hd_x, 830 - hd_y
    cv2.ellipse(hd_sub, (mx_l, my_l - 2), (38, 12), 0, 0, 360, skin_bgr, -1, lineType=cv2.LINE_AA)

    raul_head_rgba = {
        "rgba": np.dstack([hd_sub, cv2.GaussianBlur(hd_mask, (3, 3), 0.7)]),
        "roi": (hd_x, hd_y, hd_w, hd_h),
        "pivot_local": (536.0 - hd_x, 922.0 - hd_y),
        "mouth_local": (mx_l, my_l),
        "skin_bgr": skin_bgr,
        "lens_l_local": (472 - hd_x, 742 - hd_y),
        "lens_r_local": (600 - hd_x, 742 - hd_y),
    }

    # Limpa a cabeça/boina/cachos + sombra projetada na chapa `stage` usando a parede limpa `x = 782..834`!
    erase_hd = cv2.dilate(hd_mask, np.ones((27, 27), np.uint8), iterations=1)
    erase_hd[max(0, 894 - hd_y) :, :] = 0
    erase_hd_f = (cv2.GaussianBlur(erase_hd, (9, 9), 2.2).astype(np.float32) / 255.0)[:, :, None]
    wall_tile_hd = np.tile(wall_hd[:, None, :], (1, hd_w, 1))
    grain_hd = raw[hd_y : hd_y + hd_h, 782:814].astype(np.float32) - wall_hd[:, None, :]
    grain_hd_tiled = np.tile(grain_hd, (1, (hd_w // 32) + 2, 1))[:, :hd_w, :]
    clean_wall_hd = np.clip(wall_tile_hd + grain_hd_tiled * 0.55, 0, 255)
    cur_hd = stage[hd_y : hd_y + hd_h, hd_x : hd_x + hd_w].astype(np.float32)
    stage[hd_y : hd_y + hd_h, hd_x : hd_x + hd_w] = (clean_wall_hd * erase_hd_f + cur_hd * (1.0 - erase_hd_f)).astype(np.uint8)

    return {
        "stage_clean": stage,
        "boots": boots_rgba,
        "right_forearm": raul_right_forearm,
        "upper_sleeve_cover": raul_upper_sleeve_cover,
        "left_hand": raul_left_hand,
        "head": raul_head_rgba,
        "qc_report": qc_report,
    }


# ---------------------------------------------------------------------------
# 5. RENDERIZAÇÃO DA CABEÇA + ÓCULOS AVIADOR + VISEMAS RHUBARB/PAPERMORPH
# ---------------------------------------------------------------------------
def render_raul_head_with_viseme(
    canvas: np.ndarray,
    head_info: dict,
    head_deg: float,
    head_bob_y: float,
    viseme: str,
    step12: int,
) -> None:
    rgba = head_info["rgba"].copy()
    rgb = rgba[:, :, :3].copy()
    mx, my = head_info["mouth_local"]

    maroon = (34, 28, 108)       # bordô escuro `#6c1c22` (sem borda branca!)
    lip_line = (32, 34, 72)      # sorriso fechado sutil
    tongue_bgr = (122, 126, 228) # linguinha rosa de papel `#e47e7a`

    if viseme == "X":
        cv2.ellipse(rgb, (mx, my - 2), (24, 5), 0, 12, 168, lip_line, 4, lineType=cv2.LINE_AA)
    elif viseme == "A":
        cv2.line(rgb, (mx - 22, my), (mx + 22, my), lip_line, 4, lineType=cv2.LINE_AA)
    elif viseme == "B":
        cv2.ellipse(rgb, (mx, my), (18, 7), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
    elif viseme == "C":
        cv2.ellipse(rgb, (mx, my + 1), (22, 10), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
        m_mask = np.zeros(rgb.shape[:2], dtype=np.uint8)
        cv2.ellipse(m_mask, (mx, my + 1), (20, 8), 0, 0, 360, 255, -1)
        t_l = rgb.copy()
        cv2.ellipse(t_l, (mx, my + 7), (13, 5), 0, 0, 360, tongue_bgr, -1, lineType=cv2.LINE_AA)
        rgb[m_mask > 0] = t_l[m_mask > 0]
    elif viseme == "D":
        # Vogal aberta de rock ("Alugaaaar!", "Aaaah!", "Free!") — respeitando a abertura da barba
        cv2.ellipse(rgb, (mx, my + 2), (24, 13), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
        m_mask = np.zeros(rgb.shape[:2], dtype=np.uint8)
        cv2.ellipse(m_mask, (mx, my + 2), (22, 11), 0, 0, 360, 255, -1)
        t_l = rgb.copy()
        cv2.ellipse(t_l, (mx, my + 9), (15, 6), 0, 0, 360, tongue_bgr, -1, lineType=cv2.LINE_AA)
        rgb[m_mask > 0] = t_l[m_mask > 0]
    elif viseme == "E":
        cv2.ellipse(rgb, (mx, my + 1), (17, 11), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)
    else:  # "F" ("Uuuuh!", "Tudo", "Móvel")
        cv2.ellipse(rgb, (mx, my + 1), (12, 9), 0, 0, 360, maroon, -1, lineType=cv2.LINE_AA)

    # Reflexo sutil de estúdio nas lentes escuras dos óculos aviador (desliza levemente com o ângulo da cabeça!)
    glint_shift = int(round(head_deg * 1.4))
    glint_layer = rgb.copy()
    for lx, ly in (head_info["lens_l_local"], head_info["lens_r_local"]):
        p1 = (lx - 22 + glint_shift, ly - 20)
        p2 = (lx - 4 + glint_shift, ly + 18)
        cv2.line(glint_layer, p1, p2, (165, 175, 185), 4, lineType=cv2.LINE_AA)
    cv2.addWeighted(glint_layer, 0.22, rgb, 0.78, 0.0, dst=rgb)

    rgba[:, :, :3] = rgb
    paste_rotated_rgba_with_paper_shadow(
        canvas,
        rgba,
        head_info["roi"],
        head_info["pivot_local"],
        head_deg,
        dy_shift=head_bob_y,
        shadow_offset=(2, 3),
        joint_mask_radius=26,
    )


# ---------------------------------------------------------------------------
# 6. PLACA SUPERIOR PENDURADA (`Aluga-se · Raul Seixas · Abre-te Sésamo (1980)`)
# ---------------------------------------------------------------------------
def build_raul_banner_assets(badge_path: Path | None) -> dict:
    font_bold = r"C:\Windows\Fonts\segoeuib.ttf"
    font_semi = r"C:\Windows\Fonts\seguisb.ttf"
    f_title = ImageFont.truetype(font_bold, 42)
    f_sub = ImageFont.truetype(font_semi, 24)
    f_lyric = ImageFont.truetype(font_bold, 29)

    badge = None
    if badge_path and badge_path.exists():
        badge = Image.open(badge_path).convert("RGB").resize((94, 94), Image.Resampling.LANCZOS)
    return {"f_title": f_title, "f_sub": f_sub, "f_lyric": f_lyric, "badge": badge}


def draw_raul_top_plaque_1080x1920(
    hd_bgr: np.ndarray,
    banner_assets: dict,
    lyric_text: str,
    step12: int,
    show_lyric: bool = True,
) -> np.ndarray:
    pil = Image.fromarray(cv2.cvtColor(hd_bgr, cv2.COLOR_BGR2RGB))
    dr = ImageDraw.Draw(pil, "RGBA")

    pw, ph = 696, 126
    sway_p = int(round(math.sin(step12 * 0.24) * 1.5))
    px0, py0 = (1080 - pw) // 2 + sway_p, 64
    pin_l, pin_r = px0 + 138, px0 + pw - 46

    dr.line([(pin_l, 0), (pin_l, py0)], fill=(36, 28, 22, 195), width=3)
    dr.line([(pin_r, 0), (pin_r, py0)], fill=(36, 28, 22, 195), width=3)
    dr.rectangle([px0 + 6, py0 + 8, px0 + pw + 6, py0 + ph + 8], fill=(24, 16, 10, 118))
    dr.rectangle([px0, py0, px0 + pw, py0 + ph], fill=(244, 237, 223, 255))
    dr.rectangle([px0, py0, px0 + pw, py0 + 9], fill=(186, 38, 36, 255))

    for tx_pin in (pin_l, pin_r):
        ty_pin = py0 + 17
        dr.ellipse([tx_pin - 6, ty_pin - 6, tx_pin + 6, ty_pin + 6], fill=(208, 168, 78, 255), outline=(125, 95, 34, 255), width=2)

    if banner_assets.get("badge") is not None:
        dr.rectangle([px0 + 19, py0 + 19, px0 + 19 + 94, py0 + 19 + 94], fill=(28, 18, 12, 125))
        pil.paste(banner_assets["badge"], (px0 + 16, py0 + 16))
        tx = px0 + 132
    else:
        tx = px0 + 28

    dr.text((tx, py0 + 22), "Aluga-se", fill=(24, 18, 15, 255), font=banner_assets["f_title"])
    dr.text((tx, py0 + 76), "Raul Seixas · Abre-te Sésamo (1980)", fill=(168, 36, 34, 255), font=banner_assets["f_sub"])

    if show_lyric and lyric_text:
        lw, lh = 856, 88
        sway_l = int(round(math.sin(step12 * 0.36 + 0.7) * 2.2))
        lx0, ly0 = (1080 - lw) // 2 + sway_l, 210
        dr.rectangle([lx0 + 6, ly0 + 8, lx0 + lw + 6, ly0 + lh + 8], fill=(24, 16, 10, 110))
        dr.rectangle([lx0, ly0, lx0 + lw, ly0 + lh], fill=(246, 240, 228, 255))
        dr.rectangle([lx0, ly0, lx0 + lw, ly0 + 6], fill=(32, 24, 20, 255))

        bbox = dr.textbbox((0, 0), lyric_text, font=banner_assets["f_lyric"])
        tw_t, th_t = bbox[2] - bbox[0], bbox[3] - bbox[1]
        dr.text((lx0 + (lw - tw_t) // 2, ly0 + (lh - th_t) // 2 - 4), lyric_text, fill=(22, 16, 14, 255), font=banner_assets["f_lyric"])

    return cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)


# ---------------------------------------------------------------------------
# 7. ANÁLISE DE ÁUDIO (BUMBO ROCK, VOZ DO RAUL E GUITARRA RASGADA) + EDL
# ---------------------------------------------------------------------------
def analyze_raul_audio(audio_path: Path, fps: int, duration_limit: float = 0.0) -> tuple[Path, np.ndarray, np.ndarray, np.ndarray, int]:
    with tempfile.NamedTemporaryFile(suffix="_raul_9x16.wav", delete=False) as temporary:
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

    kick_m = (freqs >= 45) & (freqs <= 175)
    vocal_m = (freqs >= 320) & (freqs <= 3200)
    lead_m = (freqs >= 1800) & (freqs <= 6200)

    kick_env = np.zeros(total_frames, dtype=np.float32)
    vocal_env = np.zeros(total_frames, dtype=np.float32)
    lead_env = np.zeros(total_frames, dtype=np.float32)

    for f in range(total_frames):
        center = f * hop
        i0 = max(0, center - win_len // 2)
        chunk = samples[i0 : i0 + win_len]
        if len(chunk) < win_len:
            chunk = np.pad(chunk, (0, win_len - len(chunk)))
        spec = np.abs(np.fft.rfft(chunk * hann))
        kick_env[f] = float(spec[kick_m].mean())
        vocal_env[f] = float(spec[vocal_m].mean())
        lead_env[f] = float(spec[lead_m].mean())

    def _norm(arr: np.ndarray, p_lo: float, p_hi: float) -> np.ndarray:
        lo = float(np.percentile(arr, p_lo))
        hi = float(np.percentile(arr, p_hi))
        return np.clip((arr - lo) / max(1e-6, hi - lo), 0.0, 1.0)

    return tmp_wav, _norm(kick_env, 14, 96), _norm(vocal_env, 16, 95), _norm(lead_env, 18, 96), total_frames


def active_raul_directive(t_sec: float) -> tuple[list[str], str, str, float]:
    last_lyric = "— Raul Seixas · Aluga-se (1980) —"
    for t0, t1, singers, style, lyric in VOCAL_AND_LYRIC_MAP_RAUL:
        if t_sec >= t0:
            last_lyric = lyric
        if t0 <= t_sec <= t1:
            u_p = (t_sec - t0) / max(0.2, t1 - t0)
            return singers, style, lyric, float(np.clip(u_p, 0.0, 1.0))
    return [], "stomp_hit", last_lyric, 0.0


def camera_pose_raul(t_sec: float, step12: int, cam_tl: list[tuple[float, float, str, str]]) -> tuple[float, float, float]:
    idx = 0
    for i, (t0, t1, _, _) in enumerate(cam_tl):
        if t0 <= t_sec < t1:
            idx = i
            break
    t0, t1, cname, mode = cam_tl[idx]
    u = float(np.clip((t_sec - t0) / max(0.25, t1 - t0), 0.0, 1.0))
    cx0, cy0, zm0 = CAM_RAUL[cname]

    if mode == "glide" and idx + 1 < len(cam_tl):
        nxt_name = cam_tl[idx + 1][2]
        cx1, cy1, zm1 = CAM_RAUL[nxt_name]
        s = u * u * (3.0 - 2.0 * u)
        cx = cx0 + (cx1 - cx0) * s
        cy = cy0 + (cy1 - cy0) * s
        zm = zm0 + (zm1 - zm0) * s
    else:
        cx = cx0 + math.sin(t_sec * 0.62) * 0.008
        cy = cy0 + math.cos(t_sec * 0.48) * 0.004
        zm = zm0 * (1.0 + 0.020 * u) if zm0 > 1.02 else 1.0 + 0.008 * math.sin(t_sec * 0.4)

    cx += pm_jit(step12, 81) * 0.0007
    cy += pm_jit(step12, 82) * 0.0007
    return cx, cy, zm


def prepare_raul_performance(timeline: dict, total_frames: int) -> tuple[dict, dict]:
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
        start = min(poses - 1, max(0, math.floor(cue["t0"] * 12 / fps + 0.5)))
        param = cue.get("param", {})
        if cue.get("tipo") == "visema":
            singer, shape = param.get("cantor"), param.get("visema")
            if singer not in ("raul", "john") or shape not in ("X", "A", "B", "C", "D", "E", "F"):
                raise ValueError("Cantor ou visema inválido no rig Raul Seixas.")
            end = max(start + 1, math.floor(cue["t1"] * 12 / fps + 0.5))
            for pose in range(start, min(end, poses)):
                visemes.setdefault(pose, {})["raul"] = shape
        elif cue.get("tipo") == "impacto":
            instrument, target, strength = param.get("instrumento"), param.get("personagem", "todos"), param.get("intensidade")
            if instrument not in ("bumbo", "cordas", "caixa") or target not in ("todos", "raul", "john", "paul", "george") or not isinstance(strength, (int, float)) or not 0 <= strength <= 1:
                raise ValueError("Movimento do rig Raul Seixas inválido.")
            key = f"{instrument}:raul"
            priority = bool(cue.get("travado") or cue.get("origem") == "humano" or param.get("manual"))
            previous = priorities.get((key, start))
            if previous is None or priority > previous:
                hits.setdefault(key, {})[start] = float(strength)
                priorities[(key, start)] = priority
            elif priority == previous:
                hits[key][start] = max(hits[key][start], float(strength))
    return visemes, hits


# ---------------------------------------------------------------------------
# 8. COMPOSITOR DE CADA QUADRO STOP-MOTION 12 FPS ("EM DOIS")
# ---------------------------------------------------------------------------
def render_raul_frame_12fps(
    step12: int,
    t_sec: float,
    rig_assets: dict,
    banner_assets: dict,
    kick_v: float,
    vocal_v: float,
    lead_v: float,
    cam_tl: list[tuple[float, float, str, str]],
    show_banners: bool = True,
    performance: tuple[dict, dict] | None = None,
) -> np.ndarray:
    frame = rig_assets["stage_clean"].copy()
    singers, style, lyric_txt, u_phrase = active_raul_directive(t_sec)
    phoneme_vis = pt_lyric_viseme_at_progress(lyric_txt, u_phrase)
    if performance is not None:
        singers = ["raul"] if performance[0].get(step12, {}).get("raul", "X") not in ("X", "A") else []

    def hit(inst: str, pose: int) -> float:
        if performance is None:
            return 0.0
        return performance[1].get(f"{inst}:raul", {}).get(pose, 0.0)

    # 1. Antebraço Direito + Mão Apontando o Indicador (Pino no Cotovelo + Cobertura da Manga!)
    ra_info = rig_assets["right_forearm"]
    if performance is not None:
        h_c = max(hit("cordas", step12), hit("caixa", step12))
        ang_ra = -9.5 * h_c + math.sin(step12 * 0.52) * 2.2
    elif style == "verse_stop":
        # Nas frases secas ("A solução pro nosso povo eu vou dar!"), Raul aponta enfaticamente nas sílabas!
        ang_ra = math.sin(step12 * 0.92) * (5.5 + 4.5 * vocal_v) - 2.0 * vocal_v
    elif style in ("chorus", "chorus_free", "scream_build"):
        # No refrão ("Nós não vamos pagar nada! É tudo free!"), sacode o braço no pulso do rock!
        swing = 1.0 if (step12 % 2 == 0) else -0.85
        ang_ra = swing * (4.8 + 5.2 * max(kick_v, vocal_v))
    elif style == "guitar_solo":
        ang_ra = math.sin(step12 * 0.75) * (4.2 + 4.5 * lead_v)
    else:
        # Nas pancadas secas da banda entre versos ("BAM-BAM!"), dá um golpe firme!
        ang_ra = -7.5 * kick_v + math.sin(step12 * 0.45) * 1.8

    paste_rotated_rgba_with_paper_shadow(
        frame,
        ra_info["rgba"],
        ra_info["roi"],
        ra_info["pivot_local"],
        ang_ra,
        shadow_offset=(3, 4),
        joint_mask_radius=20,
    )
    composite_static_rgba(frame, rig_assets["upper_sleeve_cover"]["rgba"], rig_assets["upper_sleeve_cover"]["roi"])

    # 2. Mão Esquerda no Braço da Guitarra (Vibrato/Bend nos Solos + Ataque nos Acordes!)
    lh_info = rig_assets["left_hand"]
    if performance is not None:
        s_hit = hit("cordas", step12)
        lh_ang = 5.0 * s_hit
        lh_dx, lh_dy = 3.6 * s_hit, -1.7 * s_hit
    elif style == "guitar_solo":
        vib = math.sin(step12 * 1.55) * (0.45 + 0.55 * lead_v)
        lh_ang = vib * 4.8
        lh_dx, lh_dy = vib * 4.2, -vib * 2.0
    elif kick_v > 0.42 or lead_v > 0.45:
        strum_p = math.sin(step12 * 1.05) * max(kick_v, lead_v)
        lh_ang = strum_p * 3.4
        lh_dx, lh_dy = strum_p * 2.6, -strum_p * 1.2
    else:
        lh_ang, lh_dx, lh_dy = math.sin(step12 * 0.45) * 1.0, 0.0, 0.0

    paste_rotated_rgba_with_paper_shadow(
        frame,
        lh_info["rgba"],
        lh_info["roi"],
        lh_info["pivot_local"],
        lh_ang,
        dx_shift=lh_dx,
        dy_shift=lh_dy,
        shadow_offset=(2, 3),
        joint_mask_radius=14,
    )

    # 3. Cabeça + Boina Vermelha + Óculos Aviador + Visemas em Português!
    if "raul" in singers and vocal_v > 0.12:
        if style in ("scream_build", "chorus_free"):
            head_deg = -2.8 - 2.0 * vocal_v + math.sin(step12 * 0.65) * 2.2
            vis_raul = "D" if (vocal_v > 0.50 and phoneme_vis in ("C", "D", "E")) else phoneme_vis
        else:
            head_deg = math.sin(step12 * 0.62) * (2.6 + 1.8 * vocal_v)
            vis_raul = "B" if vocal_v < 0.24 else phoneme_vis
        if vis_raul == "D" and (step12 % 5 == 3):
            vis_raul = "C"
    elif style == "guitar_solo":
        head_deg = math.sin(step12 * 0.72) * (3.2 + 2.0 * lead_v)
        vis_raul = "A" if kick_v > 0.75 else "X"
    else:
        head_deg = math.sin(step12 * 0.50) * 1.8 - 2.4 * kick_v
        vis_raul = "X"

    if performance is not None:
        vis_raul = performance[0].get(step12, {}).get("raul", "X")

    head_bob_y = -2.4 * kick_v
    render_raul_head_with_viseme(frame, rig_assets["head"], head_deg, head_bob_y, vis_raul, step12)

    # 4. Duas Botas Batendo o Compasso do Rock no Pino do Calcanhar (`heel_pivot`)!
    for idx_b, bname in enumerate(("boot_l", "boot_r")):
        b_info = rig_assets["boots"][bname]
        sign = b_info["lift_sign"]
        if performance is not None:
            lift_mag = 0.0 if hit("bumbo", step12) else 14.0 * hit("bumbo", step12 + 1)
        elif style == "verse_stop" and kick_v < 0.30:
            # Nas frases secas sem bateria, apenas a bota esquerda marca levemente o pulso!
            lift_mag = 6.5 if (bname == "boot_l" and (step12 % 4 == 2)) else 0.0
        else:
            # No rock completo e nas pancadas "BAM-BAM!", levantam no contratempo e cravam 0° no bumbo!
            up_b = ((step12 + idx_b * 2) % 4) in (1, 2)
            lift_mag = 0.0 if kick_v > 0.66 else (13.8 * (0.55 + 0.45 * max(kick_v, lead_v)) if up_b else 0.0)

        tap_deg = sign * lift_mag
        sh_y = 5 if lift_mag > 4.0 else 2
        paste_rotated_rgba_with_paper_shadow(
            frame,
            b_info["rgba"],
            b_info["roi"],
            b_info["pivot_local"],
            tap_deg,
            shadow_offset=(2, sh_y),
            joint_mask_radius=15,
        )
        composite_static_rgba(frame, b_info["shaft_cover"]["rgba"], b_info["shaft_cover"]["roi"])

    # 5. Câmera Multicorte -> 1080x1920 Full HD
    h_raw, w_raw = frame.shape[:2]
    cx_n, cy_n, d_zoom = camera_pose_raul(t_sec, step12, cam_tl)

    crop_w = w_raw / d_zoom
    crop_h = h_raw / d_zoom
    cx_px = float(np.clip(cx_n * w_raw, crop_w * 0.5, w_raw - crop_w * 0.5))
    # Trava matemática: mantém o topo da boina vermelha (y=492) sempre >= 334px em Full HD (36px abaixo do cartão de letra!)
    max_y0_for_plaque = 492.0 - (334.0 / d_zoom) if show_banners else (h_raw - crop_h)
    max_cy_px = min(h_raw - crop_h * 0.5, max_y0_for_plaque + crop_h * 0.5)
    cy_px = float(np.clip(cy_n * h_raw, crop_h * 0.5, max(crop_h * 0.5, max_cy_px)))

    x0 = cx_px - crop_w * 0.5
    y0 = cy_px - crop_h * 0.5
    sx = 1080.0 / crop_w
    sy = 1920.0 / crop_h
    M_cam = np.array([[sx, 0.0, -x0 * sx], [0.0, sy, -y0 * sy]], dtype=np.float32)
    hd = cv2.warpAffine(frame, M_cam, (1080, 1920), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)

    if show_banners:
        hd = draw_raul_top_plaque_1080x1920(hd, banner_assets, lyric_txt, step12, show_lyric=True)

    flick = 1.0 - (0.013 + 0.012 * pm_jit(step12, 30))
    hd = cv2.convertScaleAbs(hd, alpha=flick, beta=0)
    return hd


# ---------------------------------------------------------------------------
# 9. PROVAS VISUAIS (`--smoke-only`) E RENDERIZAÇÃO COMPLETA MP4
# ---------------------------------------------------------------------------
def save_raul_smoke_proofs(master_path: Path, badge_path: Path | None, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rig_assets = build_raul_marionette_rig(master_path)
    print("Cutout Mask QC:", json.dumps(rig_assets["qc_report"], ensure_ascii=False))
    banner_assets = build_raul_banner_assets(badge_path)
    cam_tl = build_raul_camera_timeline(150.9)

    clean_dbg = out_dir / "00_stage_clean_debug.jpg"
    cv2.imwrite(str(clean_dbg), rig_assets["stage_clean"], [cv2.IMWRITE_JPEG_QUALITY, 94])

    states = [
        ("1. RIFF DE ABERTURA (00:08)\nGuitarra + Vibrato + Botas FK",   8.0,   1,  0.82, 0.10, 0.92),
        ("2. ESTROFE STOP-TIME (00:19)\nDedo Apontando + Visema PT-BR", 18.8,   2,  0.12, 0.86, 0.35),
        ("3. REFRAO EXPLOSIVO (00:39)\nE Tudo Free! + Lingua Rosa",     39.2,   2,  0.40, 0.94, 0.78),
        ("4. GRITO DO SOLO (01:37)\nGrande Solucao! + Close Raulzito",  97.0,   5,  0.35, 0.95, 0.88),
    ]

    cards: list[np.ndarray] = []
    saved: list[Path] = [clean_dbg]
    for idx, (label, t_s, st12, kv, vv, lv) in enumerate(states, 1):
        hd = render_raul_frame_12fps(st12, t_s, rig_assets, banner_assets, kv, vv, lv, cam_tl, show_banners=True)
        p = out_dir / f"raul_smoke_{idx}.jpg"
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
    sheet_path = out_dir / "08_quadro_raul_9x16_4_estados.jpg"
    cv2.imwrite(str(sheet_path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 94])
    saved.append(sheet_path)
    return saved


def render_raul_video_9x16(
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
        raise ValueError("O rig Raul Seixas exige 24 fps com poses em 12 fps.")
    t_start = time.time()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    print("[1/4] Construindo chapa limpa e recortes rígidos RGBA do Raul Seixas (9:16)...", flush=True)
    rig_assets = build_raul_marionette_rig(master_path)
    banner_assets = build_raul_banner_assets(badge_path)

    print("[2/4] Analisando áudio real de 'Aluga-se' (bumbo, voz do Raul e guitarra solo)...", flush=True)
    tmp_wav, kick_env, vocal_env, lead_env, total_frames = analyze_raul_audio(audio_path, fps, duration_limit)
    total_sec = total_frames / float(fps)
    cam_tl = build_raul_camera_timeline(total_sec)
    performance = prepare_raul_performance(timeline, total_frames) if timeline is not None else None
    print(f"      Duração alvo: {total_sec:.2f}s ({total_frames} frames @ {fps}fps, atuação stop-motion 12fps 'em dois')", flush=True)

    with tempfile.NamedTemporaryFile(suffix="_raul_9x16_silent.mp4", delete=False) as temporary:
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
    try:
        for f in range(total_frames):
            step12 = f // 2
            if step12 != last_step12 or cached_hd is None:
                f_rep = min(total_frames - 1, step12 * 2)
                t_sec = f_rep / float(fps)
                kv = float(kick_env[f_rep : min(total_frames, f_rep + 2)].max())
                vv = float(vocal_env[f_rep : min(total_frames, f_rep + 2)].mean())
                lv = float(lead_env[f_rep : min(total_frames, f_rep + 2)].max())
                cached_hd = render_raul_frame_12fps(
                    step12=step12,
                    t_sec=t_sec,
                    rig_assets=rig_assets,
                    banner_assets=banner_assets,
                    kick_v=kv,
                    vocal_v=vv,
                    lead_v=lv,
                    cam_tl=cam_tl,
                    show_banners=show_banners,
                    performance=performance,
                )
                last_step12 = step12

            ff_pipe.stdin.write(cached_hd.tobytes())
            if f > 0 and f % (fps * 20) == 0:
                pct = (f / total_frames) * 100.0
                print(f"      -> {f}/{total_frames} frames ({pct:.1f}%) | {time.time() - t_start:.1f}s", flush=True)
    finally:
        try:
            ff_pipe.stdin.close()
        except Exception:
            pass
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
    ap = argparse.ArgumentParser(description="Renderizador 9:16 Marionete FK + Papermorph — Raul Seixas Aluga-se (1980)")
    ap.add_argument("--master-9x16", default="assets/frames_aprovacao/raul_9x16_banda_de_papel_master.jpg")
    ap.add_argument("--audio", default="inbox/raul_seixas_aluga_se.m4a")
    ap.add_argument("--badge", default="assets/frames_aprovacao/raul_badge_1980.jpg")
    ap.add_argument("--output", default="remakes/raul_9x16_marionete_aluga_se.mp4")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--duration", type=float, default=0.0)
    ap.add_argument("--timeline", type=Path, help="EDL JSON opcional para visemas e movimentos do Raul Seixas")
    ap.add_argument("--no-banners", action="store_true")
    ap.add_argument("--smoke-only", action="store_true")
    ap.add_argument("--smoke-dir", default="remakes/_smoke_raul_9x16")
    args = ap.parse_args()

    master_p = Path(args.master_9x16)
    badge_p = Path(args.badge) if args.badge else None

    if args.smoke_only:
        paths = save_raul_smoke_proofs(master_p, badge_p, Path(args.smoke_dir))
        for p in paths:
            print("Saved smoke proof:", p)
        return 0

    render_raul_video_9x16(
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
