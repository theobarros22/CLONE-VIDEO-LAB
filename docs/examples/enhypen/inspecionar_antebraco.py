from pathlib import Path
import cv2
import numpy as np

p = Path('.tools/enhypen-test')
cap = cv2.VideoCapture(str(p/'prova-antebraco-03.mp4'))
frames = []
while True:
    ok, image = cap.read()
    if not ok:
        break
    image = cv2.resize(image[299:444,505:689],(120,95),interpolation=cv2.INTER_AREA)
    cv2.putText(image,str(len(frames)),(2,11),cv2.FONT_HERSHEY_SIMPLEX,.3,(0,255,0),1)
    frames.append(image)
cap.release()
if len(frames)!=60:
    raise ValueError(f'Unexpected frame count: {len(frames)}')
sheet = np.concatenate([np.concatenate(frames[i:i+12],axis=1) for i in range(0,60,12)],axis=0)
cv2.imwrite(str(p/'antebraco-03-60-quadros.jpg'),sheet,[cv2.IMWRITE_JPEG_QUALITY,95])
print('60 frames decoded')
