#!/bin/bash
# usage: worker_raw.sh START END   (frames START..END-1) -> raw_XXXX.mp4 (no overlay)
set -e
cd "$(dirname "$0")"
A=$1; B=$2
command -v uv >/dev/null || pip install -q uv
[ -x venv/bin/python ] || uv venv -q -p 3.13 venv
uv pip install -q -p venv/bin/python bpy==5.3.1 numpy pillow
venv/bin/python build_scene.py > logs_build.txt 2>&1
mkdir -p frames
NP=${NPROC:-2}
if [ "$NP" = 1 ]; then NOEMIT=1 venv/bin/python render.py -- frames $A:$B > logs_r0.txt 2>&1
else for i in 0 1; do NOEMIT=1 THREADS=2 venv/bin/python render.py -- frames $A:$B $i 2 > logs_r$i.txt 2>&1 & done; wait; fi
N=$((B-A))
ffmpeg -y -loglevel error -framerate 24 -start_number $A -i frames/%04d.png -frames:v $N -c:v libx264 -preset slow -crf 12 -pix_fmt yuv420p raw_$(printf %04d $A).mp4
ls -la raw_*.mp4
