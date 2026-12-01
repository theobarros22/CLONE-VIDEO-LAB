import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
from scripts.auto_performance import analyze_samples, decode_audio
from scripts.generic_paper_rig import prepare_mouths, render_mouths, render_blinks, validate_rig

root = Path('.tools/enhypen-test')
rig = validate_rig(json.loads((root / 'rig.json').read_text(encoding='utf8')))
rig4 = validate_rig(json.loads((root / 'rig-pose-4.json').read_text(encoding='utf8')))
rigs = [rig, rig, rig, rig4, rig]
eyes = json.loads((root / 'olhos-calibrados.json').read_text(encoding='utf8'))
images = [cv2.imread(str(root / name)) for name in ('master-aprovado.png', 'pose-2.png', 'pose-3.png', 'pose-4.png', 'pose-5.png')]
if any(image is None for image in images):
    raise RuntimeError('A pose image is missing')
neutral = [prepare_mouths(image, pose_rig) for image, pose_rig in zip(images, rigs)]
raw = json.loads((root / 'visemas-completos.json').read_text(encoding='utf8'))['mouthCues']
duration = 220.473469
fps = 12
shapes = ['X'] * math.ceil(duration * fps)
for cue in raw:
    for i in range(max(0, math.ceil(cue['start'] * fps)), min(len(shapes), math.ceil(cue['end'] * fps))):
        shapes[i] = cue['value']
voice = decode_audio(root / 'voz-completa.wav', duration)
sample_rate = 16000
gated = 0
for i, shape in enumerate(shapes):
    window = voice[round(i * sample_rate / fps):round((i + 1) * sample_rate / fps)]
    energy = float(np.sqrt(np.mean(window * window))) if len(window) else 0.0
    if energy < .01 and shape not in ('X', 'A'):
        shapes[i] = 'X'
        gated += 1
print(f'{gated} estimated mouth shapes closed in low-energy vocal frames', flush=True)
audio = root / 'musica-original.m4a'
events = analyze_samples(decode_audio(audio, duration), 16000, 24, 'member')
beats = [c['t0'] / 24 for c in events if c['tipo'] == 'impacto'
         and c['param']['instrumento'] == 'bumbo' and c['param']['intensidade'] >= .28]
cycle = (0, 1, 2, 4, 3, 2, 4, 0, 3, 1)
output = root / 'clipe-banda-papel-v5.mp4'
cmd = ['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24',
       '-s', '1080x1920', '-r', str(fps), '-i', '-', '-i', str(audio),
       '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'libx264', '-preset', 'veryfast',
       '-crf', '20', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k',
       '-movflags', '+faststart', str(output)]
proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
beat_idx = 0
states = []
try:
    for frame_no, shape in enumerate(shapes):
        t = frame_no / fps
        while beat_idx < len(beats) and beats[beat_idx] <= t:
            beat_idx += 1
        pose = cycle[beat_idx % len(cycle)]
        blinking = [c['id'] for i, c in enumerate(rig['characters'])
                    if (frame_no + i * 17) % (43 + 3 * i) in (0, 1)]
        states.append([pose, shape, blinking])
        cues = [{'id': character['id'], 'start': t, 'end': t + 1, 'shape': shape}
                for character in rig['characters']]
        frame = render_mouths(neutral[pose], rigs[pose], cues, t)
        if blinking:
            frame = render_blinks(frame, eyes[pose], blinking)
        proc.stdin.write(cv2.resize(frame, (1080, 1920), interpolation=cv2.INTER_CUBIC).tobytes())
        if frame_no and frame_no % 720 == 0:
            print(f'{t:.0f}s rendered', flush=True)
finally:
    proc.stdin.close()
if proc.wait() != 0:
    raise RuntimeError('FFmpeg failed')
(root / 'estados-v5.json').write_text(json.dumps(states), encoding='utf8')
print('Finished', output, flush=True)
