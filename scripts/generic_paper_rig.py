"""Configurable paper-character mouth rig; cues use seconds relative to the clip."""
from __future__ import annotations

import re

import cv2
import numpy as np


def validate_rig(rig: dict) -> dict:
    width, height = rig.get("width"), rig.get("height")
    if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
        raise ValueError("Invalid frame dimensions")
    characters = rig.get("characters")
    if not isinstance(characters, list) or not characters:
        raise ValueError("The rig needs at least one character")
    seen = set()
    for character in characters:
        name, box = character.get("id"), character.get("mouth")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name) or name in seen:
            raise ValueError("Invalid or duplicate character id")
        seen.add(name)
        if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box):
            raise ValueError("Invalid mouth box")
        x, y, w, h = box
        if x < 0 or y < 0 or w < 1 or h < 1 or x + w > width or y + h > height:
            raise ValueError("Mouth box outside frame")
    return rig


def active_viseme(cues: list[dict], character: str, time: float) -> str:
    return next((cue["shape"] for cue in cues
                 if cue["id"] == character and cue["start"] <= time < cue["end"]), "X")


def prepare_mouths(image: np.ndarray, rig: dict) -> np.ndarray:
    validate_rig(rig)
    if image.shape[:2] != (rig["height"], rig["width"]):
        raise ValueError("Frame dimensions do not match rig")
    mask = np.zeros(image.shape[:2], dtype=np.uint8)
    for character in rig["characters"]:
        x, y, w, h = character["mouth"]
        mask[y:y+h, x:x+w] = 255
    return cv2.inpaint(image, mask, 4, cv2.INPAINT_TELEA)


def render_mouths(neutral: np.ndarray, rig: dict, cues: list[dict], time: float) -> np.ndarray:
    frame = neutral.copy()
    for character in rig["characters"]:
        x, y, w, h = character["mouth"]
        shape = active_viseme(cues, character["id"], time)
        cx, cy = x + w // 2, y + h // 2
        if shape in ("X", "A"):
            cv2.line(frame, (cx - max(1, w // 5), cy), (cx + max(1, w // 5), cy), (39, 38, 80), 2, cv2.LINE_AA)
        else:
            widths = {"B": .25, "C": .35, "D": .4, "E": .32, "F": .25}
            heights = {"B": .12, "C": .28, "D": .4, "E": .25, "F": .3}
            rx = max(1, int(w * widths.get(shape, .25)))
            ry = max(1, int(h * heights.get(shape, .2)))
            cv2.ellipse(frame, (cx, cy), (rx, ry), 0, 0, 360, (39, 38, 109), -1, cv2.LINE_AA)
    return frame


def composite_part(background: np.ndarray, part: np.ndarray, pivot: tuple[float, float], angle: float, cover: np.ndarray | None = None) -> np.ndarray:
    """Rotate an RGBA cutout in canvas coordinates and composite it over BGR."""
    if background.ndim != 3 or background.shape[2] != 3 or part.shape != (*background.shape[:2], 4):
        raise ValueError("Part and background dimensions must match")
    if cover is not None and cover.shape != part.shape:
        raise ValueError("Joint cover dimensions must match")
    height, width = background.shape[:2]
    matrix = cv2.getRotationMatrix2D(pivot, angle, 1.0)
    alpha = part[:, :, 3].astype(np.float32) / 255.0
    premultiplied = part[:, :, :3].astype(np.float32) * alpha[:, :, None]
    warped_alpha = cv2.warpAffine(alpha, matrix, (width, height), flags=cv2.INTER_LINEAR)
    warped_color = cv2.warpAffine(premultiplied, matrix, (width, height), flags=cv2.INTER_LINEAR)
    result = warped_color + background * (1.0 - warped_alpha[:, :, None])
    if cover is not None:
        cover_alpha = cover[:, :, 3:4].astype(np.float32) / 255.0
        result = cover[:, :, :3].astype(np.float32) * cover_alpha + result * (1.0 - cover_alpha)
    return np.clip(result, 0, 255).astype(np.uint8)


def render_blinks(image: np.ndarray, eyes: dict[str, list[list[int]]], selected: list[str]) -> np.ndarray:
    """Close only the specified characters' eyes, using their calibrated boxes."""
    frame = image.copy()
    height, width = image.shape[:2]
    for name in selected:
        for x, y, w, h in eyes[name]:
            if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
                raise ValueError("Eye box outside frame")
            x0, y0, x1, y1 = max(0, x - 5), max(0, y - 5), min(width, x + w + 5), min(height, y + h + 5)
            patch = frame[y0:y1, x0:x1].copy()
            mask = np.zeros(patch.shape[:2], dtype=np.uint8)
            cv2.ellipse(mask, (x - x0 + w // 2, y - y0 + h // 2), (w // 2 + 2, h // 2 + 2), 0, 0, 360, 255, -1)
            patch = cv2.inpaint(patch, mask, 3, cv2.INPAINT_TELEA)
            cy = y - y0 + h // 2
            cv2.line(patch, (x - x0, cy), (x - x0 + w, cy), (32, 32, 48), 2, cv2.LINE_AA)
            frame[y0:y1, x0:x1] = patch
    return frame
