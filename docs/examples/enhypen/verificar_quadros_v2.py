import json
from pathlib import Path
import cv2
import numpy as np
from scripts.generic_paper_rig import prepare_mouths, render_mouths, validate_rig

root = Path('.tools/enhypen-test')
rig = validate_rig(json.loads((root / 'rig.json').read_text(encoding='utf8')))
rig4 = validate_rig(json.loads((root / 'rig-pose-4.json').read_text(encoding='utf8')))
rigs = [rig, rig, rig, rig4, rig]
names = ['master-aprovado.png', 'pose-2.png', 'pose-3.png', 'pose-4.png', 'pose-5.png']
neutral = [prepare_mouths(cv2.imread(str(root / name)), r) for name, r in zip(names, rigs)]
states = json.loads((root / 'estados-v5.json').read_text(encoding='utf8'))
templates = {}
boxes = {}
for pose in range(5):
    boxes[pose] = []
    for c in rigs[pose]['characters']:
        x, y, w, h = c['mouth']
        boxes[pose].append((round(x*1080/941), round(y*1920/1672),
                            round((x+w)*1080/941), round((y+h)*1920/1672)))
    for shape in set(s[1] for s in states):
        cues = [{'id': c['id'], 'start': 0, 'end': 1, 'shape': shape} for c in rigs[pose]['characters']]
        img = cv2.resize(render_mouths(neutral[pose], rigs[pose], cues, .5), (1080, 1920), interpolation=cv2.INTER_CUBIC)
        templates[(pose, shape)] = [img[y0:y1, x0:x1].copy() for x0,y0,x1,y1 in boxes[pose]]
cap = cv2.VideoCapture(str(root / 'clipe-banda-papel-v5.mp4'))
count = 0
errors = []
while True:
    ok, frame = cap.read()
    if not ok:
        break
    if count >= len(states):
        raise RuntimeError('Extra frame')
    pose, shape, blinking = states[count]
    for person, (x0, y0, x1, y1) in enumerate(boxes[pose]):
        diff = float(np.mean(np.abs(frame[y0:y1, x0:x1].astype(np.int16) - templates[(pose,shape)][person].astype(np.int16))))
        if diff > 18:
            errors.append([count, person + 1, round(diff, 2)])
    count += 1
cap.release()
report = {'frames_expected': len(states), 'frames_decoded': count, 'mouth_crops_checked': count*6,
          'deviation_over_18': len(errors), 'first_deviations': errors[:10],
          'scope': 'pixel comparison with expected rendered mouths, not phonetic or singer validation'}
(root / 'verificacao-v5.json').write_text(json.dumps(report, indent=2), encoding='utf8')
print(json.dumps(report))
if count != len(states) or errors:
    raise SystemExit(1)
