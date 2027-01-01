#!/bin/bash
# 材料1つから動画を1本作る。 make.sh <材料.json> <出来上がり.mp4> [並列数] [novoice]
set -e; D=$(dirname "$(readlink -f "$0")"); W=$(mktemp -d); trap 'rm -r "$W"' EXIT; J=$1; V=
export VIDEO_PAGE=${VIDEO_PAGE:-$D/../.video/page}; [ -f "$VIDEO_PAGE/soccer.html" ] || python3 "$D/mkpage.py" "$VIDEO_PAGE"
if [ "$4" != novoice ]; then python3 "$D/voice.py" speak "$1" "$W/v"; J=$W/v/day.json; V=$W/v/voice.json; fi
node "$D/cap.js" "$J" full "$W" "${3:-4}"; python3 "$D/audio.py" "$W" $V
ffmpeg -y -loglevel error -f concat -safe 0 -i "$W/list.txt" -i "$W/a.wav" -c:v copy -c:a aac -b:a 160k -shortest -movflags +faststart "$2"
