#!/bin/bash
# usage: worker.sh START END   (frames START..END-1)
set -e
cd "$(dirname "$0")"
A=$1; B=$2
command -v uv >/dev/null || pip install -q uv
[ -x venv/bin/python ] || uv venv -q -p 3.13 venv
uv pip install -q -p venv/bin/python bpy==5.3.1 numpy pillow
venv/bin/python build_scene.py > logs_build.txt 2>&1
mkdir -p frames
for i in 0 1; do THREADS=2 venv/bin/python render.py -- frames $A:$B $i 2 > logs_r$i.txt 2>&1 & done
wait
venv/bin/python seg.py $A $B seg_$(printf %04d $A).mp4
