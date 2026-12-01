import math
import subprocess
from pathlib import Path
import cv2
from scripts.generic_paper_rig import composite_part
from scripts.auto_performance import analyze_samples, decode_audio

p = Path('.tools/enhypen-test')
scope = {}
source = (p / 'prova_pe_chapa.py').read_text(encoding='utf8')
exec(compile(source, 'prova_pe_chapa.py', 'exec'), scope)
stage, part, cover, lifted_cover = (scope[k] for k in ('stage', 'part', 'cover', 'lifted_cover'))
cv2.imwrite(str(p / 'chapa-pe-local.png'), stage)
cv2.imwrite(str(p / 'rig-pe-louro.png'), part)
output = p / 'prova-pe-junta-v3.mp4'
events = analyze_samples(decode_audio(p / 'trecho.wav', 5), 16000, 24, 'member')
beats = [cue['t0'] / 24 for cue in events if cue['tipo'] == 'impacto'
         and cue['param']['instrumento'] == 'bumbo' and cue['param']['intensidade'] >= .3]
cmd = ['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','720x1280',
       '-r','12','-i','-','-i',str(p / 'trecho.wav'),'-t','5', '-map','0:v:0','-map','1:a:0',
       '-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p',
       '-c:a','aac','-shortest',str(output)]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
try:
    for f in range(60):
        t = f / 12
        previous = max((beat for beat in beats if beat <= t), default=None)
        elapsed = t - previous if previous is not None else 1
        angle = -4 * max(0, 1 - abs(elapsed - .18) / .18)
        image = composite_part(stage, part, (527,1437), angle, cover=lifted_cover if angle < -1 else cover)
        proc.stdin.write(cv2.resize(image,(720,1280),interpolation=cv2.INTER_AREA).tobytes())
finally:
    proc.stdin.close()
if proc.wait() != 0:
    raise RuntimeError('FFmpeg failed')
print(output)
