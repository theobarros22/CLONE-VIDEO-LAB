import math
import subprocess
from pathlib import Path
import cv2
from scripts.generic_paper_rig import composite_part

p = Path('.tools/enhypen-test')
scope = {}
source = (p / 'prova_pe_chapa.py').read_text(encoding='utf8')
exec(compile(source, 'prova_pe_chapa.py', 'exec'), scope)
stage, part = scope['stage'], scope['part']
cv2.imwrite(str(p / 'chapa-pe-local.png'), stage)
cv2.imwrite(str(p / 'rig-pe-louro.png'), part)
output = p / 'prova-pe-articulado.mp4'
cmd = ['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','720x1280',
       '-r','12','-i','-','-i',str(p / 'trecho.wav'),'-t','5', '-map','0:v:0','-map','1:a:0',
       '-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p',
       '-c:a','aac','-shortest',str(output)]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
try:
    for f in range(60):
        angle = 4 * math.sin(2 * math.pi * f / 12 / .54)
        image = composite_part(stage, part, (527,1437), angle)
        proc.stdin.write(cv2.resize(image,(720,1280),interpolation=cv2.INTER_AREA).tobytes())
finally:
    proc.stdin.close()
if proc.wait() != 0:
    raise RuntimeError('FFmpeg failed')
print(output)
