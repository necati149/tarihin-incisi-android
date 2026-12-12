#!/bin/bash
# usage: worker_space.sh START END   (frames START..END-1) -> raw_XXXX.mp4
set -e
cd "$(dirname "$0")"
A=$1; B=$2
command -v uv >/dev/null || pip install -q uv
[ -x venv/bin/python ] || uv venv -q -p 3.13 venv
uv pip install -q -p venv/bin/python bpy==5.3.1 numpy pillow
[ -f space.blend ] || venv/bin/python build_space.py > logs_build.txt 2>&1
mkdir -p frames
NP=${NPROC:-2}
if [ "$NP" = 1 ]; then venv/bin/python render.py -- frames $A:$B > logs_r0.txt 2>&1
else for i in 0 1; do THREADS=2 venv/bin/python render.py -- frames $A:$B $i 2 > logs_r$i.txt 2>&1 & done; wait; fi
N=$((B-A)); X=$(printf %04d $A)
ffmpeg -y -loglevel error -framerate 24 -start_number $A -i frames/%04d.png -frames:v $N -c:v libx264 -preset slow -crf 12 -pix_fmt yuv420p raw_$X.mp4
ffprobe -v error -count_packets -show_entries stream=width,height,nb_read_packets -of csv=p=0 raw_$X.mp4
