#!/bin/bash
# H7 volna: xargs po file(s) "SYM MON", job idempotenten (h7_job.sh).
WAVE=${1:?file(s) volny obyazatelen}
P=${2:-4}
nohup xargs -a "$WAVE" -n 2 -P "$P" bash scripts/h7_job.sh \
  > "logs/h7_wave_$(date +%Y%m%d_%H%M).log" 2>&1 &
echo "h7 wave PID=$! — status: bash scripts/h7_panel.sh"
