from pathlib import Path
import cv2
import numpy as np
from scripts.generic_paper_rig import composite_part
from scripts.rig_mask_qc import inspect_alpha

p = Path('.tools/enhypen-test')
original = cv2.imread(str(p/'master-aprovado.png'))
plate = cv2.imread(str(p/'chapa-antebraco-03.png'))
height,width = original.shape[:2]
guard = np.zeros((height,width), np.uint8)
poly = np.array([(670,515),(722,486),(789,447),(804,444),(812,412),(837,410),
                 (878,418),(880,452),(855,472),(820,481),(810,493),(754,532),
                 (710,575),(685,585),(670,550)], np.int32)
cv2.fillPoly(guard, [poly], 255)
diff = np.max(np.abs(original.astype(np.int16)-plate.astype(np.int16)),axis=2)
gray = cv2.cvtColor(original,cv2.COLOR_BGR2GRAY)
b,g,r = [channel.astype(np.int16) for channel in cv2.split(original)]
foreground = (gray < 125) | ((r > 150) & (r-g > 10) & (r-b > 20)) | (gray > 210)
mask = ((diff>22)&(guard>0)&foreground).astype(np.uint8)*255
mask = cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((5,5),np.uint8))
mask = cv2.GaussianBlur(mask,(3,3),.5)
yy,xx = np.indices(mask.shape)
projection = (xx-748)*.84-(yy-505)*.54
upper = np.where(projection < 5, mask, 0).astype(np.uint8)
lower = np.where(projection > -5, mask, 0).astype(np.uint8)
upper_part = np.dstack((original,upper))
lower_part = np.dstack((original,lower))
stage = composite_part(plate, upper_part, (0,0), 0)
cv2.imwrite(str(p/'antebraco-03-rgba.png'), lower_part[400:550,700:890])
print('cutout:', inspect_alpha(lower))
for angle in (0,-4,4):
    frame = composite_part(stage, lower_part, (748,505), angle, cover=upper_part)
    cv2.imwrite(str(p/f'antebraco-03-{angle}.png'), cv2.resize(frame[390:580,660:900],(960,760)))
