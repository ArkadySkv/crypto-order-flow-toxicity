#!/usr/bin/env bash
# morning_batch.sh v2 (ASCII-only per lesson #115)
# no set -u: unbound-variable class errors are banned outright;
# explicit arg guard instead (loud failure, L4).
LOG="logs/morning_batch_$(date +%Y%m%d).log"

dl() {
  local sym="$1"; local df="$2"; local m="$3"
  if [ -z "$sym" ] || [ -z "$df" ] || [ -z "$m" ]; then
    echo "[arg-error] dl got: '$sym' '$df' '$m'" >> "$LOG"; return 1
  fi
  local out="data/raw/${sym}_${df}_${m}.parquet"
  local i rc
  if [ -f "$out" ]; then echo "[skip] $sym $df $m" >> "$LOG"; return 0; fi
  for i in 1 2 3; do
    bash scripts/dl_month.sh "$sym" "$df" "$m" "$out" >> "$LOG" 2>&1; rc=$?
    if [ "$rc" -eq 0 ]; then return 0; fi
    echo "[retry $i/3 rc=$rc] $sym $df $m" >> "$LOG"; sleep $((i*120))
  done
  echo "[FAILED] $sym $df $m" >> "$LOG"; return 1
}

book_lane()   { local s="$1"; shift; local m; for m in "$@"; do dl "$s" bookTicker "$m"; done; }
trades_lane() { local s="$1"; shift; local m; for m in "$@"; do dl "$s" trades "$m"; done; }

book_lane   DOGEUSDT 2024-03 2024-02 2024-04 2024-05 2024-06 2024-07 2023-05 2023-06 2023-07 2023-08 2023-09 &
trades_lane DOGEUSDT 2024-02 2024-04 2024-05 2024-06 2024-07 2023-05 2023-06 2023-07 2023-08 2023-09 &
wait
echo "[DOGE batch done]" >> "$LOG"

book_lane   SOL 2023-10 2023-11 2023-12 2024-01 &
trades_lane SOL 2023-10 2023-11 2023-12 2024-01 &
wait
echo "[SOL batch done]" >> "$LOG"
