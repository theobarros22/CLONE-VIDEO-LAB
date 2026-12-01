r"""
Conversor Artístico Foto Real -> Boneco de Papel ("Estilo Banda de Papel") v4 (`photo_to_papercraft.py`).

Em vez de recortar e colar uma foto realista crua sobre um boneco (efeito JibJab), este motor
transforma cada pessoa real da foto em um **Boneco de Papel Recortado Autêntico** pertencente ao
mesmo universo visual da banda:
  1. Extrai o DNA Visual de cada pessoa detectada pelo YuNet + RVM:
     - `skin_hex`: tom real de pele calibrado p/ papel Canson (aplicado na cabeça, pescoço, braços e mãos!);
     - `hair_hex` + `hair_style` (`curly_afro`, `curly_long`, `long_straight`, `short_tuft`, `buzz`):
       mede volume da coroa e laterais da cabeça para construir o cabelo em camadas de papel recortado;
     - `has_beard` + `has_mustache`: detecta barba/bigode reais comparando luminância do maxilar/buço com a pele;
     - `shirt_hex` + `undershirt_hex`: extrai as cores reais da roupa do tronco da pessoa na foto;
     - `plaque_thumb_b64`: miniatura quadrada da foto real para o selo do álbum na placa superior
       (exatamente como no vídeo original de A Banda de Papel!).
  2. Gera também um avatar PNG (`<saida>.png`) já desenhado como **Boneco de Papel Chibi** para o
     Media Pool / Reference Viewer, além do modo `extract_full_photo_papercraft_layers` para cenas inteiras.
"""

from __future__ import annotations

import argparse
import base64
import json
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ.setdefault("OMP_NUM_THREADS", "2")

from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw


YUNET_DEFAULT = Path.home() / ".cache" / "rea-video" / "models" / "face_detection_yunet_2023mar.onnx"
VOLLARE_ROOT = Path(os.environ.get("VOLLARE_ROOT", r"L:\vollare-studio"))
RVM_DEFAULT = Path(os.environ.get("RVM_MODEL_PATH", str(VOLLARE_ROOT / "nucleo" / "modelos" / "rvm_mobilenetv3_fp32.onnx")))


def _bgr_to_hex(bgr_triplet: np.ndarray | tuple[float, float, float]) -> str:
    b, g, r = [int(np.clip(round(float(c)), 0, 255)) for c in bgr_triplet]
    return f"#{r:02x}{g:02x}{b:02x}"


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    s = h.lstrip("#")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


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
                    nt_x, nt_y = float(f[8] * inv), float(f[9] * inv)
                    rm_x, rm_y = float(f[10] * inv), float(f[11] * inv)
                    lm_x, lm_y = float(f[12] * inv), float(f[13] * inv)
                    results.append(
                        {
                            "box": (fx, fy, fw, fh),
                            "nose": (nt_x, nt_y),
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


def _predict_rvm_alpha(bgr: np.ndarray) -> np.ndarray | None:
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


def _sample_patch_median(bgr: np.ndarray, x0: float, y0: float, x1: float, y1: float, fallback_bgr: tuple[int, int, int]) -> np.ndarray:
    h, w = bgr.shape[:2]
    ix0, ix1 = int(np.clip(round(x0), 0, w - 1)), int(np.clip(round(x1), 1, w))
    iy0, iy1 = int(np.clip(round(y0), 0, h - 1)), int(np.clip(round(y1), 1, h))
    if ix1 <= ix0 + 1 or iy1 <= iy0 + 1:
        return np.array(fallback_bgr, dtype=np.float32)
    patch = bgr[iy0:iy1, ix0:ix1].reshape(-1, 3)
    return np.median(patch, axis=0).astype(np.float32)


def _extract_single_person_dna(bgr: np.ndarray, alpha: np.ndarray | None, face: dict) -> dict:
    """Converte as feições reais de uma pessoa em parâmetros artísticos de Boneco de Papel."""
    h, w = bgr.shape[:2]
    fx, fy, fw, fh = face["box"]
    ex, ey = face["eyes"]
    nx, ny = face.get("nose", (fx + fw * 0.5, fy + fh * 0.56))
    mx, my = face["mouth"]

    # 1. Tom real da pele (testa + maçãs do rosto), suavizado p/ paleta pastel-quente de cartolina Canson!
    p_forehead = _sample_patch_median(bgr, fx + fw * 0.30, fy + fh * 0.10, fx + fw * 0.70, fy + fh * 0.26, (150, 178, 215))
    p_cheek_l = _sample_patch_median(bgr, fx + fw * 0.14, ey + fh * 0.08, fx + fw * 0.34, my - fh * 0.04, (150, 178, 215))
    p_cheek_r = _sample_patch_median(bgr, fx + fw * 0.66, ey + fh * 0.08, fx + fw * 0.86, my - fh * 0.04, (150, 178, 215))
    raw_skin_bgr = np.median(np.vstack([p_forehead, p_cheek_l, p_cheek_r]), axis=0)
    # Aquece e ilumina sutilmente como cartolina fosca (evita sombra cinza de foto)
    paper_skin_bgr = np.clip(raw_skin_bgr * np.array([0.94, 1.02, 1.08]) + np.array([14.0, 16.0, 18.0]), 55, 244)
    skin_luma = float(0.114 * raw_skin_bgr[0] + 0.587 * raw_skin_bgr[1] + 0.299 * raw_skin_bgr[2])

    # 2. Cor e estilo do cabelo real (analisando coroa acima da testa + volume lateral via RVM)
    crown_patch = _sample_patch_median(bgr, fx + fw * 0.20, max(0, fy - fh * 0.36), fx + fw * 0.80, max(2, fy + fh * 0.02), (28, 30, 36))
    hair_bgr = np.clip(crown_patch * 0.85, 16, 210)

    hair_style = "short_tuft"
    if alpha is not None:
        top_y0 = int(max(0, round(fy - fh * 0.55)))
        top_y1 = int(max(top_y0 + 4, round(fy + fh * 0.15)))
        side_x0 = int(max(0, round(fx - fw * 0.45)))
        side_x1 = int(min(w, round(fx + fw * 1.45)))
        hair_band = alpha[top_y0:top_y1, side_x0:side_x1]
        fg_top_ratio = float(np.mean(hair_band > 128)) if hair_band.size else 0.0

        low_y0 = int(min(h - 4, round(fy + fh * 0.55)))
        low_y1 = int(min(h, round(fy + fh * 1.10)))
        low_band_l = alpha[low_y0:low_y1, int(max(0, fx - fw * 0.42)) : int(max(2, fx + fw * 0.05))]
        low_band_r = alpha[low_y0:low_y1, int(min(w - 2, fx + fw * 0.95)) : int(min(w, fx + fw * 1.42))]
        side_long = (float(np.mean(low_band_l > 128)) if low_band_l.size else 0.0) + (float(np.mean(low_band_r > 128)) if low_band_r.size else 0.0)

        # Mede textura/cachos na coroa do cabelo
        crown_gray = cv2.cvtColor(
            bgr[int(max(0, fy - fh * 0.45)) : int(max(4, fy + fh * 0.05)), int(max(0, fx)) : int(min(w, fx + fw))],
            cv2.COLOR_BGR2GRAY,
        ) if (fy > 8 and fw > 12) else np.zeros((8, 8), dtype=np.uint8)
        curl_tex = float(cv2.Laplacian(crown_gray, cv2.CV_32F).std()) if crown_gray.size > 16 else 0.0

        if side_long > 0.95:
            hair_style = "curly_long" if curl_tex > 18.0 else "long_straight"
        elif fg_top_ratio > 0.54 or curl_tex > 16.0:
            hair_style = "curly_afro"
        elif fg_top_ratio < 0.22:
            hair_style = "buzz"
        else:
            hair_style = "short_tuft"

    # 3. Detecção de Barba e Bigode reais (comparando luminância do queixo/buço com a bochecha/testa!)
    jaw_patch = _sample_patch_median(bgr, fx + fw * 0.26, my + fh * 0.10, fx + fw * 0.74, fy + fh * 0.98, tuple(raw_skin_bgr))
    lip_upper = _sample_patch_median(bgr, mx - fw * 0.18, ny + fh * 0.04, mx + fw * 0.18, my - fh * 0.03, tuple(raw_skin_bgr))
    jaw_luma = float(0.114 * jaw_patch[0] + 0.587 * jaw_patch[1] + 0.299 * jaw_patch[2])
    must_luma = float(0.114 * lip_upper[0] + 0.587 * lip_upper[1] + 0.299 * lip_upper[2])

    has_beard = (skin_luma - jaw_luma) > 16.0
    has_mustache = has_beard or ((skin_luma - must_luma) > 18.0)
    beard_bgr = np.clip(np.minimum(hair_bgr, jaw_patch * 0.80), 18, 95)

    # 4. Cores reais da roupa no tronco logo abaixo do pescoço (centro = camiseta, laterais = camisa/jaqueta aberta!)
    torso_y0 = min(h - 8, fy + fh * 1.25)
    torso_y1 = min(h - 2, fy + fh * 2.05)
    shirt_center = _sample_patch_median(bgr, fx + fw * 0.30, torso_y0, fx + fw * 0.70, torso_y1, (34, 34, 38))
    shirt_side_l = _sample_patch_median(bgr, max(0, fx - fw * 0.45), torso_y0, fx + fw * 0.15, torso_y1, tuple(shirt_center))
    shirt_side_r = _sample_patch_median(bgr, fx + fw * 0.85, torso_y0, min(w, fx + fw * 1.45), torso_y1, tuple(shirt_center))
    shirt_outer = np.median(np.vstack([shirt_side_l, shirt_side_r]), axis=0)
    has_overshirt = float(np.linalg.norm(shirt_outer - shirt_center)) > 28.0

    return {
        "skin_hex": _bgr_to_hex(paper_skin_bgr),
        "hair_hex": _bgr_to_hex(hair_bgr),
        "hair_style": hair_style,
        "has_beard": bool(has_beard),
        "has_mustache": bool(has_mustache),
        "beard_hex": _bgr_to_hex(beard_bgr),
        "shirt_hex": _bgr_to_hex(np.clip(shirt_center, 22, 235)),
        "overshirt_hex": _bgr_to_hex(np.clip(shirt_outer, 25, 240)) if has_overshirt else "",
    }


def _draw_chibi_puppet_avatar(dna: dict, out_png: Path, size: int = 512) -> None:
    """Desenha um avatar PNG 512x512 do personagem já transformado em Boneco de Papel Fofo (para o Media Pool!)."""
    im = Image.new("RGBA", (size, size), (222, 228, 230, 255))
    dr = ImageDraw.Draw(im)

    skin = _hex_to_rgb(dna["skin_hex"])
    hair = _hex_to_rgb(dna["hair_hex"])
    beard = _hex_to_rgb(dna["beard_hex"])
    shirt = _hex_to_rgb(dna["shirt_hex"])
    over = _hex_to_rgb(dna["overshirt_hex"]) if dna.get("overshirt_hex") else None
    shd = (18, 15, 13, 215)

    cx, cy = size // 2, int(size * 0.50)

    # Sombra e Tronco arredondado
    dr.rounded_rectangle((cx - 110 + 6, cy + 88 + 7, cx + 110 + 6, size + 20), radius=42, fill=shd)
    dr.rounded_rectangle((cx - 110, cy + 88, cx + 110, size + 20), radius=42, fill=shirt)
    if over:
        dr.polygon([(cx - 112, cy + 92), (cx - 42, cy + 92), (cx - 52, size), (cx - 118, size)], fill=over)
        dr.polygon([(cx + 42, cy + 92), (cx + 112, cy + 92), (cx + 118, size), (cx + 52, size)], fill=over)

    # Cabelo de fundo (para curly_afro / long)
    hs = dna.get("hair_style", "short_tuft")
    if hs == "curly_afro":
        puffs = [(-92, -38, 66), (-68, -96, 72), (0, -116, 78), (68, -96, 72), (92, -38, 66), (-98, 18, 56), (98, 18, 56)]
        for px, py, pr in puffs:
            dr.ellipse((cx + px - pr + 5, cy + py - pr + 6, cx + px + pr + 5, cy + py + pr + 6), fill=shd)
        for px, py, pr in puffs:
            dr.ellipse((cx + px - pr, cy + py - pr, cx + px + pr, cy + py + pr), fill=hair)
    elif hs in ("long_straight", "curly_long"):
        dr.rounded_rectangle((cx - 118 + 5, cy - 110 + 6, cx + 118 + 5, cy + 125 + 6), radius=58, fill=shd)
        dr.rounded_rectangle((cx - 118, cy - 110, cx + 118, cy + 125), radius=58, fill=hair)

    # Pescoço + Cabeça redonda fofa (mesmo tom de pele!)
    dr.rounded_rectangle((cx - 28, cy + 62, cx + 28, cy + 112), radius=14, fill=skin)
    dr.ellipse((cx - 96 + 5, cy - 88 + 6, cx + 96 + 5, cy + 88 + 6), fill=shd)
    dr.ellipse((cx - 96, cy - 88, cx + 96, cy + 88), fill=skin)

    # Barba suave de papel recortado na mandíbula
    if dna.get("has_beard"):
        dr.chord((cx - 92, cy - 58, cx + 92, cy + 90), start=12, end=168, fill=beard)
        dr.ellipse((cx - 56, cy + 14, cx + 56, cy + 68), fill=skin)

    # Franja / topo de cabelo em papel
    if hs == "curly_afro":
        for px, py, pr in [(-52, -78, 38), (0, -88, 42), (52, -78, 38)]:
            dr.ellipse((cx + px - pr, cy + py - pr, cx + px + pr, cy + py + pr), fill=hair)
    elif hs == "buzz":
        dr.chord((cx - 96, cy - 92, cx + 96, cy + 40), start=190, end=350, fill=hair)
    else:
        for px, py, pr in [(-46, -74, 42), (6, -86, 48), (52, -70, 38)]:
            dr.ellipse((cx + px - pr, cy + py - pr, cx + px + pr, cy + py + pr), fill=hair)

    # Olhinhos ovais pretos + bochechas rosadas + bigode + boca bordô limpa (SEM borda branca!)
    dr.ellipse((cx - 44, cy - 22, cx - 26, cy + 4), fill=(22, 19, 18))
    dr.ellipse((cx + 26, cy - 22, cx + 44, cy + 4), fill=(22, 19, 18))
    cheek = (min(255, skin[0] + 22), max(60, skin[1] - 26), max(60, skin[2] - 24))
    dr.ellipse((cx - 64, cy + 6, cx - 34, cy + 24), fill=cheek)
    dr.ellipse((cx + 34, cy + 6, cx + 64, cy + 24), fill=cheek)

    if dna.get("has_mustache"):
        dr.chord((cx - 34, cy + 14, cx + 34, cy + 42), start=180, end=360, fill=beard)
    dr.ellipse((cx - 22, cy + 30, cx + 22, cy + 62), fill=(112, 28, 28))

    out_png.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_png)


def _make_plaque_thumbnail_b64(bgr: np.ndarray, face: dict) -> str:
    h, w = bgr.shape[:2]
    fx, fy, fw, fh = face["box"]
    cx, cy = fx + fw * 0.5, fy + fh * 0.65
    side = max(fw, fh) * 2.4
    x0 = int(max(0, round(cx - side * 0.5)))
    y0 = int(max(0, round(cy - side * 0.45)))
    x1 = int(min(w, round(x0 + side)))
    y1 = int(min(h, round(y0 + side)))
    crop = cv2.resize(bgr[y0:y1, x0:x1], (96, 96), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return f"data:image/jpeg;base64,{base64.b64encode(buf.tobytes()).decode('ascii')}" if ok else ""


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
    warm = np.clip(poster_bgr.astype(np.float32) * np.array([0.95, 0.99, 1.03]) + np.array([4.0, 6.0, 9.0]), 0, 255)
    gray = cv2.cvtColor(smooth, cv2.COLOR_BGR2GRAY).astype(np.float32)
    dog = cv2.GaussianBlur(gray, (3, 3), 0.7) - cv2.GaussianBlur(gray, (9, 9), 2.1)
    ink_strength = np.clip((-dog - 3.4) / 10.5, 0.0, 0.52)[:, :, None]
    styled = warm * (1.0 - ink_strength) + np.array([24.0, 26.0, 32.0])[None, None, :] * ink_strength
    rng = np.random.default_rng(19)
    fine_noise = rng.integers(-4, 5, (h, w, 1), dtype=np.int16)
    return np.clip(styled.astype(np.int16) + fine_noise, 0, 255).astype(np.uint8)


def photo_to_papercraft(
    input_path: Path,
    output_path: Path,
    size: int = 512,
    k_colors: int = 10,
    remove_uniform_bg: bool = True,
) -> tuple[Path, dict]:
    """
    Converte Foto Real em DNA Artístico de Boneco de Papel (`puppet_dna` p/ 1..4 músicos)
    + Avatar PNG já no estilo Chibi de Papel (zero colagem de foto crua na cara!).
    """
    raw = cv2.imdecode(np.fromfile(str(input_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if raw is None:
        raise ValueError(f"Não foi possível abrir a imagem: {input_path}")

    faces = detect_all_faces_and_landmarks(raw)
    if not faces:
        meta_none = {
            "source": str(input_path),
            "size": size,
            "face_detected": False,
            "valid_head": False,
            "faces_count": 0,
            "puppet_dna": {},
            "plaque_thumb_b64": "",
            "mouth_x_norm": 0.5,
            "mouth_y_norm": 0.69,
            "mouth_width_norm": 0.2,
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.with_suffix(".meta.json").write_text(json.dumps(meta_none, indent=2, ensure_ascii=False), encoding="utf-8")
        return output_path, meta_none

    full_alpha = _predict_rvm_alpha(raw) if remove_uniform_bg else None

    star_face = max(faces, key=lambda r: r["box"][2] * r["box"][3])
    star_w = star_face["box"][2]
    others = [f for f in faces if f is not star_face and f["box"][2] >= star_w * 0.48 and f["score"] >= 0.82][:3]
    ordered = [star_face] + others
    slot_names = ["star", "left", "right", "drummer"]

    puppet_dna: dict[str, dict] = {}
    for idx, f_info in enumerate(ordered):
        slot = slot_names[idx]
        puppet_dna[slot] = _extract_single_person_dna(raw, full_alpha, f_info)

    # Desenha avatar PNG no estilo Boneco de Papel Fofo (para exibição limpa no estúdio!)
    _draw_chibi_puppet_avatar(puppet_dna["star"], output_path, size=size)
    plaque_b64 = _make_plaque_thumbnail_b64(raw, star_face)

    meta_out = {
        "source": str(input_path),
        "size": size,
        "face_detected": True,
        "valid_head": True,
        "faces_count": len(ordered),
        "puppet_dna": puppet_dna,
        "plaque_thumb_b64": plaque_b64,
        "mouth_x_norm": 0.5,
        "mouth_y_norm": 0.69,
        "mouth_width_norm": 0.2,
    }
    output_path.with_suffix(".meta.json").write_text(json.dumps(meta_out, indent=2, ensure_ascii=False), encoding="utf-8")
    return output_path, meta_out


def extract_full_photo_papercraft_layers(input_path: Path, out_dir: Path, target_w: int = 1080, target_h: int = 1920) -> dict:
    """Modo Cena Fotográfica Inteira estilizada em Papel Canson com sombra preta de recorte (sem borda branca!)."""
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

    half_bgr = cv2.resize(scene_bgr, (target_w // 2, target_h // 2), interpolation=cv2.INTER_AREA)
    styled_half = stylize_canson_paper(half_bgr, k_colors=11)
    styled_full = cv2.resize(styled_half, (target_w, target_h), interpolation=cv2.INTER_LINEAR)

    bg_blur = cv2.GaussianBlur(styled_full, (25, 25), 7.0)
    bg_dark = cv2.convertScaleAbs(bg_blur, alpha=0.84, beta=-8)

    rvm_alpha = _predict_rvm_alpha(scene_bgr)
    has_fg_layer = False
    fg_bgra = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    if rvm_alpha is not None:
        _, bin_fg = cv2.threshold(rvm_alpha, 115, 255, cv2.THRESH_BINARY)
        fg_cov = float(np.count_nonzero(bin_fg)) / float(target_w * target_h)
        if 0.03 <= fg_cov <= 0.96:
            # Sombra preta dura de recorte de papel (fiel ao original, sem borda branca!)
            M_shd = np.float32([[1, 0, 7], [0, 1, 8]])
            shd_mask = cv2.warpAffine(bin_fg, M_shd, (target_w, target_h))
            fg_bgra[shd_mask > 0] = (14, 12, 10, 210)
            fg_idx = bin_fg > 0
            fg_bgra[fg_idx, :3] = styled_full[fg_idx]
            fg_bgra[fg_idx, 3] = 255
            has_fg_layer = True

    faces = detect_all_faces_and_landmarks(scene_bgr)
    mouth_xy = None
    mouth_w = 52.0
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
        "faces": [{"mouth": (float(f["mouth"][0]), float(f["mouth"][1])), "mouth_w": float(f["mouth_w"])} for f in faces],
        "mouth_xy": mouth_xy,
        "mouth_w": mouth_w,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Converte foto real em Boneco de Papel v4 (Estilo Banda de Papel).")
    parser.add_argument("input", type=Path, help="Caminho da foto real (JPG/PNG/WebP)")
    parser.add_argument("-o", "--output", type=Path, default=Path("assets/papercraft_cutout.png"), help="PNG de saída")
    parser.add_argument("--size", type=int, default=512, help="Resolução quadrada do avatar (padrão: 512)")
    parser.add_argument("--colors", type=int, default=10, help="Camadas Canson LAB")
    parser.add_argument("--keep-bg", action="store_true", help="Desativar RVM")
    args = parser.parse_args()

    saved, meta = photo_to_papercraft(args.input, args.output, size=args.size, k_colors=args.colors, remove_uniform_bg=not args.keep_bg)
    print(f"Boneco de papel salvo: {saved.resolve()} | Pessoas convertidas: {meta.get('faces_count', 0)}")


if __name__ == "__main__":
    main()
