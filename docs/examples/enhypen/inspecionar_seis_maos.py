from pathlib import Path
import cv2
import numpy as np

p = Path('.tools/enhypen-test')
cap = cv2.VideoCapture(str(p / 'prova-seis-maos-canto.mp4'))
frames = []
while True:
    ok, image = cap.read()
    if not ok:
        break
    image = cv2.resize(image, (144, 256), interpolation=cv2.INTER_AREA)
    cv2.putText(image, str(len(frames)), (2,12), cv2.FONT_HERSHEY_SIMPLEX, .35, (0,255,0), 1)
    frames.append(image)
cap.release()
if len(frames) != 60:
    raise ValueError(f'Unexpected number of frames: {len(frames)}')
sheet = np.concatenate([np.concatenate(frames[i:i+12], axis=1) for i in range(0,60,12)], axis=0)
cv2.imwrite(str(p/'prova-seis-maos-60-quadros.jpg'), sheet, [cv2.IMWRITE_JPEG_QUALITY, 94])
print('60 frames decoded')
