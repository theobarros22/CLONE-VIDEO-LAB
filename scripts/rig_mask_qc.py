"""Inspect disconnected alpha fragments in a paper-rig PNG."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def inspect_alpha(alpha: np.ndarray, threshold: int = 16) -> dict:
    if not isinstance(alpha, np.ndarray) or alpha.ndim != 2 or alpha.dtype != np.uint8:
        raise ValueError('Alpha must be a two-dimensional uint8 array')
    if not 1 <= threshold <= 255:
        raise ValueError('Threshold must be between 1 and 255')
    binary = (alpha >= threshold).astype(np.uint8)
    count, _, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if count <= 1:
        raise ValueError('Mask contains no visible pixels')
    components = stats[1:]
    largest = components[int(np.argmax(components[:, cv2.CC_STAT_AREA]))]
    total = int(components[:, cv2.CC_STAT_AREA].sum())
    detached = total - int(largest[cv2.CC_STAT_AREA])
    edge = np.zeros_like(binary, dtype=bool)
    edge[0, :] = edge[-1, :] = True
    edge[:, 0] = edge[:, -1] = True
    edge_pixels = int(binary[edge].sum())
    return {'components': count - 1, 'visible_pixels': total, 'detached_pixels': detached,
            'detached_ratio': round(detached / total, 6),
            'largest_bbox': [int(v) for v in largest[:4]], 'alpha_threshold': threshold,
            'edge_pixels': edge_pixels, 'touches_edge': bool(edge_pixels)}


def main() -> None:
    parser = argparse.ArgumentParser(description='Check detached fragments in an RGBA cutout')
    parser.add_argument('image', type=Path)
    parser.add_argument('--threshold', type=int, default=16)
    args = parser.parse_args()
    image = cv2.imread(str(args.image), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 3 or image.shape[2] != 4:
        parser.error('Expected a readable PNG with alpha channel')
    print(json.dumps(inspect_alpha(image[:, :, 3], args.threshold), indent=2))


if __name__ == '__main__':
    main()
