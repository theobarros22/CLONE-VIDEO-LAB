r"""
Conversor Profissional Foto Real -> Recorte Papercraft Stop-Motion v2 Pro (`photo_to_papercraft.py`).

Pipeline de Visão Computacional & Arte Digital:
  1. Detecção facial + 5 landmarks (olhos, nariz, cantos da boca) via OpenCV YuNet ONNX
     (com fallback Haar Cascade);
  2. Isolamento real de silhueta (cabelo + cabeça + orelhas) via `cv2.grabCut` guiado
     pelos landmarks faciais + simplificação poligonal `cv2.approxPolyDP` (efeito tesoura);
  3. Filtragem `edgePreservingFilter` + Quantização perceptual K-Means em espaço CIE LAB
     (tons quentes de papel Canson 300g sem banding artificial);
  4. Traço artístico Difference-of-Gaussians (grafite/carvão suave) + relevo direcional de fibra;
  5. Chanfro triplo físico de cartolina: vinco interno, borda grossa creme `#faf4e8` facetada,
     luz de topo-esquerda e sombra de espessura de papel cortado;
  6. Exporta metadados `<saida>.meta.json` com a posição exata normalizada da boca (`mouth_x`, `mouth_y`)
     para que o kit de bocas recortadas encaixe perfeitamente no rosto real!

Uso:
  .\.venv\Scripts\python.exe scripts\photo_to_papercraft.py assets\foto.jpg -o assets\papercraft_head.png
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


def detect_face_and_landmarks(bgr: np.ndarray) -> dict | None:
    h, w = bgr.shape[:2]
    if YUNET_DEFAULT.exists():
        try:
            scale = min(1.0, 640.0 / max(h, w))
            sw, sh = max(32, int(w * scale)), max(32, int(h * scale))
            small = cv2.resize(bgr, (sw, sh), interpolation=cv2.INTER_AREA)
            det = cv2.FaceDetectorYN.create(str(YUNET_DEFAULT), "", (sw, sh), 0.55, 0.3, 5000)
            _, faces = det.detect(small)
            if faces is not None and len(faces) > 0:
                best = max(faces, key=lambda r: r[2] * r[3])
                inv = 1.0 / scale
                fx, fy, fw, fh = best[0] * inv, best[1] * inv, best[2] * inv, best[3] * inv
                re_x, re_y = best[4] * inv, best[5] * inv
                le_x, le_y = best[6] * inv, best[7] * inv
                rm_x, rm_y = best[10] * inv, best[11] * inv
                lm_x, lm_y = best[12] * inv, best[13] * inv
                return {
                    "box": (fx, fy, fw, fh),
                    "mouth": ((rm_x + lm_x) * 0.5, (rm_y + lm_y) * 0.5),
                    "mouth_w": float(np.hypot(lm_x - rm_x, lm_y - rm_y)),
                    "eyes": ((re_x + le_x) * 0.5, (re_y + le_y) * 0.5),
                }
        except Exception:
            pass

    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    if cascade_path.exists():
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        detector = cv2.CascadeClassifier(str(cascade_path))
        faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(48, 48))
        if len(faces) > 0:
            x, y, fw, fh = max(faces, key=lambda r: r[2] * r[3])
            return {
                "box": (float(x), float(y), float(fw), float(fh)),
                "mouth": (x + fw * 0.5, y + fh * 0.76),
                "mouth_w": float(fw * 0.36),
                "eyes": (x + fw * 0.5, y + fh * 0.38),
            }
    return None


def crop_around_subject(bgr: np.ndarray, face_info: dict | None) -> tuple[np.ndarray, dict]:
    h, w = bgr.shape[:2]
    if face_info is not None:
        fx, fy, fw, fh = face_info["box"]
        cx = fx + fw * 0.5
        cy = fy + fh * 0.42  # puxa para cima para preservar todo o topo do cabelo
        side = max(fw, fh) * 2.15
        x0 = int(max(0, round(cx - side * 0.5)))
        y0 = int(max(0, round(cy - side * 0.5)))
        x1 = int(min(w, round(x0 + side)))
        y1 = int(min(h, round(y0 + side)))
        crop = bgr[y0:y1, x0:x1]
        ch, cw = crop.shape[:2]
        mx = (face_info["mouth"][0] - x0) / max(1, cw)
        my = (face_info["mouth"][1] - y0) / max(1, ch)
        mw = face_info["mouth_w"] / max(1, cw)
        ey = (face_info["eyes"][1] - y0) / max(1, ch)
        return crop, {
            "face_detected": True,
            "raw_face_rel": ((fx - x0) / max(1, cw), (fy - y0) / max(1, ch), fw / max(1, cw), fh / max(1, ch)),
            "mouth_x_norm": float(np.clip(mx, 0.25, 0.75)),
            "mouth_y_norm": float(np.clip(my, 0.45, 0.88)),
            "mouth_width_norm": float(np.clip(mw, 0.12, 0.42)),
            "eye_line_y_norm": float(np.clip(ey, 0.25, 0.65)),
        }

    side = min(h, w)
    x0 = (w - side) // 2
    y0 = int((h - side) * 0.18)
    return bgr[y0 : y0 + side, x0 : x0 + side], {
        "face_detected": False,
        "raw_face_rel": None,
        "mouth_x_norm": 0.50,
        "mouth_y_norm": 0.69,
        "mouth_width_norm": 0.20,
        "eye_line_y_norm": 0.44,
    }


def segment_scissor_silhouette(canvas_bgr: np.ndarray, pad: int, meta: dict, use_grabcut: bool = True) -> np.ndarray:
    size = canvas_bgr.shape[0]
    inner = size - pad * 2
    mask = np.zeros((size, size), dtype=np.uint8)

    if use_grabcut:
        gc_mask = np.full((size, size), cv2.GC_BGD, dtype=np.uint8)
        # Região provável de cabeça + cabelo + pescoço
        cv2.ellipse(
            gc_mask,
            (size // 2, int(size * 0.50)),
            (int(inner * 0.44), int(inner * 0.47)),
            0,
            0,
            360,
            cv2.GC_PR_FGD,
            -1,
        )
        if meta.get("raw_face_rel"):
            rx, ry, rw, rh = meta["raw_face_rel"]
            fx0 = int(pad + rx * inner)
            fy0 = int(pad + ry * inner)
            fw_px = int(rw * inner)
            fh_px = int(rh * inner)
            # Núcleo garantido do rosto + coroa de cabelo
            cv2.ellipse(
                gc_mask,
                (fx0 + fw_px // 2, fy0 + int(fh_px * 0.45)),
                (max(12, int(fw_px * 0.40)), max(14, int(fh_px * 0.54))),
                0,
                0,
                360,
                cv2.GC_FGD,
                -1,
            )
        else:
            cv2.ellipse(
                gc_mask,
                (size // 2, int(size * 0.52)),
                (int(inner * 0.25), int(inner * 0.30)),
                0,
                0,
                360,
                cv2.GC_FGD,
                -1,
            )

        bgd_model = np.zeros((1, 65), np.float64)
        fgd_model = np.zeros((1, 65), np.float64)
        try:
            small_s = 256
            small_bgr = cv2.resize(canvas_bgr, (small_s, small_s), interpolation=cv2.INTER_AREA)
            small_gc = cv2.resize(gc_mask, (small_s, small_s), interpolation=cv2.INTER_NEAREST)
            cv2.grabCut(small_bgr, small_gc, None, bgd_model, fgd_model, 4, cv2.GC_INIT_WITH_MASK)
            fg = np.where((small_gc == cv2.GC_FGD) | (small_gc == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
            mask = cv2.resize(fg, (size, size), interpolation=cv2.INTER_LINEAR)
            _, mask = cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)
        except Exception:
            mask[:] = 0

    # Valida se a máscara GrabCut tem área saudável; senão usa polígono artesanal de segurança
    fg_ratio = float(np.count_nonzero(mask)) / float(size * size)
    if fg_ratio < 0.12 or fg_ratio > 0.78:
        mask[:] = 0
        rng = np.random.default_rng(42)
        pts = []
        sides = 18
        for i in range(sides):
            ang = (i / sides) * 2 * np.pi - np.pi / 2
            r = size * 0.38 * (0.95 + rng.uniform(-0.025, 0.04))
            pts.append([int(size * 0.5 + np.cos(ang) * r * 0.94), int(size * 0.5 + np.sin(ang) * r * 1.04)])
        cv2.fillPoly(mask, [np.array(pts, dtype=np.int32)], 255)
        return mask

    # Limpa ilhas soltas e facetiza o contorno externo com approxPolyDP (recorte real de tesoura!)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return mask
    largest = max(contours, key=cv2.contourArea)
    epsilon = max(2.4, size * 0.0065)
    scissor_poly = cv2.approxPolyDP(largest, epsilon, True)
    clean_mask = np.zeros_like(mask)
    cv2.fillPoly(clean_mask, [scissor_poly], 255)
    return clean_mask


def stylize_canson_paper(canvas_bgr: np.ndarray, k_colors: int = 10) -> np.ndarray:
    size = canvas_bgr.shape[0]
    # 1. Preservação de bordas estilo pintura guache/colagem
    ep = cv2.edgePreservingFilter(canvas_bgr, flags=cv2.RECURS_FILTER, sigma_s=42, sigma_r=0.34)
    smooth = cv2.bilateralFilter(ep, d=7, sigmaColor=48, sigmaSpace=48)

    # 2. Quantização perceptual em espaço CIE LAB (evita manchas nas peles!)
    lab = cv2.cvtColor(smooth, cv2.COLOR_BGR2LAB)
    pixels = lab.reshape((-1, 3)).astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 0.8)
    _, labels, centers = cv2.kmeans(pixels, k_colors, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    quant_lab = centers[labels.flatten()].reshape(lab.shape).astype(np.uint8)
    poster_bgr = cv2.cvtColor(quant_lab, cv2.COLOR_LAB2BGR)

    # Aquecimento sutil estilo papel Canson creme
    warm = np.clip(
        poster_bgr.astype(np.float32) * np.array([0.94, 0.98, 1.03]) + np.array([5.0, 7.0, 10.0]),
        0,
        255,
    )

    # 3. Traço artístico Difference-of-Gaussians (grafite quente nos olhos, óculos, cabelo)
    gray = cv2.cvtColor(smooth, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g1 = cv2.GaussianBlur(gray, (3, 3), 0.7)
    g2 = cv2.GaussianBlur(gray, (9, 9), 2.1)
    dog = g1 - g2
    ink_strength = np.clip((-dog - 3.2) / 10.0, 0.0, 0.58)[:, :, None]
    charcoal_col = np.array([28.0, 32.0, 40.0])[None, None, :]
    styled = warm * (1.0 - ink_strength) + charcoal_col * ink_strength

    # 4. Textura física de fibra de papel Canson iluminada a 135°
    rng = np.random.default_rng(19)
    fine_noise = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)
    coarse_weave = cv2.GaussianBlur(rng.normal(0.0, 1.0, (size, size)).astype(np.float32), (5, 5), 1.1)
    emboss = cv2.Sobel(coarse_weave, cv2.CV_32F, 1, 1, ksize=3) * 2.4 + fine_noise * 3.1
    styled = np.clip(styled + emboss[:, :, None], 0, 255).astype(np.uint8)
    return styled


def build_diecut_cardstock(styled_bgr: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    size = styled_bgr.shape[0]
    border_px = max(7, round(size * 0.024))
    thick_px = max(2, round(size * 0.006))

    # Dilata a máscara e aplica approxPolyDP também na borda branca para manter quinas de tesoura!
    k_border = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (border_px * 2 + 1, border_px * 2 + 1))
    raw_border = cv2.dilate(alpha, k_border)
    cnts, _ = cv2.findContours(raw_border, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    mask_border = np.zeros_like(alpha)
    if cnts:
        poly_b = cv2.approxPolyDP(max(cnts, key=cv2.contourArea), max(2.0, size * 0.005), True)
        cv2.fillPoly(mask_border, [poly_b], 255)
    else:
        mask_border = raw_border

    k_outer = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    mask_outer = cv2.dilate(mask_border, k_outer)

    # Sombra de espessura da cartolina deslocada p/ baixo-direita
    M_thick = np.float32([[1, 0, thick_px], [0, 1, thick_px + 1]])
    mask_thickness = cv2.warpAffine(mask_outer, M_thick, (size, size))

    out_bgra = np.zeros((size, size, 4), dtype=np.uint8)
    # 1. Espessura escura lateral do papel cartão 300g
    out_bgra[mask_thickness > 0] = (138, 154, 168, 255)
    # 2. Linha fina de corte externa
    out_bgra[mask_outer > 0] = (28, 33, 40, 255)
    # 3. Borda grossa creme die-cut (#faf4e8 -> BGR 232, 244, 250) com leve fibra
    rng = np.random.default_rng(5)
    paper_rim_noise = rng.integers(-4, 5, (size, size, 1), dtype=np.int16)
    rim_bgr = np.clip(np.array([232, 244, 250], dtype=np.int16) + paper_rim_noise, 0, 255).astype(np.uint8)
    b_idx = mask_border > 0
    out_bgra[b_idx, :3] = rim_bgr[b_idx]
    out_bgra[b_idx, 3] = 255

    # 4. Vinco interno de 1px entre a ilustração e a borda branca
    k_inner = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    crease = cv2.dilate(alpha, k_inner) > alpha
    out_bgra[crease] = (185, 198, 208, 255)

    # 5. Ilustração Canson interna
    fg_idx = alpha > 0
    out_bgra[fg_idx, :3] = styled_bgr[fg_idx]
    out_bgra[fg_idx, 3] = 255
    return out_bgra


def photo_to_papercraft(
    input_path: Path,
    output_path: Path,
    size: int = 512,
    k_colors: int = 10,
    remove_uniform_bg: bool = True,
) -> tuple[Path, dict]:
    raw = cv2.imdecode(np.fromfile(str(input_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if raw is None:
        raise ValueError(f"Não foi possível abrir a imagem: {input_path}")

    face_info = detect_face_and_landmarks(raw)
    cropped, meta = crop_around_subject(raw, face_info)

    pad = int(round(size * 0.085))
    inner = size - pad * 2
    resized = cv2.resize(cropped, (inner, inner), interpolation=cv2.INTER_AREA)

    canvas_bgr = np.zeros((size, size, 3), dtype=np.uint8)
    # Preenche borda externa com mediana das quinas para ajudar o GrabCut
    edge_col = np.median(
        np.vstack([resized[0, :], resized[-1, :], resized[:, 0], resized[:, -1]]), axis=0
    ).astype(np.uint8)
    canvas_bgr[:] = edge_col
    canvas_bgr[pad : pad + inner, pad : pad + inner] = resized

    alpha = segment_scissor_silhouette(canvas_bgr, pad, meta, use_grabcut=remove_uniform_bg)
    styled = stylize_canson_paper(canvas_bgr, k_colors=k_colors)
    out_bgra = build_diecut_cardstock(styled, alpha)

    # Ajusta coordenadas normalizadas da boca para o espaço final (com padding!)
    final_mx = (pad + meta["mouth_x_norm"] * inner) / size
    final_my = (pad + meta["mouth_y_norm"] * inner) / size
    final_mw = (meta["mouth_width_norm"] * inner) / size
    meta_out = {
        "source": str(input_path),
        "size": size,
        "face_detected": meta["face_detected"],
        "mouth_x_norm": round(float(final_mx), 4),
        "mouth_y_norm": round(float(final_my), 4),
        "mouth_width_norm": round(float(final_mw), 4),
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(".png", out_bgra)
    if not ok:
        raise RuntimeError("Falha ao codificar PNG de saída.")
    encoded.tofile(str(output_path))

    meta_path = output_path.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta_out, indent=2, ensure_ascii=False), encoding="utf-8")
    return output_path, meta_out


def main() -> None:
    parser = argparse.ArgumentParser(description="Converte foto real em recorte PNG Papercraft Stop-Motion Pro.")
    parser.add_argument("input", type=Path, help="Caminho da foto real (JPG/PNG/WebP)")
    parser.add_argument("-o", "--output", type=Path, default=Path("assets/papercraft_cutout.png"), help="PNG de saída")
    parser.add_argument("--size", type=int, default=512, help="Resolução quadrada do recorte (padrão: 512)")
    parser.add_argument("--colors", type=int, default=10, help="Camadas de cor Canson LAB (padrão: 10)")
    parser.add_argument("--keep-bg", action="store_true", help="Desativar recorte semântico GrabCut")
    args = parser.parse_args()

    saved, meta = photo_to_papercraft(
        args.input,
        args.output,
        size=args.size,
        k_colors=args.colors,
        remove_uniform_bg=not args.keep_bg,
    )
    print(f"Papercraft Pro salvo em: {saved.resolve()} | face={meta['face_detected']} | boca=({meta['mouth_x_norm']}, {meta['mouth_y_norm']})")


if __name__ == "__main__":
    main()
