#!/bin/bash
SYM=$1; MON=$2
source "$(dirname "$0")/ingest.env"
OUT="data/processed/${SYM}_toxicity_features_v2a_${MON}.parquet"
LOG="logs/ingest_${SYM}_${MON}.log"
if [ -s "$OUT" ]; then echo "[SKIP] $SYM $MON"; exit 0; fi
echo "[RUN ] $SYM $MON @ $(date +%H:%M:%S)"
if [ -z "${RAW_DL_CMD_TEMPLATE}" ] || [ -z "${FEATURE_BUILD_CMD_TEMPLATE}" ]; then
  echo "[FAIL] $SYM $MON — ingest.env not filled"; exit 1
fi
bash -c "$(echo "${RAW_DL_CMD_TEMPLATE//\{sym\}/$SYM}" | sed "s/{mon}/$MON/g")" > "$LOG" 2>&1 \
&& bash -c "$(echo "${FEATURE_BUILD_CMD_TEMPLATE//\{sym\}/$SYM}" | sed "s/{mon}/$MON/g")" >> "$LOG" 2>&1 \
&& { [ -s "$OUT" ] && echo "[DONE] $SYM $MON" || { echo "[FAIL] $SYM $MON — v2a not created"; exit 1; } } \
|| { echo "[FAIL] $SYM $MON — sm. $LOG"; exit 1; }
