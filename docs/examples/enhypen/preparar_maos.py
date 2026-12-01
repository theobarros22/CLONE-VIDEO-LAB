from pathlib import Path
import json
import cv2
import numpy as np
from scripts.generic_paper_rig import composite_part
from scripts.rig_mask_qc import inspect_alpha

p = Path('.tools/enhypen-test')
a = cv2.imread(str(p / 'master-aprovado.png'))
plate = cv2.imread(str(p / 'chapa-sem-maos.png'))
regions = [
    ('01_a',[10,650,100,745]), ('01_b',[165,540,250,640]),
    ('02_a',[225,420,325,525]), ('02_b',[350,515,450,600]),
    ('03_a',[795,405,885,485]), ('03_b',[610,600,710,675]),
    ('04_a',[835,735,915,825]), ('04_b',[720,775,820,860]),
    ('05_a',[210,850,330,930]), ('05_b',[195,950,290,1020]),
    ('06_a',[415,910,540,1035]), ('06_b',[570,815,680,915]),
]
stage = plate.copy()
report = []
for name, (x0,y0,x1,y1) in regions:
    orig = a[y0:y1,x0:x1].astype(np.int16)
    b,g,r = cv2.split(orig)
    diff = np.max(np.abs(orig - plate[y0:y1,x0:x1].astype(np.int16)), axis=2)
    mask = ((r > 125) & (r-g > 12) & (r-b > 28) & (diff > 14)).astype(np.uint8) * 255
    if name == '01_b':
        guard = np.zeros(mask.shape, np.uint8)
        polygon = np.array([(205,545),(211,547),(218,561),(229,570),(239,584),(244,596),
                            (235,616),(224,613),(212,605),(200,599),(187,606),(180,606),
                            (178,602),(181,597),(194,589),(204,584),(193,584),(178,581),
                            (176,576),(178,573),(199,574),(207,574),(193,565),(182,559),
                            (181,554),(184,550),(189,550),(204,558)], np.int32)
        polygon -= np.array([x0,y0])
        cv2.fillPoly(guard, [polygon], 255)
        skin = ((r > 125) & (r-g > 12) & (r-b > 28)).astype(np.uint8)*255
        mask = cv2.bitwise_or(mask, cv2.bitwise_and(guard, skin))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3,3), np.uint8))
    before = inspect_alpha(mask)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    largest = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
    mask = np.where(labels == largest, 255, 0).astype(np.uint8)
    mask = cv2.GaussianBlur(mask, (3,3), .5)
    info = inspect_alpha(mask)
    border = int(np.count_nonzero(mask[0]) + np.count_nonzero(mask[-1]) + np.count_nonzero(mask[:,0]) + np.count_nonzero(mask[:,-1]))
    report.append({'name':name, 'discarded_pixels':before['detached_pixels'], 'edge_pixels':border, **info})
    full = np.zeros(a.shape[:2], np.uint8)
    full[y0:y1,x0:x1] = mask
    part = np.dstack((a,full))
    cv2.imwrite(str(p / f'mao-{name}.png'), part[y0:y1,x0:x1])
    stage = composite_part(stage, part, (x0,y0), 0)
cv2.imwrite(str(p / 'maos-recompostas.png'), stage)
(p / 'maos-qa.json').write_text(json.dumps(report, indent=2), encoding='utf8')
print(json.dumps(report))
