from pathlib import Path
import subprocess
import cv2
from scripts.auto_performance import analyze_samples, decode_audio
from scripts.generic_paper_rig import composite_part

p = Path('.tools/enhypen-test')
scope = {}
exec(compile((p/'prova_antebraco.py').read_text(encoding='utf8'), 'prova_antebraco.py', 'exec'), scope)
stage, lower, upper = (scope[k] for k in ('stage','lower_part','upper_part'))
events = analyze_samples(decode_audio(p/'trecho.wav', 5), 16000, 24, 'member')
beats = [c['t0']/24 for c in events if c['tipo']=='impacto' and c['param']['instrumento']=='bumbo' and c['param']['intensidade']>=.3]
output = p/'prova-antebraco-03.mp4'
cmd = ['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','720x1280','-r','12','-i','-',
       '-i',str(p/'trecho.wav'),'-t','5','-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','veryfast',
       '-crf','19','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(output)]
proc = subprocess.Popen(cmd,stdin=subprocess.PIPE)
try:
    for f in range(60):
        t = f/12
        prev = max((b for b in beats if b <= t),default=None)
        elapsed = t-prev if prev is not None else 1
        angle = 4*max(0,1-abs(elapsed-.18)/.18)
        frame = stage.copy()
        frame[390:580,660:900] = composite_part(stage[390:580,660:900], lower[390:580,660:900],
                                               (748-660,505-390),angle,cover=upper[390:580,660:900])
        proc.stdin.write(cv2.resize(frame,(720,1280),interpolation=cv2.INTER_AREA).tobytes())
finally:
    proc.stdin.close()
if proc.wait()!=0:
    raise RuntimeError('FFmpeg failed')
print('preview complete')
