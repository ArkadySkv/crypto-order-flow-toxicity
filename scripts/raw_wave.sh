#!/bin/bash
WAVE=${1:?file(s) volny obyazatelen}; P=${2:-6}
nohup xargs -a "$WAVE" -n 2 -P "$P" bash scripts/raw_job.sh \
  > "logs/raw_wave_$(date +%Y%m%d_%H%M).log" 2>&1 &
echo "raw wave PID=$! — progress: bash scripts/raw_panel.sh"
