"""Six rigid hand cutouts and the six tabs they pull from a shared paper flap."""

from pathlib import Path

import cv2
import numpy as np


# Coordinates on master-aprovado.png: crop origin, wrist, contact, swing, entry.
# In left-to-right contact order, so tabs are drawn without crossing.
HANDS = (
    ("01_a", (10, 650), (65, 715), (44, 702), -10, 2),
    ("05_b", (195, 950), (275, 993), (235, 994), -9, 8),
    ("02_b", (350, 515), (421, 565), (391, 549), -9, 2),
    ("06_a", (415, 910), (485, 960), (473, 978), -16, 8),
    ("03_b", (610, 600), (626, 650), (657, 642), 10, 5),
    ("04_a", (835, 735), (885, 790), (868, 778), -13, 5),
)


def ramp(start, end, frame):
    t = min(1.0, max(0.0, (frame - start) / (end - start)))
    return t * t * (3 - 2 * t)


def draw_tab(paper, tip, tail, bend):
    t = np.linspace(0, 1, 24)
    # A slack strip has an S bend. Grip tension straightens it towards the beat.
    x = tip[0] + (tail[0] - tip[0]) * t + np.sin(2 * np.pi * t) * bend
    y = tip[1] + (tail[1] - tip[1]) * t
    half_width = 7 + 9 * t
    left = np.rint(np.column_stack((x - half_width, y))).astype(np.int32)
    right = np.rint(np.column_stack((x + half_width, y))).astype(np.int32)
    outline = np.concatenate((left, right[::-1]))
    cv2.fillPoly(paper, [outline + [6, 4]], (136, 121, 116), cv2.LINE_AA)
    cv2.fillPoly(paper, [outline], (192, 176, 172), cv2.LINE_AA)
    cv2.polylines(paper, [left], False, (211, 196, 190), 2, cv2.LINE_AA)
    cv2.polylines(paper, [right], False, (169, 152, 149), 1, cv2.LINE_AA)


class PaperFlap:
    @classmethod
    def from_points(cls, master, points):
        """Extract visible hands around normalized wrist and palm coordinates."""
        flap = cls.__new__(cls)
        flap.plate = master.copy()
        flap.hands = []
        height, width = master.shape[:2]
        scale = np.array([width - 1, height - 1])
        occupied = np.zeros((height, width), np.uint8)
        for index, point in enumerate(sorted(points, key=lambda point: point[2])):
            wrist, pinch = np.rint(np.reshape(point, (2, 2)) * scale).astype(np.int32)
            delta = pinch - wrist
            reach = np.linalg.norm(delta)
            if not 12 <= reach <= 120:
                raise ValueError(f"Mão {index + 1}: marque o pulso e o centro da palma.")
            margin = int(reach * .95) + 16
            x, y = np.maximum(0, np.minimum(wrist, pinch) - margin)
            right, bottom = np.minimum([width, height], np.maximum(wrist, pinch) + margin + 1)
            crop = master[y:bottom, x:right]
            w, p = wrist - [x, y], pinch - [x, y]
            envelope = np.zeros(crop.shape[:2], np.uint8)
            tip = np.rint(p + delta * .55).astype(np.int32)
            cv2.line(envelope, tuple(w), tuple(tip), 255, max(8, round(reach * 1.45)))
            lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype(np.int16)
            color = np.abs(lab - lab[p[1], p[0]])
            mask = ((color[..., 0] <= 53) & (color[..., 1] <= 15) &
                    (color[..., 2] <= 18) & (envelope > 0)).astype(np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
            _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
            region = labels[p[1], p[0]]
            if region == 0 or stats[region, cv2.CC_STAT_AREA] < reach * 5:
                raise ValueError(f"Mão {index + 1}: marque uma palma visível e isolada.")
            matte = (labels == region).astype(np.uint8) * 255
            covered = occupied[y:bottom, x:right]
            if np.any((covered > 0) & (matte > 0)):
                raise ValueError("As marcações de duas mãos se sobrepõem.")
            covered[matte > 0] = 255
            clean_mask = cv2.dilate(matte, np.ones((3, 3), np.uint8))
            area = flap.plate[y:bottom, x:right]
            clean = cv2.inpaint(crop, clean_mask, 4, cv2.INPAINT_TELEA)
            area[clean_mask > 0] = clean[clean_mask > 0]
            cutout = np.dstack((crop, cv2.GaussianBlur(matte, (3, 3), .55)))
            swing = -12 if delta[0] < 0 else 12
            flap.hands.append((cutout, (x, y), wrist, pinch, swing, 2 + min(index, 8) // 2))
        return flap

    def __init__(self, directory: Path, master: np.ndarray):
        clean = cv2.imread(str(directory / "chapa-sem-maos.png"))
        if clean is None or clean.shape != master.shape:
            raise ValueError("The hand plate and master must have the same dimensions")
        self.plate = master.copy()
        self.hands = []
        for name, (x, y), (wx, wy), (px, py), swing, entry in HANDS:
            cutout = cv2.imread(str(directory / f"mao-{name}.png"), cv2.IMREAD_UNCHANGED)
            if cutout is None or cutout.ndim != 3 or cutout.shape[2] != 4:
                raise ValueError(f"Missing alpha cutout for hand {name}")
            height, width = cutout.shape[:2]
            if cutout[py - y, px - x, 3] < 180:
                raise ValueError(f"Paper contact falls outside hand {name}")
            # Swap only the pixels near the moving cutout, preserving nearby faces and sleeves.
            mask = cv2.dilate(cutout[:, :, 3], np.ones((7, 7), dtype=np.uint8))
            mask = cv2.GaussianBlur(mask, (5, 5), 1.1).astype(np.float32)[..., None] / 255
            area = self.plate[y:y + height, x:x + width]
            area[:] = np.rint(clean[y:y + height, x:x + width] * mask + area * (1 - mask))
            pad = 16
            padded = cv2.copyMakeBorder(cutout, pad, pad, pad, pad, cv2.BORDER_CONSTANT)
            self.hands.append((padded, (x - pad, y - pad), (wx, wy), (px, py), swing, entry))

    def render(self, frame, beat, release):
        strength = ramp(beat - 9, beat, frame) * (1 - ramp(beat + 1, release, frame))
        base_y = 1559 - round(63 * strength)
        paper = self.plate.copy()
        cv2.rectangle(paper, (0, base_y + 5), (paper.shape[1] - 1, base_y + 92),
                      (147, 134, 131), -1)
        cv2.rectangle(paper, (0, base_y), (paper.shape[1] - 1, base_y + 69),
                      (184, 168, 165), -1)
        cv2.line(paper, (0, base_y + 65), (paper.shape[1] - 1, base_y + 65),
                 (193, 179, 173), 3, cv2.LINE_AA)
        cutouts = []
        for index, (hand, origin, wrist, pinch, swing, entry) in enumerate(self.hands):
            engage = ramp(entry, min(entry + 7, beat - 1), frame)
            # A small alternating wrist preload resolves into the main shared pull.
            angle = swing * (.22 * engage + .78 * strength) * (1 - ramp(beat + 1, release, frame))
            ox, oy = origin
            center = float(wrist[0] - ox), float(wrist[1] - oy)
            matrix = cv2.getRotationMatrix2D(center, angle, 1)
            local_contact = matrix @ np.array([pinch[0] - ox, pinch[1] - oy, 1])
            contact_x, contact_y = np.rint(local_contact + np.array(origin)).astype(int)
            tail_x = pinch[0] + (pinch[0] - paper.shape[1] / 2) * .035
            tail_x = round(tail_x)
            # The tab retracts from the hand after release; while engaged its tip follows the FK.
            reach = engage * (1 - ramp(beat + 1, release, frame))
            tip_x = round(tail_x + (contact_x - tail_x) * reach)
            tip_y = round(base_y + (contact_y - base_y) * reach)
            if reach > .02:
                bend = (-1) ** index * (7 + (1 - strength) * 13) * reach
                draw_tab(paper, (tip_x, tip_y), (tail_x, base_y + 16), bend)
            cutouts.append((hand, origin, matrix))

        for hand, (x, y), matrix in cutouts:
            height, width = hand.shape[:2]
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(paper.shape[1], x + width), min(paper.shape[0], y + height)
            warped = cv2.warpAffine(hand, matrix, (width, height))
            warped = warped[y0 - y:y1 - y, x0 - x:x1 - x]
            alpha = warped[..., 3:4].astype(np.float32) / 255
            area = paper[y0:y1, x0:x1]
            area[:] = np.rint(warped[..., :3] * alpha + area * (1 - alpha))
        return paper
