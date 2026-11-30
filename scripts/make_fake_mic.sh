#!/usr/bin/env bash
# Wrap an utterance in silence for the browser E2E test's fake microphone:
# 1.5 s silence + speech + 10 s silence (Chromium loops the file).
# Usage: scripts/make_fake_mic.sh input.wav output.wav
set -euo pipefail
ffmpeg -loglevel error -y \
  -f lavfi -t 1.5 -i anullsrc=r=16000:cl=mono -i "$1" -f lavfi -t 10 -i anullsrc=r=16000:cl=mono \
  -filter_complex "[0][1][2]concat=n=3:v=0:a=1" -ar 48000 -ac 1 -sample_fmt s16 "$2"
echo "wrote $2"
