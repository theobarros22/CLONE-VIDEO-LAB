from pathlib import Path
import subprocess
import cv2
from scripts.generic_paper_rig import composite_part
from scripts.auto_performance import analyze_samples, decode_audio

p = Path('.tools/enhypen-test')
scope = {}
exec(compile((p / 'prova_mao.py').read_text(encoding='utf8'), 'prova_mao.py', 'exec'), scope)
stage, part = scope['stage'], scope['target']
events = analyze_samples(decode_audio(p / 'trecho.wav', 5), 16000, 24, 'member')
beats = [c['t0']/24 for c in events if c['tipo'] == 'impacto' and c['param']['instrumento'] == 'bumbo' and c['param']['intensidade'] >= .3]
cmd = ['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','720x1280','-r','12','-i','-',
       '-i',str(p/'trecho.wav'),'-t','5','-map','0:v:0','-map','1:a:0','-c:v','libx264',
       '-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(p/'prova-mao-v1.mp4')]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
try:
    for f in range(60):
        t = f/12
        previous = max((b for b in beats if b <= t), default=None)
        elapsed = t-previous if previous is not None else 1
        angle = 6 * max(0, 1-abs(elapsed-.18)/.18)
        image = composite_part(stage, part, (812,467), angle)
        proc.stdin.write(cv2.resize(image,(720,1280),interpolation=cv2.INTER_AREA).tobytes())
finally:
    proc.stdin.close()
if proc.wait() != 0:
    raise RuntimeError('FFmpeg failed')
print('hand preview complete')
