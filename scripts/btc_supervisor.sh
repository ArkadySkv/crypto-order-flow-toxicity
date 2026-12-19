#!/usr/bin/env bash
# btc_supervisor — tops up BTCUSDT to the full grid, idempotent, .part progress preserved.
cd "$(dirname "$0")/.." || exit 1
for round in 1 2 3 4 5; do
  python3 - <<'PY'
from pathlib import Path
months = [f"{y}-{mm:02d}" for y,r in [(2024,range(6,13)),(2025,range(1,13)),(2026,range(1,12))] for mm in r]
missing = [m for m in months if not Path(f"data/raw/BTCUSDT_trades_{m}.parquet").exists()]
print("STATUS:", len(months)-len(missing), "/", len(months), "on disk; missing:", missing or "none")
import sys; sys.exit(1 if missing else 0)
PY
  [ $? -eq 0 ] && { echo "[SUPERVISOR] COMPLETE"; exit 0; }
  echo "[SUPERVISOR] round $round — Starting kachalki"
  python3 scripts/btc_futures_download.py || true
done
echo "[SUPERVISOR] grid not completed within 5 rounds — smotri FATAL-rows vyshe"
exit 1
