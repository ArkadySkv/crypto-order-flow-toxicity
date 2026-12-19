#!/bin/bash
# Resumable overnight ingest wave.
# usage: bash scripts/ingest_wave.sh /tmp/ingest_w1.txt [P] ; default P=2
WAVE=${1:?file(s) volny obyazatelen}
P=${2:-2}
nohup xargs -a "$WAVE" -n 2 -P "$P" bash scripts/ingest_job.sh \
  > "logs/ingest_wave_$(date +%Y%m%d_%H%M).log" 2>&1 &
echo "wave started, PID=$! — log at logs/, status: bash scripts/h7_panel.sh"
