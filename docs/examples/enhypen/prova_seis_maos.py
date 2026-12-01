from pathlib import Path
import cv2
import numpy as np
from scripts.generic_paper_rig import composite_part

p = Path('.tools/enhypen-test')
scope = {}
exec(compile((p / 'preparar_maos.py').read_text(encoding='utf8'), 'preparar_maos.py', 'exec'), scope)
stage = scope['plate'].copy()
pivots = [(65,715),(232,607),(282,492),(421,565),(812,467),(626,650),
          (885,790),(755,829),(239,885),(275,993),(485,960),(650,890)]
layers = []
for (name, box), pivot in zip(scope['regions'], pivots):
    x0,y0,x1,y1 = box
    crop = cv2.imread(str(p / f'mao-{name}.png'), cv2.IMREAD_UNCHANGED)
    pad = 20
    left, top = max(0,x0-pad), max(0,y0-pad)
    right, bottom = min(stage.shape[1],x1+pad), min(stage.shape[0],y1+pad)
    layer = np.zeros((bottom-top,right-left,4), dtype=np.uint8)
    layer[y0-top:y1-top,x0-left:x1-left] = crop
    layers.append((name,(left,top,right,bottom),layer,(pivot[0]-left,pivot[1]-top)))

def render(angles):
    frame = stage.copy()
    for (_, (left,top,right,bottom), layer, pivot), angle in zip(layers,angles):
        frame[top:bottom,left:right] = composite_part(frame[top:bottom,left:right], layer, pivot, angle)
    cover = scope['cover'][585:635,210:255]
    frame[585:635,210:255] = composite_part(frame[585:635,210:255], np.zeros_like(cover), (0,0), 0, cover=cover)
    return frame

for angle in (0, -3, 3):
    frame = render([angle if i % 2 == 0 else -angle for i in range(12)])
    cv2.imwrite(str(p / f'seis-maos-{angle}.png'), frame)
