#!/bin/bash
SYM=$1; MON=$2
OUT="results/h7_strategy_${SYM}_${MON}.csv"
LOG="logs/h7_${SYM}_${MON}.log"
if [ -s "$OUT" ]; then echo "[SKIP] $SYM $MON"; exit 0; fi
echo "[RUN ] $SYM $MON @ $(date +%H:%M:%S)"
python3 src/h7_backtest.py "$SYM" "$MON" > "$LOG" 2>&1 \
  && echo "[DONE] $SYM $MON" || { echo "[FAIL] $SYM $MON — see the log"; exit 1; }
