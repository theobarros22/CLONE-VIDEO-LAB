from pathlib import Path
import cv2
import numpy as np

p = Path('.tools/enhypen-test')
cap = cv2.VideoCapture(str(p / 'prova-mao-v1.mp4'))
frames = []
while True:
    ok, im = cap.read()
    if not ok:
        break
    crop = im[305:385, 600:690].copy()
    cv2.putText(crop, str(len(frames)), (2,11), cv2.FONT_HERSHEY_SIMPLEX, .3, (0,255,0), 1)
    frames.append(crop)
cap.release()
if len(frames) != 60:
    raise ValueError(f'Unexpected frame count: {len(frames)}')
sheet = np.concatenate([np.concatenate(frames[i:i+12], axis=1) for i in range(0,60,12)], axis=0)
cv2.imwrite(str(p / 'inspecao-mao-60-quadros.jpg'), sheet, [cv2.IMWRITE_JPEG_QUALITY,95])
print('60 frames decoded')
