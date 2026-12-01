from pathlib import Path
import cv2
import numpy as np
from scripts.generic_paper_rig import composite_part

p = Path('.tools/enhypen-test')
scope = {}
exec(compile((p / 'preparar_maos.py').read_text(encoding='utf8'), 'preparar_maos.py', 'exec'), scope)
stage = scope['plate'].copy()
target = None
for name, (x0,y0,x1,y1) in scope['regions']:
    crop = cv2.imread(str(p / f'mao-{name}.png'), cv2.IMREAD_UNCHANGED)
    part = np.zeros((*stage.shape[:2], 4), np.uint8)
    part[y0:y1,x0:x1] = crop
    if name == '01_b':
        target = part
    else:
        stage = composite_part(stage, part, (x0,y0), 0)
cover = scope['cover']
for angle in (0,-4,4):
    frame = composite_part(stage, target, (232,607), angle, cover=cover)
    cv2.imwrite(str(p / f'prova-mao-01b-{angle}.png'), cv2.resize(frame[520:660,145:265], (600,700)))
