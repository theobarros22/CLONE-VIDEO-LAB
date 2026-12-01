"""Render a two-shot paper-stage opening with a 12 fps stop-motion cadence."""

import argparse
import subprocess
from pathlib import Path

import cv2
import numpy as np

from aba_articulada import PaperFlap


FPS = 12
WIDTH, HEIGHT = 1080, 1920
SIZE = (WIDTH, HEIGHT)
SHOT_TWO = 45
HERE = Path(__file__).resolve().parent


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
    if frame < SHOT_TWO:
        slide = ease(frame / 33)
        settle = ease((frame - 33) / 12)
        x = 174 + 850 * (1 - slide) - 22 * settle
        quad = [(x + 26, 353), (x + 708, 309), (x + 746, 1534), (x - 12, 1581)]
        shadow(canvas, quad)
        paper_panel(canvas, art, quad)
        place_hand(canvas, hand, round(x + 634 + 250 * settle), 1125 - round(70 * settle))
        return canvas

    elapsed = frame - SHOT_TWO
    progress = ease(elapsed / (cut_frame - SHOT_TWO - 1))
    push = ease((progress - .38) / .62)
    # Lift the lower flap along a hinge below the boots, then let it settle.
    if grip is None:
        lift = np.sin(np.pi * ease(elapsed / max(1, (cut_frame - SHOT_TWO) * .67)))
    else:
        release = cut_frame - 7
        lift = ease((frame - pull_frame + 9) / 9) * (1 - ease((frame - pull_frame - 1) / (release - pull_frame - 1)))
        if frame <= release:
            final_art = cv2.resize(grip.render(elapsed, pull_frame - SHOT_TWO, release - SHOT_TWO),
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
           grip_directory=None, pull_frame=None):
    if cut_frame <= SHOT_TWO + 1:
        raise ValueError("The first cut must leave at least two frames for the second shot")
    if grip_directory is not None and (
        pull_frame is None or not SHOT_TWO + 16 <= pull_frame <= cut_frame - 10
    ):
        raise ValueError("Set a pull frame after the hands engage and before the release")
    table = cv2.resize(read_image(table_path), SIZE, interpolation=cv2.INTER_CUBIC)
    hand = read_image(hand_path, alpha=True)
    hand = cv2.resize(hand, (round(hand.shape[1] * 520 / hand.shape[0]), 520),
                      interpolation=cv2.INTER_AREA)
    master = read_image(art_path)
    grip = PaperFlap(grip_directory, master) if grip_directory is not None else None
    art = cv2.resize(master, SIZE, interpolation=cv2.INTER_CUBIC)
    final_art = cv2.resize(read_image(final_art_path), SIZE, interpolation=cv2.INTER_CUBIC)
    command = [
        "ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-video_size", f"{WIDTH}x{HEIGHT}", "-framerate", str(FPS), "-i", "-",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(output),
    ]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        try:
            for n in range(cut_frame):
                image = render_frame(n, cut_frame, table, hand, art, final_art, grip, pull_frame)
                encoder.stdin.write(image.tobytes())
        finally:
            encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg could not encode the opening")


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
