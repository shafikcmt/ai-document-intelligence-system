"""Assemble slides/*.png into the demo MP4 (fade transitions, silent audio track)."""
import json, subprocess
sc = json.load(open('slides/durations.json')); F = 0.6
inputs, filt = [], []
for i, (sid, d) in enumerate(sc):
    inputs += ['-loop', '1', '-t', str(d + F), '-i', f'slides/{sid}.png']
    filt.append(f'[{i}:v]scale=1920:1080,format=yuv420p,setsar=1,fps=30[v{i}]')
last, t = 'v0', sc[0][1]
for i in range(1, len(sc)):
    filt.append(f'[{last}][v{i}]xfade=transition=fade:duration={F}:offset={t}[x{i}]')
    last, t = f'x{i}', t + sc[i][1]
total = t + F
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', *inputs, '-f', 'lavfi', '-t', str(total), '-i', 'anullsrc=r=44100:cl=stereo',
    '-filter_complex', ';'.join(filt), '-map', f'[{last}]', '-map', f'{len(sc)}:a', '-c:v', 'libx264', '-crf', '20',
    '-preset', 'medium', '-c:a', 'aac', '-shortest', '-movflags', '+faststart', 'demo_silent_captions.mp4'], check=True)
print('duration', total)
