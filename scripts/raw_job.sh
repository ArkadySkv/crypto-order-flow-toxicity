#!/bin/bash
# v2t (471): requires ONLY trades. bookTicker in Vision is dead since 2024-04.
SYM=$1; MON=$2
LOG="logs/raw_${SYM}_${MON}.log"
T="data/raw/${SYM}_trades_${MON}.parquet"
if [ -s "$T" ]; then echo "[SKIP] $SYM $MON"; exit 0; fi
echo "[RUN ] $SYM $MON @ $(date +%H:%M:%S)"
python3 src/data_loader.py "$SYM" --months "$MON" > "$LOG" 2>&1
if [ -s "$T" ]; then echo "[DONE] $SYM $MON"; else echo "[FAIL] $SYM $MON — sm. $LOG"; exit 1; fi
