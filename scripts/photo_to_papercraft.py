r"""
Conversor Profissional Foto Real -> Papercraft v3 Neural (`photo_to_papercraft.py`).

Correções estruturais definitivas:
  1. TRAVA ANTI-ABERRAÇÃO: Nunca recorta uma cena inteira num círculo quando não há rosto
     humano real (`valid_head = False` quando YuNet não acha rosto real);
  2. DETECÇÃO MULTI-ROSTO (`detect_all_faces_and_landmarks`): Se a foto tiver 1, 2, 3 ou 4+
     pessoas (ex.: banda, dupla, família), isola CADA ROSTO SEPARADAMENTE da esquerda para a
     direita, para distribuir cada pessoa num integrante diferente da banda!
  3. REMOÇÃO NEURAL DE FUNDO (`rvm_mobilenetv3_fp32.onnx`): Arranca 100% da parede/fundo da
     foto preservando exatamente o contorno real do cabelo, orelhas e maxilar + corte anatômico
     limpo na altura do queixo/pescoço (zero "bolacha redonda com fundo atrás"!);
  4. MODO FOTO REAL INTEIRA EM CAMADAS (`extract_full_photo_papercraft_layers`): Separa a(s)
     pessoa(s) inteira(s) (com a própria roupa e corpo reais da foto!) do fundo real da foto,
     estiliza ambos em papel Canson 300g com borda `#faf4e8` e devolve coordenadas exatas dos
     lábios para animar a própria foto real sem colar cabeça em bonequinho!
"""

from __future__ import annotations

import argparse
import json
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

from pathlib import Path
import cv2
import numpy as np


YUNET_DEFAULT = Path.home() / ".cache" / "rea-video" / "models" / "face_detection_yunet_2023mar.onnx"
VOLLARE_ROOT = Path(os.environ.get("VOLLARE_ROOT", r"L:\vollare-studio"))
RVM_DEFAULT = Path(os.environ.get("RVM_MODEL_PATH", str(VOLLARE_ROOT / "nucleo" / "modelos" / "rvm_mobilenetv3_fp32.onnx")))


def detect_all_faces_and_landmarks(bgr: np.ndarray) -> list[dict]:
    """Detecta todos os rostos humanos reais na imagem ordenados da esquerda para a direita."""
    h, w = bgr.shape[:2]
    results: list[dict] = []

    if YUNET_DEFAULT.exists():
        try:
            scale = min(1.0, 768.0 / max(h, w))
            sw, sh = max(32, int(w * scale)), max(32, int(h * scale))
            small = cv2.resize(bgr, (sw, sh), interpolation=cv2.INTER_AREA)
            det = cv2.FaceDetectorYN.create(str(YUNET_DEFAULT), "", (sw, sh), 0.78, 0.3, 5000)
            _, faces = det.detect(small)
            if faces is not None and len(faces) > 0:
                inv = 1.0 / scale
                for f in faces:
                    score = float(f[14])
                    fx, fy, fw, fh = float(f[0] * inv), float(f[1] * inv), float(f[2] * inv), float(f[3] * inv)
                    if score < 0.78 or fw < max(36.0, min(w, h) * 0.07):
                        continue
                    re_x, re_y = float(f[4] * inv), float(f[5] * inv)
                    le_x, le_y = float(f[6] * inv), float(f[7] * inv)
                    rm_x, rm_y = float(f[10] * inv), float(f[11] * inv)
                    lm_x, lm_y = float(f[12] * inv), float(f[13] * inv)
                    results.append(
                        {
                            "box": (fx, fy, fw, fh),
                            "mouth": ((rm_x + lm_x) * 0.5, (rm_y + lm_y) * 0.5),
                            "mouth_w": float(np.hypot(lm_x - rm_x, lm_y - rm_y)),
                            "eyes": ((re_x + le_x) * 0.5, (re_y + le_y) * 0.5),
                            "score": score,
                        }
                    )
        except Exception:
            pass

    results.sort(key=lambda d: d["box"][0])
    return results


def detect_face_and_landmarks(bgr: np.ndarray) -> dict | None:
    faces = detect_all_faces_and_landmarks(bgr)
    if not faces:
        return None
    return max(faces, key=lambda r: r["box"][2] * r["box"][3])


def _predict_rvm_alpha(bgr: np.ndarray) -> np.ndarray | None:
    """Roda Robust Video/Portrait Matting em CPU leve (~35ms) para remover 100% do fundo da foto."""
    if not RVM_DEFAULT.is_file():
        return None
    try:
        import onnxruntime as ort  # type: ignore

        h, w = bgr.shape[:2]
        scale = min(1.0, 512.0 / max(h, w))
        sw = max(32, (int(w * scale) // 16) * 16)
        sh = max(32, (int(h * scale) // 16) * 16)
        rgb = cv2.cvtColor(cv2.resize(bgr, (sw, sh), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        x = rgb.transpose(2, 0, 1)[None].astype(np.float32) / 255.0

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.enable_cpu_mem_arena = False
        opts.enable_mem_pattern = False
        sess = ort.InferenceSession(str(RVM_DEFAULT), sess_options=opts, providers=["CPUExecutionProvider"])
        z = np.zeros([1, 1, 1, 1], dtype=np.float32)
        ds = np.array([1.0], dtype=np.float32)
        _fgr, pha, *_ = sess.run(None, {"src": x, "r1i": z, "r2i": z, "r3i": z, "r4i": z, "downsample_ratio": ds})
        alpha_small = (pha[0, 0] * 255.0).clip(0, 255).astype(np.uint8)
        return cv2.resize(alpha_small, (w, h), interpolation=cv2.INTER_LINEAR)
    except Exception:
        return None


def crop_head_with_alpha(bgr: np.ndarray, full_alpha: np.ndarray | None, face_info: dict) -> tuple[np.ndarray, np.ndarray, dict]:
    """Recorta apenas cabeça + cabelo + orelhas de UMA pessoa real, zerando ombros/fundo."""
    h, w = bgr.shape[:2]
    fx, fy, fw, fh = face_info["box"]
    mx_abs, my_abs = face_info["mouth"]
    ex_abs, ey_abs = face_info["eyes"]

    # Caixa centrada no rosto com folga p/ cabelo em cima e corte logo abaixo do queixo!
    cx = fx + fw * 0.5
    chin_y = max(fy + fh, my_abs + fh * 0.24)
    top_y = max(0.0, fy - fh * 0.58)
    bot_y = min(float(h), chin_y + fh * 0.08)
    box_h = max(32.0, bot_y - top_y)
    box_w = box_h * 0.96
    x0 = int(max(0, round(cx - box_w * 0.5)))
    x1 = int(min(w, round(cx + box_w * 0.5)))
    y0 = int(round(top_y))
    y1 = int(round(bot_y))

    crop_bgr = bgr[y0:y1, x0:x1].copy()
    ch, cw = crop_bgr.shape[:2]

    # Máscara anatômica de cabeça/cabelo (impede que o peito/camisa ou pessoas vizinhas entrem!)
    anat = np.zeros((ch, cw), dtype=np.uint8)
    f_cx = int(np.clip(cx - x0, 0, cw - 1))
    f_cy = int(np.clip((fy + fh * 0.36) - y0, 0, ch - 1))
    rx = int(max(12, fw * 0.78))
    ry = int(max(14, (y1 - y0) * 0.48))
    cv2.ellipse(anat, (f_cx, f_cy), (rx, ry), 0, 0, 360, 255, -1)
    # Garante corte limpo abaixo do queixo
    chin_cut_y = int(np.clip(chin_y - y0 + fh * 0.04, 8, ch))
    anat[chin_cut_y:, :] = 0

    if full_alpha is not None:
        crop_rvm = full_alpha[y0:y1, x0:x1]
        _, bin_rvm = cv2.threshold(crop_rvm, 115, 255, cv2.THRESH_BINARY)
        head_mask = cv2.bitwise_and(bin_rvm, anat)
    else:
        # Fallback GrabCut estritamente ancorado no rosto real detectado
        gc = np.full((ch, cw), cv2.GC_BGD, dtype=np.uint8)
        gc[anat > 0] = cv2.GC_PR_FGD
        core_rx = int(max(8, fw * 0.36))
        core_ry = int(max(10, fh * 0.46))
        core_cy = int(np.clip((fy + fh * 0.48) - y0, 0, ch - 1))
        cv2.ellipse(gc, (f_cx, core_cy), (core_rx, core_ry), 0, 0, 360, cv2.GC_FGD, -1)
        bgd_m = np.zeros((1, 65), np.float64)
        fgd_m = np.zeros((1, 65), np.float64)
        try:
            cv2.grabCut(crop_bgr, gc, None, bgd_m, fgd_m, 4, cv2.GC_INIT_WITH_MASK)
            head_mask = np.where((gc == cv2.GC_FGD) | (gc == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
            head_mask = cv2.bitwise_and(head_mask, anat)
        except Exception:
            head_mask = anat

    # Se a máscara ficou vazia, usa a elipse justa do próprio rosto/cabelo (NUNCA o quadro inteiro!)
    if np.count_nonzero(head_mask) < (ch * cw * 0.08):
        head_mask = np.zeros((ch, cw), dtype=np.uint8)
        cv2.ellipse(head_mask, (f_cx, int(np.clip((fy + fh * 0.44) - y0, 0, ch - 1))), (int(fw * 0.56), int(fh * 0.66)), 0, 0, 360, 255, -1)

    meta = {
        "face_detected": True,
        "valid_head": True,
        "mouth_x_norm": float(np.clip((mx_abs - x0) / max(1, cw), 0.25, 0.75)),
        "mouth_y_norm": float(np.clip((my_abs - y0) / max(1, ch), 0.45, 0.90)),
        "mouth_width_norm": float(np.clip(face_info["mouth_w"] / max(1, cw), 0.12, 0.45)),
        "eye_line_y_norm": float(np.clip((ey_abs - y0) / max(1, ch), 0.20, 0.68)),
    }
    return crop_bgr, head_mask, meta


def stylize_canson_paper(canvas_bgr: np.ndarray, k_colors: int = 10) -> np.ndarray:
    h, w = canvas_bgr.shape[:2]
    ep = cv2.edgePreservingFilter(canvas_bgr, flags=cv2.RECURS_FILTER, sigma_s=38, sigma_r=0.30)
    smooth = cv2.bilateralFilter(ep, d=7, sigmaColor=42, sigmaSpace=42)

    lab = cv2.cvtColor(smooth, cv2.COLOR_BGR2LAB)
    pixels = lab.reshape((-1, 3)).astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 18, 0.9)
    _, labels, centers = cv2.kmeans(pixels, k_colors, None, criteria, 2, cv2.KMEANS_PP_CENTERS)
    quant_lab = centers[labels.flatten()].reshape(lab.shape).astype(np.uint8)
    poster_bgr = cv2.cvtColor(quant_lab, cv2.COLOR_LAB2BGR)

    warm = np.clip(
        poster_bgr.astype(np.float32) * np.array([0.95, 0.99, 1.03]) + np.array([4.0, 6.0, 9.0]),
        0,
        255,
    )

    gray = cv2.cvtColor(smooth, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g1 = cv2.GaussianBlur(gray, (3, 3), 0.7)
    g2 = cv2.GaussianBlur(gray, (9, 9), 2.1)
    dog = g1 - g2
    ink_strength = np.clip((-dog - 3.4) / 10.5, 0.0, 0.55)[:, :, None]
    charcoal_col = np.array([28.0, 32.0, 40.0])[None, None, :]
    styled = warm * (1.0 - ink_strength) + charcoal_col * ink_strength

    rng = np.random.default_rng(19)
    fine_noise = rng.integers(-4, 5, (h, w, 1), dtype=np.int16)
    return np.clip(styled.astype(np.int16) + fine_noise, 0, 255).astype(np.uint8)


def build_diecut_cardstock(styled_bgr: np.ndarray, raw_alpha: np.ndarray) -> np.ndarray:
    """Facetiza suavemente o contorno real do cabelo/rosto e adiciona borda fina Canson `#faf4e8`."""
    h, w = styled_bgr.shape[:2]
    ref_s = min(h, w)

    mask = cv2.morphologyEx(raw_alpha, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    alpha = np.zeros_like(mask)
    if cnts:
        largest = max(cnts, key=cv2.contourArea)
        poly = cv2.approxPolyDP(largest, max(1.8, ref_s * 0.0045), True)
        cv2.fillPoly(alpha, [poly], 255)
    else:
        alpha = mask

    border_px = max(5, round(ref_s * 0.018))
    thick_px = max(2, round(ref_s * 0.005))

    k_border = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (border_px * 2 + 1, border_px * 2 + 1))
    raw_border = cv2.dilate(alpha, k_border)
    cnts_b, _ = cv2.findContours(raw_border, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    mask_border = np.zeros_like(alpha)
    if cnts_b:
        poly_b = cv2.approxPolyDP(max(cnts_b, key=cv2.contourArea), max(1.8, ref_s * 0.004), True)
        cv2.fillPoly(mask_border, [poly_b], 255)
    else:
        mask_border = raw_border

    mask_outer = cv2.dilate(mask_border, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    M_thick = np.float32([[1, 0, thick_px], [0, 1, thick_px + 1]])
    mask_thickness = cv2.warpAffine(mask_outer, M_thick, (w, h))

    out_bgra = np.zeros((h, w, 4), dtype=np.uint8)
    out_bgra[mask_thickness > 0] = (138, 154, 168, 255)
    out_bgra[mask_outer > 0] = (28, 33, 40, 255)
    out_bgra[mask_border > 0] = (232, 244, 250, 255)
    crease = cv2.dilate(alpha, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))) > alpha
    out_bgra[crease] = (185, 198, 208, 255)

    fg_idx = alpha > 0
    out_bgra[fg_idx, :3] = styled_bgr[fg_idx]
    out_bgra[fg_idx, 3] = 255
    return out_bgra


def _render_single_face_cutout(bgr: np.ndarray, full_alpha: np.ndarray | None, face_info: dict, out_png: Path, size: int = 512, k_colors: int = 10) -> dict:
    crop_bgr, head_mask, meta = crop_head_with_alpha(bgr, full_alpha, face_info)
    pad = int(round(size * 0.08))
    inner = size - pad * 2

    ch, cw = crop_bgr.shape[:2]
    scale = min(inner / max(1, cw), inner / max(1, ch))
    nw, nh = max(16, int(round(cw * scale))), max(16, int(round(ch * scale)))
    ox = pad + (inner - nw) // 2
    oy = pad + (inner - nh) // 2

    canvas_bgr = np.full((size, size, 3), 240, dtype=np.uint8)
    canvas_mask = np.zeros((size, size), dtype=np.uint8)
    canvas_bgr[oy : oy + nh, ox : ox + nw] = cv2.resize(crop_bgr, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas_mask[oy : oy + nh, ox : ox + nw] = cv2.resize(head_mask, (nw, nh), interpolation=cv2.INTER_NEAREST)

    styled = stylize_canson_paper(canvas_bgr, k_colors=k_colors)
    out_bgra = build_diecut_cardstock(styled, canvas_mask)

    final_mx = (ox + meta["mouth_x_norm"] * nw) / size
    final_my = (oy + meta["mouth_y_norm"] * nh) / size
    final_mw = (meta["mouth_width_norm"] * nw) / size

    out_png.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(".png", out_bgra)
    if not ok:
        raise RuntimeError("Falha ao salvar PNG de cabeça recortada.")
    encoded.tofile(str(out_png))
    return {
        "path": str(out_png),
        "mouth_x_norm": round(float(final_mx), 4),
        "mouth_y_norm": round(float(final_my), 4),
        "mouth_width_norm": round(float(final_mw), 4),
    }


def photo_to_papercraft(
    input_path: Path,
    output_path: Path,
    size: int = 512,
    k_colors: int = 10,
    remove_uniform_bg: bool = True,
) -> tuple[Path, dict]:
    """
    Extrai rostos humanos reais em cartolina Canson sem fundo!
    - Se houver múltiplos rostos (ex.: banda/dupla), salva o principal em `output_path`
      e os demais em `<stem>_member_2.png`..`4.png`, registrando todos em `.meta.json`!
    - Se NÃO houver nenhum rosto humano real (ex.: print aberto de cenário/animação),
      marca `face_detected: False` e `valid_head: False` para NUNCA colar a cena na cara de um boneco!
    """
    raw = cv2.imdecode(np.fromfile(str(input_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if raw is None:
        raise ValueError(f"Não foi possível abrir a imagem: {input_path}")

    faces = detect_all_faces_and_landmarks(raw)
    if not faces:
        # TRAVA ANTI-ABERRAÇÃO: Não inventa cabeça redonda com cena inteira dentro!
        meta_none = {
            "source": str(input_path),
            "size": size,
            "face_detected": False,
            "valid_head": False,
            "faces_count": 0,
            "members": [],
            "mouth_x_norm": 0.5,
            "mouth_y_norm": 0.69,
            "mouth_width_norm": 0.2,
        }
        meta_path = output_path.with_suffix(".meta.json")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        meta_path.write_text(json.dumps(meta_none, indent=2, ensure_ascii=False), encoding="utf-8")
        return output_path, meta_none

    full_alpha = _predict_rvm_alpha(raw) if remove_uniform_bg else None

    # Escolhe o maior rosto como vocalista ('star') e só usa rostos adicionais se tiverem escala de co-protagonista (ignora figurantes desfocados no fundo!)
    star_face = max(faces, key=lambda r: r["box"][2] * r["box"][3])
    star_w = star_face["box"][2]
    others = [f for f in faces if f is not star_face and f["box"][2] >= star_w * 0.48 and f["score"] >= 0.82][:3]
    ordered = [star_face] + others
    slot_names = ["star", "left", "right", "drummer"]

    members_meta: list[dict] = []
    star_res: dict = {}
    for idx, f_info in enumerate(ordered):
        slot = slot_names[idx]
        target_png = output_path if idx == 0 else output_path.with_name(f"{output_path.stem}_{slot}.png")
        info = _render_single_face_cutout(raw, full_alpha, f_info, target_png, size=size, k_colors=k_colors)
        info["slot"] = slot
        members_meta.append(info)
        if idx == 0:
            star_res = info

    meta_out = {
        "source": str(input_path),
        "size": size,
        "face_detected": True,
        "valid_head": True,
        "faces_count": len(faces),
        "members": members_meta,
        "mouth_x_norm": star_res["mouth_x_norm"],
        "mouth_y_norm": star_res["mouth_y_norm"],
        "mouth_width_norm": star_res["mouth_width_norm"],
    }
    meta_path = output_path.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta_out, indent=2, ensure_ascii=False), encoding="utf-8")
    return output_path, meta_out


def extract_full_photo_papercraft_layers(input_path: Path, out_dir: Path, target_w: int = 1080, target_h: int = 1920) -> dict:
    """
    Modo FOTO REAL INTEIRA -> Diorama Papercraft 2.5D:
    Mantém o próprio corpo, roupa e pose reais da(s) pessoa(s) da foto!
    Separa Pessoa(s) (Z-Foreground com borda Canson `#faf4e8`) do Fundo Real da Foto (Z-Background Canson).
    """
    raw = cv2.imdecode(np.fromfile(str(input_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if raw is None:
        raise ValueError(f"Não foi possível abrir a imagem: {input_path}")

    ih, iw = raw.shape[:2]
    scale = max(target_w / iw, target_h / ih)
    nw, nh = int(round(iw * scale)), int(round(ih * scale))
    resized = cv2.resize(raw, (nw, nh), interpolation=cv2.INTER_LANCZOS4)
    x0 = (nw - target_w) // 2
    y0 = max(0, int((nh - target_h) * 0.25))
    scene_bgr = resized[y0 : y0 + target_h, x0 : x0 + target_w].copy()

    # Estiliza cena inteira em papel Canson (em meia resolução p/ velocidade e memória baixa, depois escala)
    half_bgr = cv2.resize(scene_bgr, (target_w // 2, target_h // 2), interpolation=cv2.INTER_AREA)
    styled_half = stylize_canson_paper(half_bgr, k_colors=11)
    styled_full = cv2.resize(styled_half, (target_w, target_h), interpolation=cv2.INTER_LINEAR)

    # Fundo desfocado artístico para paralaxe 2.5D
    bg_blur = cv2.GaussianBlur(styled_full, (25, 25), 7.0)
    bg_dark = cv2.convertScaleAbs(bg_blur, alpha=0.88, beta=-6)

    rvm_alpha = _predict_rvm_alpha(scene_bgr)
    has_fg_layer = False
    fg_bgra = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    if rvm_alpha is not None:
        _, bin_fg = cv2.threshold(rvm_alpha, 115, 255, cv2.THRESH_BINARY)
        fg_cov = float(np.count_nonzero(bin_fg)) / float(target_w * target_h)
        if 0.03 <= fg_cov <= 0.96:
            fg_half = cv2.resize(bin_fg, (target_w // 2, target_h // 2), interpolation=cv2.INTER_NEAREST)
            card_half = build_diecut_cardstock(styled_half, fg_half)
            fg_bgra = cv2.resize(card_half, (target_w, target_h), interpolation=cv2.INTER_LINEAR)
            has_fg_layer = True

    faces = detect_all_faces_and_landmarks(scene_bgr)
    mouth_xy = None
    mouth_w = 56.0
    if faces:
        best_f = max(faces, key=lambda r: r["box"][2] * r["box"][3])
        mouth_xy = (float(best_f["mouth"][0]), float(best_f["mouth"][1]))
        mouth_w = float(best_f["mouth_w"])

    out_dir.mkdir(parents=True, exist_ok=True)
    stem = input_path.stem
    bg_path = out_dir / f"_{stem}_scene_bg.jpg"
    full_path = out_dir / f"_{stem}_scene_styled.jpg"
    fg_path = out_dir / f"_{stem}_scene_fg.png"

    cv2.imencode(".jpg", bg_dark if has_fg_layer else styled_full, [cv2.IMWRITE_JPEG_QUALITY, 94])[1].tofile(str(bg_path))
    cv2.imencode(".jpg", styled_full, [cv2.IMWRITE_JPEG_QUALITY, 94])[1].tofile(str(full_path))
    if has_fg_layer:
        cv2.imencode(".png", fg_bgra)[1].tofile(str(fg_path))

    return {
        "bg_path": bg_path,
        "fg_path": fg_path if has_fg_layer else None,
        "styled_full_path": full_path,
        "has_fg_layer": has_fg_layer,
        "faces_count": len(faces),
        "mouth_xy": mouth_xy,
        "mouth_w": mouth_w,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Converte foto real em recorte PNG Papercraft Stop-Motion v3 Neural.")
    parser.add_argument("input", type=Path, help="Caminho da foto real (JPG/PNG/WebP)")
    parser.add_argument("-o", "--output", type=Path, default=Path("assets/papercraft_cutout.png"), help="PNG de saída")
    parser.add_argument("--size", type=int, default=512, help="Resolução quadrada do recorte (padrão: 512)")
    parser.add_argument("--colors", type=int, default=10, help="Camadas de cor Canson LAB (padrão: 10)")
    parser.add_argument("--keep-bg", action="store_true", help="Desativar recorte neural RVM")
    args = parser.parse_args()

    saved, meta = photo_to_papercraft(
        args.input,
        args.output,
        size=args.size,
        k_colors=args.colors,
        remove_uniform_bg=not args.keep_bg,
    )
    print(f"Salvo: {saved.resolve()} | Rostos reais detectados: {meta.get('faces_count', 0)}")


if __name__ == "__main__":
    main()
