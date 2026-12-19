#!/bin/bash
# ============================================================
# day_plan_2026-12-09.sh — day orchestrator (dec.509)
# Idempotenten: Restart na lyuboy stadii bezopasen.
# Vsyo cherez tmux:  tmux new-session -d -s dayplan 'bash scripts/day_plan_2026-12-09.sh'
# Targeted:         bash scripts/day_plan_2026-12-09.sh status|cleanup|gapfill|master|oos|cross
# ============================================================
set -uo pipefail
W0=2023-10; W1=2026-11            # 2026-12 isklyuchyon: nepolnyy tekuschiy month(s)
SYMBOLS="ETHUSDT SOLUSDT DOGEUSDT"
IS="2023-10 2023-11 2023-12 2024-01 2024-02 2024-03"
LOG=logs/dayplan_20261209.log
mkdir -p logs data/tmp

log(){ echo "[$(date '+%F %T')] $*" | tee -a "$LOG"; }
die(){ log "FATAL: $*"; exit 1; }

list_months(){                    # list_months FROM TO
python3 - "$1" "$2" <<'PY'
import sys
y, m = map(int, sys.argv[1].split('-'))
Y, M = map(int, sys.argv[2].split('-'))
while (y, m) <= (Y, M):
    print(f"{y}-{m:02d}")
    m += 1
    if m == 13: y, m = y + 1, 1
PY
}

missing_months(){                 # sym — month(s) bez parquet (argv, bez stdin)
python3 -c '
import os, sys
sym = sys.argv[1]
y, m = map(int, sys.argv[2].split("-")); Y, M = map(int, sys.argv[3].split("-"))
while (y, m) <= (Y, M):
    f = f"{y}-{m:02d}"
    if not os.path.exists(f"data/raw/{sym}_trades_{f}.parquet"): print(f)
    m += 1
    if m == 13: y, m = y + 1, 1
' "$1" "$W0" "$W1"
}

free_gb(){ df --output=avail -BG . | tail -1 | tr -dc '0-9'; }
wave_alive(){ pgrep -f 'src/data_loader\.py' >/dev/null || pgrep -f 'raw_job\.sh' >/dev/null; }

ingest_one(){                     # sym month — backfill with disk guard
  local sym=$1 m=$2
  while [ "$(free_gb)" -lt 30 ]; do
    log "DISK GUARD <30G: cleaning data/tmp, 10 min pause"
    rm -f data/tmp/*.zip 2>/dev/null
    sleep 600
  done
  log "INGEST ${sym} ${m}"
  if ! python3 src/data_loader.py "$sym" --months "$m" >>"logs/raw_${sym}_${m}.log" 2>&1; then
    log "WARN: loader failed on ${sym} ${m} — log at logs/raw_${sym}_${m}.log, continuing"
    return 1
  fi
  grep -q "\[DONE\] ${sym} ${m}$" logs/raw_v2t.log || \
    echo "[DONE] ${sym} ${m} @ $(date +%H:%M:%S) (dayplan driver)" >> logs/raw_v2t.log
}

build_one(){                      # sym month — sborka v2t odnogo month(s)
  local sym=$1 m=$2
  [ -f "data/processed/${sym}_toxicity_features_v2t_${m}.parquet" ] && return 0
  log "V2T ${sym} ${m}"
  python3 src/toxicity_features_v2t.py "$sym" --months "$m" >>logs/master_v2t.log 2>&1 \
    || die "builder failed on ${sym} ${m} — sm. logs/master_v2t.log (if the CLI differs, fix build_one)"
}

stage_status(){
  log "--- STATUS ---"
  log "DONE total: $(grep -c '\[DONE\]' logs/raw_v2t.log)"
  log "loader process: $(wave_alive && echo ALIVE || echo DEAD)"
  log "disk free: $(free_gb)G"
  for s in $SYMBOLS; do
    log "missing raw ${s}: $(missing_months "$s" < <(list_months "$W0" "$W1") | tr '\n' ' ')"
  done
  log "tail raw_v2t.log:"; tail -3 logs/raw_v2t.log | sed 's/^/    /'
}

stage_cleanup(){
  wave_alive && die "loader active — not touching tmp (backfill collision risk)"
  local before; before=$(free_gb)
  rm -f data/tmp/*.zip 2>/dev/null; rm -rf data/tmp/duckdb_temp/* 2>/dev/null
  log "cleanup: freed $(( $(free_gb) - before ))G, free $(free_gb)G"
  [ "$(free_gb)" -lt 30 ] && die "after cleanup <30G — manual disk triage"
}

stage_gapfill(){
  wave_alive && die "zagruzchik eschyo zhiv — gapfill otlozhen (kolliziya zagruzOK)"
  local rc=0
  for s in $SYMBOLS; do
    for m in $(missing_months "$s" < <(list_months "$W0" "$W1")); do
      ingest_one "$s" "$m" || rc=1
    done
    log "GAPFILL ${s}: missing remaining = $(missing_months "$s" < <(list_months "$W0" "$W1") | wc -l)"
  done
  return $rc
}

stage_master(){
  for s in $SYMBOLS; do
    local miss; miss=$(missing_months "$s" < <(list_months "$W0" "$W1"))
    [ -z "$miss" ] || die "raw not built (${s}): $miss"
  done
  # 1) ETH OOS — day priority (main milestone), 2) SOL/DOGE IS — for cross-replication
  for m in $(list_months 2024-04 2026-11); do build_one ETHUSDT "$m"; done
  for s in SOLUSDT DOGEUSDT; do for m in $IS; do build_one "$s" "$m"; done; done
  log "master: sborka ETH OOS + SOL/DOGE IS Completed (OOS SOL/DOGE — otdelno, ne bloker)"
}

stage_oos(){
  [ -f src/phase_oos_eval.py ] || die "net src/phase_oos_eval.py — sozdat required for the OOS stage"
  python3 src/phase_oos_eval.py || die "OOS eval upal — sm. vyvod vyshe"
}

stage_cross(){
  for s in SOLUSDT DOGEUSDT; do
    for m in $IS; do
      [ -f "data/processed/${s}_toxicity_features_v2t_${m}.parquet" ] || \
        die "net IS v2t ${s} ${m} — run stage master first"
    done
  done
  python3 src/phase_h_select.py SOLUSDT DOGEUSDT
}

stage_all(){
  stage_status
  stage_cleanup
  stage_gapfill   || log "gapfill ended incomplete — master below will fail honestly anyway"
  stage_master
  stage_oos
  stage_cross
  log "=== DAYPLAN COMPLETE: summary ==="
  log "DONE total: $(grep -c '\[DONE\]' logs/raw_v2t.log)"
  [ -f data/processed/phase_oos_eval.json ] && log "OOS eval: data/processed/phase_oos_eval.json gotov"
  [ -f data/processed/phase_h_stage1_SOLUSDT.json ] || true
  log "kross-replikatsiya: sm. stage_cross output above"
}

case "${stage:-all}" in
  status)  stage_status ;;
  cleanup) stage_cleanup ;;
  gapfill) stage_gapfill ;;
  master)  stage_master ;;
  oos)     stage_oos ;;
  cross)   stage_cross ;;
  all)     stage_all ;;
  *) die "unknown stage: $stage (status|cleanup|gapfill|master|oos|cross|all)" ;;
esac
