import os, sys, subprocess
from multiprocessing import Pool
D = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, D)
import overlay
def one(f):
    p = os.path.join(D, 'final', '%04d.png' % f)
    if not os.path.exists(p):
        overlay.compose(f, os.path.join(D, 'frames', '%04d.png' % f)).save(p, compress_level=1)
if __name__ == '__main__':
    a, b, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    os.makedirs(os.path.join(D, 'final'), exist_ok=True)
    miss = [f for f in range(a, b) if not os.path.exists(os.path.join(D, 'frames', '%04d.png' % f))]
    assert not miss, f'missing frames {miss[:5]}'
    with Pool(4) as pl: pl.map(one, range(a, b), chunksize=8)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '24', '-start_number', str(a), '-i', os.path.join(D, 'final', '%04d.png'),
        '-frames:v', str(b - a), '-c:v', 'libx264', '-preset', 'slow', '-crf', '15', '-profile:v', 'high', '-pix_fmt', 'yuv420p', '-g', '48', out], check=True)
    print('segment done', out)
