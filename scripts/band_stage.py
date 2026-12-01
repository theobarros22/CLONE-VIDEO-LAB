"""Compose approved illustrated art without substituting procedural characters."""

import json
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .auto_performance import analyze_samples, decode_audio, phonetic_cues, separate_vocals
from .generic_paper_rig import prepare_mouths, render_mouths, validate_rig
from .paper_motion import fold_progress

FPS = 24
POSE_FPS = 12
SIZE = (1080, 1920)
ASSETS = Path(__file__).resolve().parents[1] / "docs" / "examples" / "mundo-de-papel"


def image_frame(file):
    with Image.open(file) as image:
        if image.format not in {"JPEG", "PNG", "WEBP"} or image.width * image.height > 24_000_000:
            raise ValueError("Arte fora dos formatos ou dimensões esperados.")
        if abs(image.width / image.height - 9/16) > .013:
            raise ValueError("O Frame Mestre e a abertura devem ter composição vertical 9:16.")
        return image.convert("RGB").resize(SIZE, Image.Resampling.LANCZOS)


def nameplate(image, artist, title):
    draw = ImageDraw.Draw(image)
    for x in (254, 826):
        draw.line((x, 0, x, 112), fill="#aa8254", width=3)
    draw.rounded_rectangle((184, 112, 904, 264), radius=9, fill="#262627")
    draw.rounded_rectangle((176, 104, 897, 256), radius=9, fill="#efdebc")
    draw.line((195, 207, 882, 207), fill="#c5a478", width=2)
    for x in (254, 826):
        draw.ellipse((x-5, 112, x+5, 122), fill="#957345")
    for text, y, size in ((title[:78], 165, 48), (artist[:78], 230, 28)):
        font = ImageFont.load_default(size=size)
        while size > 16 and draw.textlength(text, font=font) > 650:
            size -= 2
            font = ImageFont.load_default(size=size)
        draw.text((535, y), text, font=font, fill="#282122", anchor="mm")


def build_master(photo, scene, directory, kit=None):
    art_dir = directory / "art"
    if not kit:
        command = os.environ.get("BAND_ART_PROVIDER", "")
        if not command:
            return None
        executable = Path(command)
        if not executable.is_absolute() or executable.suffix.lower() in {".cmd", ".bat", ".ps1"} or not executable.is_file():
            raise ValueError("Configure um executável local válido em BAND_ART_PROVIDER.")
        art_dir.mkdir(exist_ok=True)
        brief = directory / "brief.json"
        brief.write_text(json.dumps(scene, ensure_ascii=False), encoding="utf-8")
        subprocess.run([str(executable), str(photo), str(brief), str(art_dir)],
                       check=True, capture_output=True, timeout=600)
        kit = {"master": art_dir / "frame.png", "rig": art_dir / "rig.json"}
        if (art_dir / "opening.png").is_file():
            kit["opening"] = art_dir / "opening.png"
    master = image_frame(kit["master"])
    raw_rig = json.loads(kit["rig"].read_text(encoding="utf-8"))
    checked = validate_rig(raw_rig)
    if len(checked["characters"]) > 12:
        raise ValueError("O rig deve ter até 12 personagens.")
    sx, sy = SIZE[0] / checked["width"], SIZE[1] / checked["height"]
    normalized = {"width": SIZE[0], "height": SIZE[1], "characters": [
        {"id": item["id"], "mouth": [round(a*b) for a, b in zip(item["mouth"], (sx, sy, sx, sy))]}
        for item in checked["characters"]
    ]}
    validate_rig(normalized)
    if kit.get("placard", True):
        nameplate(master, scene["artist"], scene["track"])
    master.save(directory / "frame.png")
    if "opening" in kit:
        image_frame(kit["opening"]).save(directory / "scene.png")
    else:
        shutil.copyfile(directory / "frame.png", directory / "scene.png")
    if "intro" in kit:
        image_frame(kit["intro"]).save(directory / "intro.png")
        crop = kit["cover_crop"]
        if crop is not None:
            if (not isinstance(crop, list) or len(crop) != 4
                    or any(type(x) not in (int, float) or not 0 <= x <= 1 for x in crop)
                    or crop[2] - crop[0] < .01 or crop[3] - crop[1] < .01):
                raise ValueError("Retângulo da capa inválido no insert.")
            normalized["cover_crop"] = crop
    (directory / "rig.json").write_text(json.dumps(normalized), encoding="utf-8")
    return len(normalized["characters"])


def vocal_shapes(audio, duration, frames, directory, supplied_voice=None):
    shapes = ["X"] * frames
    with tempfile.TemporaryDirectory(dir=directory, prefix="voice-") as work:
        try:
            voice = supplied_voice or separate_vocals(audio, duration, Path(work))
            cues = phonetic_cues(voice, duration, POSE_FPS, "elenco")
            for cue in cues or []:
                end = min(frames, cue["t1"])
                start = min(end, cue["t0"])
                shapes[start:end] = [cue["param"]["visema"]] * (end-start)
            if cues:
                return shapes, "Visemas estimados sobre voz separada"
            vocal = decode_audio(voice, duration)
            for n, section in enumerate(np.array_split(vocal, frames)):
                if section.size and np.sqrt(np.mean(section**2)) > .013:
                    shapes[n] = "C"
            return shapes, "Bocas guiadas pela energia da voz separada"
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            return shapes, "Movimento de cena pela música, com bocas em repouso"


def render_clip(directory, duration, credits, artist, track, *, supplied_voice=None):
    from paper_scenes import cover_scene
    from paper_world import read_image, select_pull

    audio = directory / "audio.media"
    signal = decode_audio(audio, duration)
    frames = math.ceil(len(signal) * FPS / 16000)
    if not frames:
        raise ValueError("A faixa está vazia.")
    attacks = {ev["t0"]: ev["param"]["intensidade"] for ev in analyze_samples(signal, 16000, FPS, "elenco")
               if ev["tipo"] == "impacto" and ev["param"]["instrumento"] == "bumbo"}
    shapes, method = vocal_shapes(audio, duration, math.ceil(frames / 2), directory, supplied_voice)
    master = read_image(directory / "frame.png")
    rig = json.loads((directory / "rig.json").read_text(encoding="utf-8"))
    neutral = prepare_mouths(master, rig)
    active = None
    art = None

    def performance_at(frame):
        nonlocal active, art
        pose = frame // 2
        phase = tuple(shapes[max(0, pose-i % 2)] for i in range(len(rig["characters"])))
        if phase != active:
            active = phase
            cues = [{"id": actor["id"], "shape": shape, "start": 0, "end": 1}
                    for actor, shape in zip(rig["characters"], phase)]
            art = render_mouths(neutral, rig, cues, 0)
        accent = max(attacks.get(frame-i, 0) * (1-i/9) for i in range(9))
        if not accent:
            return art
        scale = 1 + accent*.014
        return cv2.warpAffine(art, cv2.getRotationMatrix2D((540, 860), 0, scale), SIZE)

    insert = directory / "scene.png"
    intro_path = directory / "intro.png"
    intro = read_image(intro_path) if intro_path.is_file() else None
    intro_frames = min(round(duration * .15 * FPS), round(2.1 * FPS)) if intro is not None else 0
    opening_frames = min(round(duration * .42 * FPS), 5 * FPS)
    landing = intro_frames + opening_frames
    opening = None
    if opening_frames >= 32 and landing < frames:
        cue = select_pull(audio, round(opening_frames/2), start=intro_frames / FPS, variant="capa_disco") * 2
        table = cv2.resize(read_image(ASSETS / "mesa.png"), SIZE, interpolation=cv2.INTER_CUBIC)
        booklet = read_image(insert) if insert.read_bytes() != (directory / "frame.png").read_bytes() else None
        cover = None
        if intro is not None and rig.get("cover_crop"):
            x1, y1, x2, y2 = [round(v * size) for v, size in zip(rig["cover_crop"], (*SIZE, *SIZE))]
            cover = intro[y1:y2, x1:x2]
            if booklet is not None:
                table = cv2.resize(booklet[:350], SIZE, interpolation=cv2.INTER_CUBIC)
        opening = cover_scene(master, table, artist[:60], track[:80], cue, opening_frames, False, performance_at(landing),
                              booklet, cover_texture=cover)
    partial = directory / "rendering.mp4"
    command = [
        "ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", "1080x1920", "-framerate", str(FPS), "-i", "pipe:0", "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0", "-map_metadata", "-1", "-metadata", f"comment={credits}",
        "-shortest", "-c:v", "libx264", "-threads", "6", "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(partial),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        try:
            for frame in range(frames):
                if frame < intro_frames:
                    zoom = 1 + .075 * fold_progress(frame, 3, intro_frames)
                    image = cv2.warpAffine(intro, cv2.getRotationMatrix2D((520, 1280), 0, zoom), SIZE)
                elif opening and frame < landing:
                    image = opening(frame - intro_frames)
                else:
                    image = performance_at(frame)
                encoder.stdin.write(image.tobytes())
        finally:
            encoder.stdin.close()
        if encoder.wait(timeout=120):
            raise RuntimeError("Falha ao exportar o vídeo em MP4.")
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(partial), "-f", "null", "-"],
                   check=True, timeout=180)
    partial.replace(directory / "clip.mp4")
    return method
