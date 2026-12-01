from pathlib import Path
import json
import subprocess
import sys
import cv2

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.auto_performance import analyze_samples, decode_audio
from scripts.generic_paper_rig import render_joints, validate_joint_cues, validate_rig

p = Path('.tools/enhypen-test')
scope = {}
exec(compile((p/'prova_antebraco.py').read_text(encoding='utf8'), 'prova_antebraco.py', 'exec'), scope)
stage, lower, upper = (scope[k] for k in ('stage','lower_part','upper_part'))
rig = validate_rig(json.loads((Path('docs/examples/enhypen')/'rig-joints-v1.json').read_text(encoding='utf8')))
events = analyze_samples(decode_audio(p/'trecho.wav', 5), 16000, 24, 'member')
beats = [c['t0']/24 for c in events if c['tipo']=='impacto' and c['param']['instrumento']=='bumbo' and c['param']['intensidade']>=.3]
joint_cues = []
for f in range(60):
    t = f / 12
    previous = max((beat for beat in beats if beat <= t), default=None)
    elapsed = t - previous if previous is not None else 1
    joint_cues.append({'id': 'integrante_3', 'joint': 'forearm_right', 'start': t,
                       'end': t + 1 / 12, 'angle': 4 * max(0, 1 - abs(elapsed - .18) / .18)})
joint_cues = validate_joint_cues(rig, joint_cues)
joint_layers = {('integrante_3', 'forearm_right'): {'part': lower, 'cover': upper}}
output = p/'prova-antebraco-03.mp4'
cmd = ['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','720x1280','-r','12','-i','-',
       '-i',str(p/'trecho.wav'),'-t','5','-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','veryfast',
       '-crf','19','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(output)]
proc = subprocess.Popen(cmd,stdin=subprocess.PIPE)
try:
    for f in range(60):
        t = f/12
        frame = render_joints(stage, rig, joint_layers, joint_cues, t)
        proc.stdin.write(cv2.resize(frame,(720,1280),interpolation=cv2.INTER_AREA).tobytes())
finally:
    proc.stdin.close()
if proc.wait()!=0:
    raise RuntimeError('FFmpeg failed')
print('preview complete')
