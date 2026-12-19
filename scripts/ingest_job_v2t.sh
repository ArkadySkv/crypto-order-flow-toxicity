#!/bin/bash
SYM=$1; MON=$2
OUT="data/processed/${SYM}_toxicity_features_v2t_v2_${MON}.parquet"
if [ -s "$OUT" ]; then echo "[SKIP] v2t_v2 $SYM $MON"; exit 0; fi
echo "[RUN ] v2t_v2 $SYM $MON @ $(date +%H:%M:%S)"
python3 scripts/build_v2t_month.py "$SYM" "$MON" > "logs/ingest_${SYM}_${MON}.log" 2>&1
if [ -s "$OUT" ]; then echo "[DONE] v2t_v2 $SYM $MON"; else echo "[FAIL] v2t_v2 $SYM $MON — sm. logs/ingest_${SYM}_${MON}.log"; exit 1; fi
