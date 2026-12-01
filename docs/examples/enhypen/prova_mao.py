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
    cropped = cv2.imread(str(p / f'mao-{name}.png'), cv2.IMREAD_UNCHANGED)
    part = np.zeros((*stage.shape[:2],4), dtype=np.uint8)
    part[y0:y1,x0:x1] = cropped
    if name == '03_a':
        target = part
    else:
        stage = composite_part(stage, part, (x0,y0), 0)
for angle in (0, -6, 6):
    frame = composite_part(stage, target, (812,467), angle)
    cv2.imwrite(str(p / f'prova-mao-{angle}.png'), cv2.resize(frame[380:550,750:940], (760,680)))
