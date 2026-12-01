import json
from pathlib import Path
import cv2
import numpy as np
from scripts.generic_paper_rig import render_blinks

root = Path('.tools/enhypen-test')
eyes = json.loads((root / 'olhos-calibrados.json').read_text(encoding='utf8'))
states = json.loads((root / 'estados-v5.json').read_text(encoding='utf8'))
images = [cv2.imread(str(root / n)) for n in ('master-aprovado.png', 'pose-2.png', 'pose-3.png', 'pose-4.png', 'pose-5.png')]
expected = {}
for pose, image in enumerate(images):
    for name in eyes[pose]:
        blink = cv2.resize(render_blinks(image, eyes[pose], [name]), (1080, 1920), interpolation=cv2.INTER_CUBIC)
        for index, (x,y,w,h) in enumerate(eyes[pose][name]):
            box = (round((x-3)*1080/941), round((y-3)*1920/1672),
                   round((x+w+3)*1080/941), round((y+h+3)*1920/1672))
            x0,y0,x1,y1 = box
            expected[pose, name, index] = box, blink[y0:y1,x0:x1].copy()
cap = cv2.VideoCapture(str(root / 'clipe-banda-papel-v5.mp4'))
count = checked = failures = 0
while True:
    ok, frame = cap.read()
    if not ok:
        break
    pose, _, blinking = states[count]
    for name in blinking:
        for index in (0, 1):
            (x0,y0,x1,y1), target = expected[pose,name,index]
            diff = np.mean(np.abs(frame[y0:y1,x0:x1].astype(np.int16) - target.astype(np.int16)))
            checked += 1
            failures += int(diff > 18)
    count += 1
cap.release()
print(json.dumps({'frames': count, 'blinked_eye_checks': checked, 'deviations': failures}))
if count != len(states) or failures:
    raise SystemExit(1)
