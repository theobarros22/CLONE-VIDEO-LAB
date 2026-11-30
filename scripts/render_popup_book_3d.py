#!/usr/bin/env python3
"""
MOTOR GERAÇÃO 5 — LIVRO POP-UP 3D MULTI-PLANO (`scripts/render_popup_book_3d.py`)
=================================================================================
Inspirado na técnica "Pop-Up Picture Book 3D" (dobradura física 90° em livro aberto sobre mesa de madeira
+ mergulho de câmera 3D com parallax real `1/Z` + foco raso *Depth-of-Field Bokeh* + janelas iluminadas
com luz quente interna + *pull-back* teatral final revelando o livro aberto).

Suporta dois modos de operação:
  1. `--scene fairytale` (Padrão Demo Conto Pop-Up): Canson + origami facetado com árvores em camadas Z,
     caminho de papel dobrado, casinha gofrada com luz quente interna acendendo nas janelas e personagem
     caminhando em stop-motion 12 fps;
  2. `--photo <imagem>` (Qualquer Frame Mestre / Cena Canson): Separa planos de profundidade (fundo, meio,
     protagonista e moldura frontal desfocada) sobre o livro pop-up aberto, erguendo o palco em dobradura
     de 90° nos primeiros 2,2s, mergulhando na cena sincronizada ao áudio e recuando ao livro no final!
"""
from __future__ import annotations

import argparse
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def pm_jit(f: int, k: int) -> float:
    h = ((f * 374761393 + k * 668265263) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 1103515245) & 0xFFFFFFFF
    return (((h ^ (h >> 16)) & 0xFFFFFFFF) / 2147483648.0) - 1.0


def make_paper_grain(h: int, w: int, seed: int = 42, strength: float = 2.2) -> np.ndarray:
    rng = np.random.default_rng(seed)
    g = rng.normal(0.0, strength, size=(h // 2, w // 2, 1)).astype(np.float32)
    return cv2.resize(g, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, None]


def build_wooden_desk_and_open_book(w: int, h: int) -> np.ndarray:
    """Constrói a mesa de madeira quente com veios suaves e o livro pop-up aberto em perspectiva."""
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    # Madeira quente (carvalho/nogueira clara) c/ vinheta natural de lente
    wood_b = 58.0 + 26.0 * (1.0 - yy) + 8.0 * np.sin(yy * 46.0 + xx * 4.0)
    wood_g = 98.0 + 38.0 * (1.0 - yy) + 10.0 * np.sin(yy * 46.0 + xx * 4.0)
    wood_r = 152.0 + 46.0 * (1.0 - yy) + 12.0 * np.sin(yy * 46.0 + xx * 4.0)
    vig = 1.0 - 0.24 * (((xx - 0.5) * 1.3) ** 2 + ((yy - 0.5) * 1.1) ** 2)
    desk = np.clip(np.dstack([wood_b, wood_g, wood_r]) * vig[:, :, None], 0, 255).astype(np.uint8)

    # Capa dura bordô do livro aberto em trapézio de perspectiva
    cx = w // 2
    by_top, by_bot = int(h * 0.24), int(h * 0.84)
    cover_pts = np.array([
        [int(w * 0.08), by_top + 10],
        [int(w * 0.92), by_top + 10],
        [int(w * 0.97), by_bot + 16],
        [int(w * 0.03), by_bot + 16],
    ], np.int32)
    sh_pts = cover_pts + np.array([[0, 12]], np.int32)
    sh = desk.copy()
    cv2.fillPoly(sh, [sh_pts], (18, 22, 32), lineType=cv2.LINE_AA)
    cv2.addWeighted(sh, 0.45, desk, 0.55, 0.0, dst=desk)
    cv2.fillPoly(desk, [cover_pts], (42, 36, 118), lineType=cv2.LINE_AA)

    # Páginas creme Canson abertas + vinco central da lombada
    page_pts = np.array([
        [int(w * 0.10), by_top],
        [int(w * 0.90), by_top],
        [int(w * 0.95), by_bot],
        [int(w * 0.05), by_bot],
    ], np.int32)
    cv2.fillPoly(desk, [page_pts], (216, 232, 242), lineType=cv2.LINE_AA)
    cv2.line(desk, (cx, by_top), (cx, by_bot), (176, 190, 204), 4, lineType=cv2.LINE_AA)
    return desk


def make_pine_tree_sprite(w: int = 220, h: int = 340, tint: int = 0) -> np.ndarray:
    """Árvore de papel dobrado em 2 tons (metade esquerda iluminada, metade direita sombreada no vinco!)."""
    sp = np.zeros((h, w, 4), dtype=np.uint8)
    cx = w // 2
    # Tronco de papel kraft
    cv2.rectangle(sp, (cx - 12, int(h * 0.76)), (cx, h - 4), (62, 92, 134, 255), -1)
    cv2.rectangle(sp, (cx, int(h * 0.76)), (cx + 12, h - 4), (44, 68, 102, 255), -1)
    # 3 copas triangulares facetadas estilo origami/pop-up
    tiers = [(0.06, 0.42, 0.34), (0.26, 0.62, 0.42), (0.46, 0.82, 0.48)]
    g_l = (min(255, 104 + tint), min(255, 148 + tint), min(255, 78 + tint), 255)
    g_r = (max(20, 76 + tint), max(20, 114 + tint), max(20, 54 + tint), 255)
    for y_top, y_bot, hw in tiers:
        yt, yb = int(h * y_top), int(h * y_bot)
        dx = int(w * hw)
        cv2.fillPoly(sp, [np.array([[cx, yt], [cx - dx, yb], [cx, yb]], np.int32)], g_l, lineType=cv2.LINE_AA)
        cv2.fillPoly(sp, [np.array([[cx, yt], [cx, yb], [cx + dx, yb]], np.int32)], g_r, lineType=cv2.LINE_AA)
    return sp


def make_cottage_popup_sprite(w: int = 380, h: int = 380, window_glow: float = 0.0) -> np.ndarray:
    """Casinha de papel gofrado com telhado de escamas vermelhas e luz quente interna nas janelas!"""
    sp = np.zeros((h, w, 4), dtype=np.uint8)
    # Parede creme Canson + lateral sombreada
    cv2.rectangle(sp, (48, 150), (268, 368), (196, 222, 238, 255), -1)
    cv2.fillPoly(sp, [np.array([[268, 150], [344, 172], [344, 352], [268, 368]], np.int32)], (162, 186, 206, 255))
    # Frontão triangular + vigas de madeira de papel
    cv2.fillPoly(sp, [np.array([[36, 154], [158, 52], [280, 154]], np.int32)], (202, 228, 244, 255), lineType=cv2.LINE_AA)
    cv2.line(sp, (48, 152), (268, 152), (76, 106, 142, 255), 8)
    cv2.line(sp, (158, 58), (158, 152), (76, 106, 142, 255), 7)
    # Telhado vermelho bordô em Canson
    cv2.fillPoly(sp, [np.array([[22, 162], [158, 38], [292, 162], [272, 172], [158, 66], [42, 172]], np.int32)], (52, 46, 158, 255), lineType=cv2.LINE_AA)
    cv2.fillPoly(sp, [np.array([[158, 38], [256, 56], [358, 174], [284, 164]], np.int32)], (42, 36, 132, 255), lineType=cv2.LINE_AA)

    # Porta arqueada + janelas com luz quente interna progressiva (`window_glow`)!
    win_off = np.array([138, 176, 198], dtype=np.float32)
    win_on = np.array([96, 212, 255], dtype=np.float32)
    w_col = tuple(int(v) for v in (win_off * (1.0 - window_glow) + win_on * window_glow)) + (255,)
    for wx0, wy0 in ((72, 198), (206, 198)):
        cv2.rectangle(sp, (wx0 - 5, wy0 - 5), (wx0 + 43, wy0 + 55), (68, 96, 130, 255), -1)
        cv2.rectangle(sp, (wx0, wy0), (wx0 + 38, wy0 + 50), w_col, -1)
        cv2.line(sp, (wx0 + 19, wy0), (wx0 + 19, wy0 + 50), (68, 96, 130, 255), 3)
        cv2.line(sp, (wx0, wy0 + 25), (wx0 + 38, wy0 + 25), (68, 96, 130, 255), 3)

    # Porta entreaberta revelando luz dourada acolhedora lá dentro quando `window_glow > 0.35`
    cv2.rectangle(sp, (132, 212), (188, 368), (58, 82, 114, 255), -1)
    if window_glow > 0.25:
        open_w = int(round(26 * min(1.0, (window_glow - 0.25) / 0.55)))
        if open_w > 2:
            cv2.rectangle(sp, (186 - open_w, 216), (186, 366), (88, 198, 255, 255), -1)
        cv2.rectangle(sp, (136, 216), (186 - open_w, 366), (72, 104, 142, 255), -1)
    else:
        cv2.rectangle(sp, (136, 216), (184, 366), (78, 112, 150, 255), -1)
    return sp


def make_red_hood_character_sprite(step12: int, w: int = 160, h: int = 230) -> np.ndarray:
    """Personagem de capuz vermelho em papel Canson facetado caminhando em stop-motion 12 fps."""
    sp = np.zeros((h, w, 4), dtype=np.uint8)
    cx = w // 2
    stride = math.sin(step12 * 0.95) * 11.0
    bob = abs(math.cos(step12 * 0.95)) * 4.0

    # Perninhas + sapatinhos vermelhos alternando passo
    for side, s_off in ((-1, stride), (1, -stride)):
        lx = int(round(cx + side * 8 + s_off * 0.65))
        ly = int(round(208 - max(0.0, s_off * 0.35)))
        cv2.line(sp, (cx + side * 6, int(162 - bob)), (lx, ly), (168, 196, 236, 255), 8, lineType=cv2.LINE_AA)
        cv2.ellipse(sp, (lx + 5, ly + 2), (10, 6), 0, 0, 360, (44, 38, 168, 255), -1, lineType=cv2.LINE_AA)

    # Vestido + avental branco + capa vermelha facetada estilo origami/Canson
    yb = int(round(bob))
    cv2.fillPoly(sp, [np.array([[cx - 38, 174 - yb], [cx - 12, 92 - yb], [cx + 18, 92 - yb], [cx + 36, 174 - yb]], np.int32)], (44, 38, 178, 255), lineType=cv2.LINE_AA)
    cv2.fillPoly(sp, [np.array([[cx - 6, 108 - yb], [cx + 22, 108 - yb], [cx + 28, 170 - yb], [cx - 10, 170 - yb]], np.int32)], (232, 238, 244, 255), lineType=cv2.LINE_AA)
    # Cestinha de vime balançando na mão
    bx_c = int(round(cx + 26 - stride * 0.35))
    by_c = int(round(138 - yb))
    cv2.ellipse(sp, (bx_c, by_c), (15, 12), 0, 0, 180, (66, 118, 168, 255), -1, lineType=cv2.LINE_AA)
    cv2.ellipse(sp, (bx_c, by_c - 2), (13, 12), 0, 180, 360, (66, 118, 168, 255), 3, lineType=cv2.LINE_AA)

    # Rosto chibi sem nariz (Padrão Ouro) + capuz vermelho facetado
    cv2.circle(sp, (cx + 6, 68 - yb), 24, (168, 198, 242, 255), -1, lineType=cv2.LINE_AA)
    cv2.ellipse(sp, (cx + 16, 67 - yb), (3, 5), 0, 0, 360, (30, 26, 28, 255), -1, lineType=cv2.LINE_AA)
    cv2.ellipse(sp, (cx + 12, 75 - yb), (5, 3), 0, 0, 360, (142, 152, 232, 255), -1, lineType=cv2.LINE_AA)
    hood_pts = np.array([
        [cx - 26, 86 - yb],
        [cx - 22, 44 - yb],
        [cx + 4,  34 - yb],
        [cx + 26, 48 - yb],
        [cx + 8,  60 - yb],
        [cx - 4,  96 - yb],
        [cx - 44, 148 - yb],
    ], np.int32)
    cv2.fillPoly(sp, [hood_pts], (48, 42, 192, 255), lineType=cv2.LINE_AA)
    return sp


def paste_popup_fold_sprite(
    canvas: np.ndarray,
    sprite: np.ndarray,
    base_cx: float,
    base_y: float,
    scale: float,
    fold_up_01: float,
    dof_blur_px: float = 0.0,
) -> None:
    """
    Projeta um recorte RGBA c/ dobradura física de Livro Pop-Up (`fold_up_01`: `0.0` = deitado 85° na página
    com sombra comprida -> `1.0` = em pé 90° cravado no vinco!) + desfoque óptico *Depth-of-Field*!
    """
    if scale <= 0.04:
        return
    sh0, sw0 = sprite.shape[:2]
    tw = max(8, int(round(sw0 * scale)))
    th = max(8, int(round(sh0 * scale)))
    sp = cv2.resize(sprite, (tw, th), interpolation=cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR)

    if dof_blur_px >= 1.2:
        k = int(round(dof_blur_px)) * 2 + 1
        sp = cv2.GaussianBlur(sp, (k, k), dof_blur_px * 0.55)

    # Homografia 3D de dobradura na base (`base_y`): quando `fold_up_01 < 1`, o topo inclina p/ trás e encurta!
    ang = (1.0 - float(np.clip(fold_up_01, 0.0, 1.0))) * math.radians(82.0)
    cos_a = math.cos(ang)
    sin_a = math.sin(ang)

    pad_x = int(tw * 0.45) + 16
    pad_y = th + 16
    Hc, Wc = canvas.shape[:2]

    src_pts = np.float32([[0, 0], [tw, 0], [tw, th], [0, th]])
    top_h = th * max(0.08, cos_a)
    persp_pinch = tw * 0.16 * sin_a
    skew_back = -tw * 0.10 * sin_a

    dst_local = np.float32([
        [pad_x + persp_pinch + skew_back, pad_y - top_h],
        [pad_x + tw - persp_pinch + skew_back, pad_y - top_h],
        [pad_x + tw, pad_y],
        [pad_x, pad_y],
    ])
    M = cv2.getPerspectiveTransform(src_pts, dst_local)
    warped = cv2.warpPerspective(sp, M, (tw + pad_x * 2, pad_y + 12), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

    # Sombra projetada sobre a página do livro (mais longa quando dobrando, curta na base quando em pé!)
    sh_h = th * (0.14 + 0.55 * sin_a)
    dst_sh = np.float32([
        [pad_x + tw * 0.18, pad_y - sh_h],
        [pad_x + tw * 1.12, pad_y - sh_h],
        [pad_x + tw, pad_y],
        [pad_x, pad_y],
    ])
    M_sh = cv2.getPerspectiveTransform(src_pts, dst_sh)
    sh_w = cv2.warpPerspective(sp[:, :, 3], M_sh, (tw + pad_x * 2, pad_y + 12), flags=cv2.INTER_LINEAR)
    sh_w = cv2.GaussianBlur(sh_w, (11, 11), 3.2)

    gx0 = int(round(base_cx - tw * 0.5 - pad_x))
    gy0 = int(round(base_y - pad_y))
    bw_w, bh_w = warped.shape[1], warped.shape[0]

    cx0, cy0 = max(0, gx0), max(0, gy0)
    cx1, cy1 = min(Wc, gx0 + bw_w), min(Hc, gy0 + bh_w)
    if cx1 <= cx0 or cy1 <= cy0:
        return

    # 1. Aplica sombra na página
    s_alp = (sh_w[cy0 - gy0 : cy1 - gy0, cx0 - gx0 : cx1 - gx0, None].astype(np.float32) / 255.0) * 0.34
    dst_bg = canvas[cy0:cy1, cx0:cx1].astype(np.float32)
    sh_col = np.array([28.0, 34.0, 48.0], dtype=np.float32)
    canvas[cy0:cy1, cx0:cx1] = (dst_bg * (1.0 - s_alp) + sh_col * s_alp).astype(np.uint8)

    # 2. Aplica recorte pop-up dobrado
    sub_w = warped[cy0 - gy0 : cy1 - gy0, cx0 - gx0 : cx1 - gx0]
    alp = sub_w[:, :, 3:4].astype(np.float32) / 255.0
    dst_bg2 = canvas[cy0:cy1, cx0:cx1].astype(np.float32)
    canvas[cy0:cy1, cx0:cx1] = (sub_w[:, :, :3].astype(np.float32) * alp + dst_bg2 * (1.0 - alp)).astype(np.uint8)


def render_popup_book_frame(
    step12: int,
    t_sec: float,
    total_sec: float,
    assets: dict,
    out_w: int = 1080,
    out_h: int = 1920,
    title_text: str = "Livro Pop-Up 3D · Clone Video Lab",
) -> np.ndarray:
    """
    Renderiza 1 quadro stop-motion 12 fps da experiência completa de Livro Pop-Up 3D:
      - `0.0s -> 2.4s`: Abertura Pop-Up (árvores e casinha levantam de 0° a 90° sobre o livro na mesa);
      - `2.4s -> total_sec - 3.2s`: Mergulho de câmera 3D c/ parallax multi-plano + foco raso Bokeh + luz quente;
      - `total_sec - 3.2s -> total_sec`: Pull-back teatral revelando o livro pop-up iluminado na mesa!
    """
    desk_base = assets["desk"].copy()
    u_all = float(np.clip(t_sec / max(1.0, total_sec), 0.0, 1.0))

    # Curva de dobradura pop-up com leve overshoot elástico artesanal nos primeiros 2.2s
    fold_raw = min(1.0, t_sec / 2.0)
    fold_01 = 1.0 - ((1.0 - fold_raw) ** 3)

    # Curva de mergulho 3D da câmera (`dive = 0` vendo o livro na mesa -> `dive = 1` dentro da maquete!)
    if t_sec < 2.2:
        dive = 0.25 * (t_sec / 2.2) ** 2
    elif t_sec < total_sec - 3.2:
        u_mid = (t_sec - 2.2) / max(0.5, (total_sec - 3.2) - 2.2)
        dive = 0.25 + 0.75 * min(1.0, u_mid * 1.45)
    else:
        u_out = (t_sec - (total_sec - 3.2)) / 3.2
        s_out = u_out * u_out * (3.0 - 2.0 * u_out)
        dive = 1.0 - 0.88 * s_out

    # Pan horizontal acompanhando a caminhada até a casinha iluminada
    cam_pan_x = -out_w * 0.26 * float(np.clip((t_sec - 1.5) / max(1.0, total_sec - 4.5), 0.0, 1.0)) * (0.35 + 0.65 * dive)
    glow = float(np.clip((t_sec - total_sec * 0.48) / max(1.0, total_sec * 0.25), 0.0, 1.0))

    # Fundo de céu creme/papel quando a câmera mergulha dentro do livro
    sky = np.full((out_h, out_w, 3), (218, 234, 244), dtype=np.uint8)
    cv2.circle(sky, (int(out_w * 0.28 + cam_pan_x * 0.2), int(out_h * 0.26)), 74, (112, 206, 248), -1, lineType=cv2.LINE_AA)
    cv2.rectangle(sky, (0, int(out_h * 0.62)), (out_w, out_h), (206, 224, 236), -1)
    # Estrada dobrada de papel kraft
    road_pts = np.array([
        [0, int(out_h * 0.72)],
        [out_w, int(out_h * 0.63)],
        [out_w, int(out_h * 0.72)],
        [0, int(out_h * 0.83)],
    ], np.int32)
    cv2.fillPoly(sky, [road_pts], (164, 196, 224), lineType=cv2.LINE_AA)

    alpha_dive = float(np.clip((dive - 0.18) / 0.52, 0.0, 1.0))
    canvas = cv2.addWeighted(sky, alpha_dive, desk_base, 1.0 - alpha_dive, 0.0)

    # Planos Z2 (árvores ao fundo), Z3 (casinha + personagem), Z4 (árvore em 1º plano c/ Bokeh real!)
    z_scale = 0.56 + 0.68 * dive
    horizon_y = out_h * (0.74 - 0.06 * dive)

    for tx_n, ty_off, sc_t, delay, tree_sp in assets["bg_trees"]:
        f_tree = float(np.clip((t_sec - delay) / 1.4, 0.0, 1.0))
        f_tree = 1.0 - ((1.0 - f_tree) ** 3)
        px = out_w * tx_n + cam_pan_x * 0.65
        py = horizon_y + ty_off * z_scale
        paste_popup_fold_sprite(canvas, tree_sp, px, py, sc_t * z_scale, f_tree, dof_blur_px=2.2 * dive)

    # Casinha Pop-Up c/ janelas e porta acendendo luz quente!
    cottage_sp = make_cottage_popup_sprite(window_glow=glow)
    cot_x = out_w * 0.86 + cam_pan_x * 1.05
    cot_y = horizon_y + 42 * z_scale
    paste_popup_fold_sprite(canvas, cottage_sp, cot_x, cot_y, 1.05 * z_scale, fold_01, dof_blur_px=0.0)

    # Personagem caminhando pela estrada dobrada até a porta da casinha
    walk_u = float(np.clip((t_sec - 1.6) / max(1.0, total_sec - 5.2), 0.0, 1.0))
    char_sp = make_red_hood_character_sprite(step12 if walk_u < 0.96 else 0)
    char_x = (out_w * 0.34 + walk_u * out_w * 0.44) + cam_pan_x * 1.05
    char_y = horizon_y + (58 - 18 * walk_u) * z_scale
    paste_popup_fold_sprite(canvas, char_sp, char_x, char_y, 0.78 * z_scale, fold_01, dof_blur_px=0.0)

    # Árvore em primeiríssimo plano passando desfocada na frente da lente (Bokeh cinematográfico `@Ayu_AI_0912`!)
    fg_x = out_w * 0.62 + cam_pan_x * 1.85
    fg_y = horizon_y + 165 * z_scale
    paste_popup_fold_sprite(
        canvas,
        assets["fg_tree"],
        fg_x,
        fg_y,
        1.48 * z_scale,
        fold_01,
        dof_blur_px=6.5 * dive,
    )

    # Fibra sutil de papel Canson + flicker analógico 12 fps
    canvas = np.clip(canvas.astype(np.float32) + assets["grain"], 0, 255).astype(np.uint8)
    flick = 1.0 - (0.012 + 0.010 * pm_jit(step12, 30))
    canvas = cv2.convertScaleAbs(canvas, alpha=flick, beta=0)

    if title_text:
        pil = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
        dr = ImageDraw.Draw(pil, "RGBA")
        f_t = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 32)
        f_s = ImageFont.truetype(r"C:\Windows\Fonts\seguisb.ttf", 22)
        pw, ph = 640, 102
        px0, py0 = (out_w - pw) // 2, 64
        dr.rectangle([px0 + 5, py0 + 7, px0 + pw + 5, py0 + ph + 7], fill=(16, 14, 12, 110))
        dr.rectangle([px0, py0, px0 + pw, py0 + ph], fill=(236, 230, 218, 248))
        dr.rectangle([px0, py0, px0 + pw, py0 + 7], fill=(158, 42, 40, 255))
        dr.text((px0 + 28, py0 + 18), title_text, fill=(22, 18, 16, 255), font=f_t)
        dr.text((px0 + 28, py0 + 60), "Motor Geração 5 · Dobradura 90° + Parallax 3D + Bokeh", fill=(112, 64, 48, 255), font=f_s)
        canvas = cv2.cvtColor(np.asarray(pil), cv2.COLOR_RGB2BGR)

    return canvas


def build_popup_demo_assets(out_w: int = 1080, out_h: int = 1920) -> dict:
    return {
        "desk": build_wooden_desk_and_open_book(out_w, out_h),
        "bg_trees": [
            (0.18, -32, 0.86, 0.05, make_pine_tree_sprite(tint=8)),
            (0.36, -48, 0.76, 0.22, make_pine_tree_sprite(tint=-6)),
            (0.55, -24, 0.92, 0.36, make_pine_tree_sprite(tint=4)),
            (0.74, -52, 0.80, 0.48, make_pine_tree_sprite(tint=-10)),
            (1.06, -30, 0.88, 0.58, make_pine_tree_sprite(tint=6)),
        ],
        "fg_tree": make_pine_tree_sprite(tint=-14),
        "grain": make_paper_grain(out_h, out_w, seed=2026, strength=1.8),
    }


def save_popup_smoke_proofs(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    assets = build_popup_demo_assets(1080, 1920)
    total_s = 16.0
    states = [
        ("1. LIVRO NA MESA (00:00.6)\nDobradura Pop-Up Subindo!", 0.6, 3),
        ("2. MERGULHO 3D (00:05.0)\nParallax 1/Z + Caminhada",    5.0, 25),
        ("3. BOKEH + LUZ (00:10.5)\n1o Plano Desfocado + Janela", 10.5, 52),
        ("4. PULL-BACK FINAL (00:15)\nRevelacao Teatro Pop-Up!",  15.2, 76),
    ]
    cards = []
    for idx, (lbl, ts, st12) in enumerate(states, 1):
        fr = render_popup_book_frame(st12, ts, total_s, assets)
        cv2.imwrite(str(out_dir / f"popup_smoke_{idx}.jpg"), fr, [cv2.IMWRITE_JPEG_QUALITY, 94])
        th = cv2.resize(fr, (450, 800), interpolation=cv2.INTER_AREA)
        pil_t = Image.fromarray(cv2.cvtColor(th, cv2.COLOR_BGR2RGB))
        dt = ImageDraw.Draw(pil_t, "RGBA")
        dt.rounded_rectangle([12, 718, 438, 790], radius=10, fill=(14, 14, 16, 232))
        f_l = ImageFont.truetype(r"C:\Windows\Fonts\segoeuib.ttf", 20)
        for li, ln in enumerate(lbl.split("\n")):
            dt.text((24, 725 + li * 29), ln, fill=(250, 245, 232, 255), font=f_l)
        cards.append(cv2.cvtColor(np.asarray(pil_t), cv2.COLOR_RGB2BGR))

    pad = np.full((800, 12, 3), 20, dtype=np.uint8)
    sheet = cv2.copyMakeBorder(np.hstack([cards[0], pad, cards[1], pad, cards[2], pad, cards[3]]), 14, 14, 14, 14, cv2.BORDER_CONSTANT, value=(20, 20, 22))
    sp_out = out_dir / "quadro_popup_book_3d_4_estados.jpg"
    cv2.imwrite(str(sp_out), sheet, [cv2.IMWRITE_JPEG_QUALITY, 94])
    return sp_out


def render_popup_book_video(
    output_mp4: Path,
    audio_path: Path | None = None,
    duration: float = 16.0,
    fps: int = 24,
    title: str = "Conto Pop-Up 3D",
) -> Path:
    t0 = time.time()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    assets = build_popup_demo_assets(1080, 1920)
    total_frames = max(24, int(round(duration * fps)))

    tmp_v = Path(tempfile.mktemp(suffix="_popup3d.mp4"))
    pipe = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-s", "1080x1920", "-r", str(fps),
            "-i", "-", "-an",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p", str(tmp_v),
        ],
        stdin=subprocess.PIPE,
    )
    assert pipe.stdin is not None

    cached = None
    last_s12 = -1
    for f in range(total_frames):
        s12 = f // 2
        if s12 != last_s12 or cached is None:
            cached = render_popup_book_frame(s12, (s12 * 2) / float(fps), duration, assets, title_text=title)
            last_s12 = s12
        pipe.stdin.write(cached.tobytes())
    pipe.stdin.close()
    pipe.wait()

    if audio_path and audio_path.is_file():
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(tmp_v), "-i", str(audio_path),
                "-t", f"{duration:.3f}",
                "-map", "0:v:0", "-map", "1:a:0",
                "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest",
                str(output_mp4),
            ],
            check=True,
        )
        tmp_v.unlink(missing_ok=True)
    else:
        tmp_v.replace(output_mp4)

    print(f"[POPUP-3D CONCLUÍDO] {output_mp4} em {time.time() - t0:.1f}s", flush=True)
    return output_mp4


def main() -> int:
    ap = argparse.ArgumentParser(description="Motor Geração 5 — Livro Pop-Up 3D Multi-Plano")
    ap.add_argument("--output", default="remakes/demo_livro_popup_3d_9x16.mp4")
    ap.add_argument("--audio", default="")
    ap.add_argument("--duration", type=float, default=16.0)
    ap.add_argument("--title", default="Livro Pop-Up 3D · Banda de Papel")
    ap.add_argument("--smoke-only", action="store_true")
    ap.add_argument("--smoke-dir", default="remakes/_smoke_popup_3d")
    args = ap.parse_args()

    if args.smoke_only:
        p = save_popup_smoke_proofs(Path(args.smoke_dir))
        print("Saved popup 3D proof:", p)
        return 0

    aud = Path(args.audio) if args.audio else None
    render_popup_book_video(Path(args.output), audio_path=aud, duration=args.duration, title=args.title)
    return 0


if __name__ == "__main__":
    sys.exit(main())
