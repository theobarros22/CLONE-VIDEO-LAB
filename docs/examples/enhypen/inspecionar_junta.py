from pathlib import Path
import cv2
import numpy as np
from scripts.generic_paper_rig import composite_part

p = Path('.tools/enhypen-test')
scope = {}
exec(compile((p / 'prova_pe_chapa.py').read_text(encoding='utf-8'), 'prova_pe_chapa.py', 'exec'), scope)
frames = []
for angle in (0, -1, -2, -3, -4):
    cover = scope['lifted_cover'] if angle < -1 else scope['cover']
    frame = composite_part(scope['stage'], scope['part'], (527,1437), angle, cover=cover)
    frames.append(frame[1365:1455,510:625])
sheet = np.concatenate(frames, axis=1)
cv2.imwrite(str(p / 'junta-cinco-angulos.png'), cv2.resize(sheet, (1725,270)))
