import json
import subprocess
from pathlib import Path
import cv2
import numpy as np
from scripts.auto_performance import analyze_samples, decode_audio
from scripts.generic_paper_rig import prepare_mouths, render_mouths, render_blinks

p = Path('.tools/enhypen-test')
scope = {}
exec(compile((p / 'prova_seis_maos.py').read_text(encoding='utf8'), 'prova_seis_maos.py', 'exec'), scope)
rig = json.loads((p / 'rig.json').read_text(encoding='utf8'))
eyes = json.loads((p / 'olhos-calibrados.json').read_text(encoding='utf8'))[0]
raw = json.loads((p / 'visemas-estimados.json').read_text(encoding='utf8'))['mouthCues']
scope['stage'] = prepare_mouths(scope['stage'], rig)
events = analyze_samples(decode_audio(p / 'trecho.wav', 5), 16000, 24, 'member')
beats = [c['t0']/24 for c in events if c['tipo']=='impacto' and c['param']['instrumento']=='bumbo' and c['param']['intensidade']>=.3]
banner = cv2.imread(str(p / 'placa-titulo.png'), cv2.IMREAD_UNCHANGED)
banner = cv2.resize(banner, (720, round(banner.shape[0]*720/banner.shape[1])), interpolation=cv2.INTER_AREA)
alpha = banner[:,:,3:4].astype(np.float32)/255
cmd = ['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','720x1280','-r','12','-i','-',
       '-i',str(p/'trecho.wav'),'-t','5','-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','veryfast',
       '-crf','19','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(p/'prova-seis-maos-canto.mp4')]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
try:
    for f in range(60):
        t = f / 12
        previous = max((b for b in beats if b <= t), default=None)
        elapsed = t-previous if previous is not None else 1
        amplitude = 3 * max(0, 1-abs(elapsed-.18)/.18)
        angles = [amplitude if i%2==0 else -amplitude for i in range(12)]
        image = scope['render'](angles)
        shape = next((c['value'] for c in raw if c['start'] <= t < c['end']), 'X')
        cues = [{'id':c['id'],'start':t,'end':t+1,'shape':shape} for c in rig['characters']]
        image = render_mouths(image, rig, cues, t)
        blinking = [c['id'] for i,c in enumerate(rig['characters']) if (f+i*17) % (43+3*i) in (0,1)]
        if blinking:
            image = render_blinks(image, eyes, blinking)
        image = cv2.resize(image,(720,1280),interpolation=cv2.INTER_AREA)
        height = banner.shape[0]
        image[:height] = (banner[:,:,:3]*alpha + image[:height]*(1-alpha)).astype(np.uint8)
        proc.stdin.write(image.tobytes())
finally:
    proc.stdin.close()
if proc.wait() != 0:
    raise RuntimeError('FFmpeg failed')
print('preview complete')
