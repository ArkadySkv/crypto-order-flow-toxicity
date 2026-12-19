#!/usr/bin/env bash
# SOL books 2024-02/03 append chain (auto-wait + idempotent; #322/#320)
# Readiness signal: the .CHECKSUM file appears only AFTER the zip is fully
# downloaded by dl_monthly.sh (zip first, CHECKSUM second) — no pgrep needed.
set -u
R="$HOME/Documents/crypto-order-flow-toxicity"; cd "$R"
LOG=logs/sol_books_append.log

echo "=== SOL books watch START $(date -Is) ===" | tee -a "$LOG"

for m in 2024-02 2024-03; do
  z="data/raw/SOLUSDT-bookTicker-$m.zip"
  until [ -f "$z.CHECKSUM" ]; do
    echo "[watch] waiting for $m ($(du -h "$z" 2>/dev/null | cut -f1) so far) $(date +%H:%M:%S)" | tee -a "$LOG"
    sleep 300
  done
  echo "=== book $m landed $(date -Is) ===" | tee -a "$LOG"
  python3 scripts/rebuild_monthly.py --only "SOLUSDT:$m" 2>&1 | tee -a "$LOG"
  python3 src/toxicity_features.py  SOLUSDT 2>&1 | tee -a "$LOG"
  python3 src/toxicity_features_v2.py SOLUSDT 2>&1 | tee -a "$LOG"
  python3 src/build_v2a.py SOLUSDT "$m" 2>&1 | tee -a "$LOG"
done

# final WF re-run: discovers all v2a months, appends new folds to the grid CSV
python3 src/walk_forward.py SOLUSDT --sample 4000000 --tag full4m 2>&1 | tee -a logs/wf_sol_full4m.log
echo "=== SOL folds appended $(date -Is) ===" | tee -a "$LOG"
