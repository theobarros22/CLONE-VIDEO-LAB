import json
from pathlib import Path
import cv2
import numpy as np
from scripts.generic_paper_rig import composite_part

p = Path('.tools/enhypen-test')
original = cv2.imread(str(p / 'master-aprovado.png'))
plate = cv2.imread(str(p / 'chapa-sem-sapatos.png'))
ga = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY).astype(np.int16)
gb = cv2.cvtColor(plate, cv2.COLOR_BGR2GRAY).astype(np.int16)
regions = [
    ('esquerda', [0,1145,75,1240], [20,1210]),
    ('tras_parcial', [170,1120,300,1215], [200,1180]),
    ('frente_esquerda_direito', [240,1260,375,1390], [265,1330]),
    ('direita_esquerdo', [675,1230,820,1330], [700,1280]),
    ('direita_direito', [845,1290,940,1420], [880,1360]),
    ('frente_esquerda_esquerdo', [25,1315,140,1435], [85,1390]),
    ('frente_louro_direito', [500,1360,665,1480], [527,1437]),
    ('frente_louro_esquerdo', [280,1430,390,1580], [340,1510]),
]
stage = plate.copy()
parts = []
layers = []
for name, (x0,y0,x1,y1), pivot in regions:
    mask = np.zeros(ga.shape, dtype=np.uint8)
    patch = np.where((gb[y0:y1,x0:x1] - ga[y0:y1,x0:x1] > 30) & (ga[y0:y1,x0:x1] < 115), 255, 0).astype(np.uint8)
    patch = cv2.morphologyEx(patch, cv2.MORPH_CLOSE, np.ones((5,5), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(patch)
    if count <= 1:
        raise ValueError(f'No visible shoe cutout for {name}')
    largest = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    patch = np.where(labels == largest, 255, 0).astype(np.uint8)
    patch = cv2.dilate(patch, np.ones((3,3), np.uint8))
    mask[y0:y1,x0:x1] = cv2.GaussianBlur(patch, (3,3), .5)
    part = np.dstack((original, mask))
    cv2.imwrite(str(p / f'parte-{name}.png'), part[y0:y1,x0:x1])
    stage = composite_part(stage, part, tuple(pivot), 0)
    parts.append({'name': name, 'box': [x0,y0,x1,y1], 'pivot': pivot})
    layers.append((part, pivot))
cv2.imwrite(str(p / 'sapatos-recompostos.png'), stage)
moving = plate.copy()
for part, pivot in layers:
    moving = composite_part(moving, part, tuple(pivot), 4)
cv2.imwrite(str(p / 'sapatos-girados-4.png'), moving)
(p / 'sapatos-rascunho.json').write_text(json.dumps(parts, indent=2), encoding='utf8')
