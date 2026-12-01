from pathlib import Path
import cv2
import numpy as np
from scripts.generic_paper_rig import composite_part

p = Path('.tools/enhypen-test')
original = cv2.imread(str(p / 'master-aprovado.png'))
plate = cv2.imread(str(p / 'chapa-pe-gerada.png'))
selection = np.zeros(original.shape[:2], np.uint8)
selection[1370:1480, 505:665] = 255
gray_a = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY).astype(np.int16)
gray_b = cv2.cvtColor(plate, cv2.COLOR_BGR2GRAY).astype(np.int16)
mask = np.where((gray_b - gray_a > 30) & (gray_a < 115) & (selection > 0), 255, 0).astype(np.uint8)
mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5,5), np.uint8))
mask = cv2.dilate(mask, np.ones((3,3), np.uint8))
mask = cv2.GaussianBlur(mask, (3,3), .5)
part = np.dstack((original, mask))
stage = plate.copy()
cv2.fillConvexPoly(stage, np.array([(561,1393),(593,1400),(591,1406),(562,1400)], np.int32), (43,42,45), cv2.LINE_AA)
cover_alpha = np.zeros(original.shape[:2], np.uint8)
cv2.fillPoly(cover_alpha, [np.array([(520,1350),(615,1350),(602,1401),(582,1400),(550,1390),(530,1378)], np.int32)], 255)
cover = np.dstack((original, cover_alpha))
lifted_cover = cover.copy()
cv2.line(lifted_cover, (591, 1403), (603, 1407), (39, 38, 41, 255), 3, cv2.LINE_AA)
for angle in (0, 4, -4):
    frame = composite_part(stage, part, (527,1437), angle, cover=lifted_cover if angle < -1 else cover)
    cv2.imwrite(str(p / f'prova-pe-chapa-{angle}.png'), cv2.resize(frame[1350:1500,490:680], (760,600)))
cv2.imwrite(str(p / 'prova-pe-chapa-mascara.png'), mask[1350:1500,490:680])
