"""Render a two-shot paper-stage opening with a 12 fps stop-motion cadence."""

import argparse
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np

from auto_performance import analyze_samples, decode_audio
from paper_world_flap import PaperFlap


FPS = 12
WIDTH, HEIGHT = 1080, 1920
SIZE = (WIDTH, HEIGHT)
SHOT_TWO = 45
HERE = Path(__file__).resolve().parents[1] / "docs" / "examples" / "mundo-de-papel"


def opening_frames(t1, fps):
    return round(t1 * FPS / fps)


def shot_boundary(cut_frame):
    return min(SHOT_TWO, round(cut_frame * .43))


def pull_window(cut_frame):
    boundary = shot_boundary(cut_frame)
    high = cut_frame - 10
    approach = max(8, min(16, (cut_frame - boundary) // 3))
    return boundary + approach, high


def effect_window(frames, variant):
    if variant == "virada":
        return max(3, round(frames * .30)), min(frames - 4, round(frames * .72))
    if variant == "capa_disco":
        return round(frames * .48), round(frames * .83)
    return pull_window(frames)


def validate_opening(t0, t1, param, edl):
    fps = edl.get("fps", 24)
    if not isinstance(param, dict):
        raise ValueError("Configuração de efeito inválida.")
    variant = param.get("variante", "aba")
    if variant not in ("aba", "capa_disco", "virada"):
        raise ValueError("Efeito de papel desconhecido.")
    if (type(fps) not in (int, float) or not math.isfinite(fps) or fps <= 0
            or type(t0) is not int or type(t1) is not int
            or not 0 <= t0 < t1 < edl["duracao_quadros"]):
        raise ValueError("Escolha um intervalo dentro do clipe e deixe espaço após o efeito.")
    duration = (t1 - t0) / fps
    if variant == "virada":
        if t0 == 0 or not 1 <= duration <= 3:
            raise ValueError("A virada deve ficar no meio do clipe e durar entre 1 e 3 s.")
    elif t0 != 0 or not 3 <= duration <= 12:
        raise ValueError("A abertura começa no quadro zero e dura entre 3 e 12 s.")
    art, hands, beat = param.get("arte"), param.get("maos"), param.get("batida")
    if variant != "virada" and (
        not isinstance(art, str) or not 0 < len(art) <= 512 or Path(art).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}
    ):
        raise ValueError("Escolha uma imagem de Frame Mestre aprovada.")
    insert = param.get("encarte")
    if variant == "capa_disco" and insert is not None and (
        not isinstance(insert, str) or not 0 < len(insert) <= 512
        or Path(insert).suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}
    ):
        raise ValueError("Escolha uma imagem de encarte do Media Pool.")
    if variant == "aba":
        if not isinstance(hands, list) or not 1 <= len(hands) <= 16:
            raise ValueError("Marque de 1 a 16 mãos no Frame Mestre.")
        for hand in hands:
            if (not isinstance(hand, list) or len(hand) != 4 or
                not all(type(point) in (float, int) and 0 <= point <= 1 for point in hand) or
                math.hypot(hand[2] - hand[0], hand[3] - hand[1]) < .007):
                raise ValueError("Cada mão precisa de dois pontos distintos dentro da imagem.")
    if variant == "capa_disco" and (
        not isinstance(param.get("banda"), str) or not 0 < len(param["banda"].strip()) <= 60
        or not isinstance(param.get("faixa"), str) or len(param["faixa"]) > 80
    ):
        raise ValueError("Informe a banda (até 60 caracteres) e a faixa (até 80).")
    if beat is not None:
        low, high = effect_window(opening_frames(t1 - t0, fps), variant)
        if (type(beat) not in (float, int) or not math.isfinite(beat)
                or not low <= round(beat * FPS) <= high):
            raise ValueError(f"Marque a batida manual entre {low / FPS:.2f} e {high / FPS:.2f} s.")


def paper_effects(edl):
    return [cue for track in (edl or {}).get("trilhas", []) if track.get("id") == "performance"
            for cue in track.get("itens", []) if cue.get("tipo") == "mundo_de_papel" and not cue.get("oculto")]


def timeline_opening(edl):
    return next((cue for cue in paper_effects(edl) if cue["t0"] == 0), None)


def select_pull(audio, cut_frame, manual=None, *, start=0, variant="aba"):
    low, high = effect_window(cut_frame, variant)
    if manual is not None:
        return round(manual * FPS)
    samples = decode_audio(audio, cut_frame / FPS, start=start)
    window = [cue for cue in analyze_samples(samples, 16000, FPS, "grupo") if low <= cue["t0"] <= high]
    attacks = [cue for cue in window if cue["param"].get("instrumento") == "bumbo"]
    if not attacks:
        if variant == "virada":
            attacks = window
        if not attacks:
            raise ValueError("Nenhuma batida detectada na janela do efeito. Ajuste a duração ou marque a batida manual.")
    return max(attacks, key=lambda cue: cue["param"]["intensidade"])["t0"]


def read_image(path, *, alpha=False):
    image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED if alpha else cv2.IMREAD_COLOR)
    if image is None or (alpha and (image.ndim != 3 or image.shape[2] != 4)):
        raise ValueError(f"Expected a readable {'BGRA' if alpha else 'BGR'} image: {path}")
    return image


def ease(value):
    value = min(1.0, max(0.0, value))
    return value * value * (3 - 2 * value)


def paper_panel(canvas, texture, corners, lighting=1):
    h, w = texture.shape[:2]
    quad = np.float32(corners)
    left, top, box_w, box_h = cv2.boundingRect(quad)
    x0, y0 = max(left, 0), max(top, 0)
    x1, y1 = min(left + box_w, WIDTH), min(top + box_h, HEIGHT)
    if x1 <= x0 or y1 <= y0:
        return
    local = quad - np.float32([x0, y0])
    matrix = cv2.getPerspectiveTransform(
        np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]]), local
    )
    if texture.shape[2] == 4:
        # Warp premultiplied color so transparent borders don't inherit background pixels.
        alpha = texture[..., 3:4].astype(np.float32) / 255
        premult = np.dstack((texture[..., :3] * alpha, alpha))
        warped = cv2.warpPerspective(premult, matrix, (x1 - x0, y1 - y0))
        target = canvas[y0:y1, x0:x1]
        target[:] = np.clip(warped[..., :3] * lighting + target * (1 - warped[..., 3:4]), 0, 255)
        return
    warped = cv2.warpPerspective(texture, matrix, (x1 - x0, y1 - y0), borderMode=cv2.BORDER_REPLICATE)
    if lighting != 1:
        warped = cv2.convertScaleAbs(warped, alpha=lighting)
    mask = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    cv2.fillConvexPoly(mask, np.round(local).astype(np.int32), 255)
    cv2.copyTo(warped, mask, canvas[y0:y1, x0:x1])


def shadow(canvas, corners, softness=19):
    mask = np.zeros((HEIGHT // 4, WIDTH // 4), dtype=np.uint8)
    offset = (np.float32(corners) + [12, 21]) / 4
    cv2.fillConvexPoly(mask, np.round(offset).astype(np.int32), 100)
    mask = cv2.GaussianBlur(mask, (0, 0), softness / 4)
    darkness = cv2.resize(255 - mask, SIZE)
    cv2.multiply(canvas, cv2.merge([darkness] * 3), dst=canvas, scale=1 / 255)


def place_hand(canvas, hand, x, y):
    h, w = hand.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(WIDTH, x + w), min(HEIGHT, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    part = hand[y0 - y:y1 - y, x0 - x:x1 - x]
    target = canvas[y0:y1, x0:x1]
    matte = part[:, :, 3].astype(np.float32) / 255
    hand_shadow = cv2.GaussianBlur(matte, (0, 0), 6)
    hand_shadow = cv2.warpAffine(hand_shadow, np.float32([[1, 0, 7], [0, 1, 10]]),
                                (x1 - x0, y1 - y0))
    beneath = target * (1 - 0.28 * hand_shadow[..., None])
    target[:] = part[:, :, :3] * matte[..., None] + beneath * (1 - matte[..., None])


def render_frame(frame, cut_frame, table, hand, art, final_art, grip=None, pull_frame=None):
    canvas = table.copy()
    boundary = shot_boundary(cut_frame)
    if frame < boundary:
        slide_end = boundary * 33 / 45
        slide = ease(frame / slide_end)
        settle = ease((frame - slide_end) / (boundary - slide_end))
        x = 174 + 850 * (1 - slide) - 22 * settle
        quad = [(x + 26, 353), (x + 708, 309), (x + 746, 1534), (x - 12, 1581)]
        shadow(canvas, quad)
        paper_panel(canvas, art, quad)
        place_hand(canvas, hand, round(x + 634 + 250 * settle), 1125 - round(70 * settle))
        return canvas

    elapsed = frame - boundary
    progress = ease(elapsed / (cut_frame - boundary - 1))
    push = ease((progress - .38) / .62)
    # Lift the lower flap along a hinge below the boots, then let it settle.
    if grip is None:
        lift = np.sin(np.pi * ease(elapsed / max(1, (cut_frame - boundary) * .67)))
    else:
        release = cut_frame - 7
        lift = ease((frame - pull_frame + 9) / 9) * (1 - ease((frame - pull_frame - 1) / (release - pull_frame - 1)))
        if frame <= release:
            final_art = cv2.resize(grip.render(elapsed, pull_frame - boundary, release - boundary),
                                   SIZE, interpolation=cv2.INTER_CUBIC)
    start = np.float32([(105, 268), (981, 211), (1007, 1709), (65, 1794)])
    end = np.float32([(0, 0), (WIDTH - 1, 0), (WIDTH - 1, HEIGHT - 1), (0, HEIGHT - 1)])
    tl, tr, br, bl = start + (end - start) * push
    fold_at = .91
    hinge_left = tl + (bl - tl) * fold_at
    hinge_right = tr + (br - tr) * fold_at
    raised_left = bl + np.float32([68, -92]) * lift
    raised_right = br + np.float32([-34, -102]) * lift
    shadow(canvas, [tl, tr, raised_right, raised_left], softness=19 + lift * 31)
    row = round(final_art.shape[0] * fold_at)
    paper_panel(canvas, final_art[:row + 1], [tl, tr, hinge_right, hinge_left])
    paper_panel(canvas, final_art[row:], [hinge_left, hinge_right, raised_right, raised_left],
                1 - .19 * lift)
    return canvas


def render(output, cut_frame, table_path, hand_path, art_path, final_art_path,
           grip_directory=None, pull_frame=None, points=None):
    if cut_frame < 36:
        raise ValueError("The opening needs at least three seconds")
    low, high = pull_window(cut_frame)
    if (grip_directory is not None or points is not None) and (
        pull_frame is None or not low <= pull_frame <= high
    ):
        raise ValueError("Set a pull frame after the hands engage and before the release")
    table = cv2.resize(read_image(table_path), SIZE, interpolation=cv2.INTER_CUBIC)
    hand = read_image(hand_path, alpha=True)
    hand = cv2.resize(hand, (round(hand.shape[1] * 520 / hand.shape[0]), 520),
                      interpolation=cv2.INTER_AREA)
    master = read_image(art_path)
    grip = PaperFlap(grip_directory, master) if grip_directory is not None else None
    if points is not None:
        height, width = master.shape[:2]
        if abs(width / height - 9 / 16) > .012:
            raise ValueError("Use um Frame Mestre vertical 9:16 para calibrar as mãos.")
        master = cv2.resize(master, (941, 1672), interpolation=cv2.INTER_AREA)
        grip = PaperFlap.from_points(master, points)
    art = cv2.resize(master, SIZE, interpolation=cv2.INTER_CUBIC)
    final_art = cv2.resize(read_image(final_art_path), SIZE, interpolation=cv2.INTER_CUBIC)
    encode_frames(output, cut_frame, lambda n: render_frame(n, cut_frame, table, hand, art, final_art, grip, pull_frame))


def encode_frames(output, frame_count, render_one, *, fps=FPS):
    command = [
        "ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-video_size", f"{WIDTH}x{HEIGHT}", "-framerate", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        try:
            for n in range(frame_count):
                encoder.stdin.write(render_one(n).tobytes())
        finally:
            encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg could not encode the opening")


def preview_frame(video, time):
    data = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{time:.12f}", "-i", str(video),
         "-frames:v", "1", "-vf", f"scale={WIDTH}:{HEIGHT}", "-f", "image2pipe", "-c:v", "png", "-"],
        capture_output=True, check=True, timeout=20,
    ).stdout
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if image is None:
        raise ValueError("Quadro do clipe indisponível para a virada.")
    return image


def render_effect(video, intro, art, cue, start, end, frames, insert=None):
    param = cue["param"]
    variant = param.get("variante", "aba")
    pull = select_pull(video, frames, param.get("batida"), start=start, variant=variant)
    if variant == "aba":
        render(intro, frames, HERE / "mesa.png", HERE / "mao.png", art, art,
               pull_frame=pull, points=param["maos"])
    else:
        from paper_scenes import cover_scene, turn_scene
        if variant == "virada":
            render_one = turn_scene(preview_frame(video, start), preview_frame(video, end), pull, frames)
        else:
            master = read_image(art)
            if abs(master.shape[1] / master.shape[0] - 9 / 16) > .012:
                raise ValueError("A capa exige um Frame Mestre vertical 9:16.")
            reference = HERE.parent.parent / "gallery" / "07_frame_mestre_vertical_9x16_beatles.jpg"
            calibrated = reference.is_file() and np.array_equal(master, read_image(reference))
            extra = None
            if insert is not None:
                extra = read_image(insert)
                if abs(extra.shape[1] / extra.shape[0] - 9 / 16) > .012:
                    raise ValueError("O encarte precisa estar no formato vertical 9:16.")
                extra = cv2.resize(extra, SIZE)
            render_one = cover_scene(cv2.resize(master, SIZE), cv2.resize(read_image(HERE / "mesa.png"), SIZE),
                                     param["banda"], param["faixa"], pull, frames, calibrated,
                                     preview_frame(video, end), extra)
        # Camera and folds get intermediate frames. Musical cues still use 12 poses/s.
        encode_frames(intro, frames * 2, lambda n: render_one(n / 2), fps=FPS * 2)
    return start + pull / FPS


def apply_paper_effects(video, temporary, effects, edl, *, inserts=None):
    if not effects:
        return []
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=width,height,codec_type,duration:format=duration",
         "-of", "json", str(video)], capture_output=True, check=True, timeout=15,
    ).stdout)
    stream = next((item for item in probe["streams"] if item["codec_type"] == "video"), {})
    width, height = stream.get("width", 0), stream.get("height", 0)
    if not width or width * 16 != height * 9:
        raise ValueError("Os efeitos de papel exigem um clipe vertical 9:16.")
    if not any(item["codec_type"] == "audio" for item in probe["streams"]):
        raise ValueError("Selecione uma música para sincronizar os efeitos de papel.")
    fps = edl.get("fps", 24)
    duration = float(stream.get("duration", probe["format"]["duration"]))
    inputs, filters, beats = [], [], []
    source = "0:v"
    for index, (cue, art) in enumerate(effects, 1):
        validate_opening(cue["t0"], cue["t1"], cue["param"], edl)
        start, end = cue["t0"] / fps, cue["t1"] / fps
        if end >= duration:
            raise ValueError("O efeito precisa terminar antes do fim do vídeo renderizado.")
        intro = temporary / f"mundo-{index}.mp4"
        frames = opening_frames(cue["t1"] - cue["t0"], fps)
        insert = (inserts or {}).get(cue.get("id"))
        beats.append(render_effect(video, intro, art, cue, start, end, frames, insert))
        inputs.extend(["-i", str(intro)])
        filters.extend([
            f"[{index}:v]scale={width}:{height},setsar=1,tpad=stop=1:stop_mode=clone,"
            f"settb=AVTB,setpts=PTS+{start:.12f}/TB[effect{index}]",
            f"[{source}][effect{index}]overlay=eof_action=pass:repeatlast=0:"
            f"enable='gte(t,{start:.12f})*lt(t,{end:.12f})'[video{index}]",
        ])
        source = f"video{index}"
    mixed = temporary / "mundo-montado.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-n", "-i", str(video), *inputs,
         "-filter_complex", ";".join(filters),
         "-map", f"[{source}]", "-map", "0:a:0", "-c:v", "libx264", "-preset", "veryfast",
         "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(mixed)],
        check=True, timeout=1800,
    )
    mixed.replace(video)
    return beats


def apply_opening(video, temporary, art, cue, edl):
    return apply_paper_effects(video, temporary, [(cue, art)], edl)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--art", required=True, type=Path)
    parser.add_argument("--final-art", required=True, type=Path)
    parser.add_argument("--table", default=HERE / "mesa.png", type=Path)
    parser.add_argument("--hand", default=HERE / "mao.png", type=Path)
    parser.add_argument("--cut-frame", default=105, type=int)
    parser.add_argument("--grip-dir", type=Path, help="Directory with the calibrated ENHYPEN hand layers")
    parser.add_argument("--pull-frame", type=int, help="Frame of the beat driving the pull")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    render(args.output, args.cut_frame, args.table, args.hand, args.art, args.final_art,
           args.grip_dir, args.pull_frame)


if __name__ == "__main__":
    main()
