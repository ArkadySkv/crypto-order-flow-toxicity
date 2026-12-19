#!/bin/bash
# Master-tsepochka v2t: syre -> IS-feature(s) -> compat -> faza B. SKIP-bezopasen.
set -u
cd ~/Documents/crypto-order-flow-toxicity
echo "[MASTER] faza A: raw trades-only wave (P=6)"
xargs -a /tmp/raw_v2t.txt -n 2 -P 6 bash scripts/raw_job.sh >> logs/raw_v2t.log 2>&1
echo "[MASTER] faza A: done=$(grep -c '\[DONE\]' logs/raw_v2t.log), fail=$(grep -c '\[FAIL\]' logs/raw_v2t.log)"

echo "[MASTER] faza B-IS: v2t-feature(s) na IS-month(s)"
for sym in ETHUSDT SOLUSDT DOGEUSDT; do
  python3 src/toxicity_features_v2t.py "$sym" --months 2023-10,2023-11,2023-12
done

echo "[MASTER] label compat check:"
python3 scripts/label_compat_check.py || true

echo "[MASTER] faza B: v2t_v2 po vsem gotovym month(s) (P=2)"
python3 - <<'PY' > /tmp/ingest_v2t_tasks.txt
from pathlib import Path
import re
for p in sorted(Path("data/processed").glob("*_toxicity_features_v2t_20*.parquet")):
    m = re.match(r"([A-Z]+)_toxicity_features_v2t_(\d{4}-\d{2})\.parquet", p.name)
    if m:
        print(f"{m.group(1)} {m.group(2)}")
PY
wc -l < /tmp/ingest_v2t_tasks.txt
xargs -a /tmp/ingest_v2t_tasks.txt -n 2 -P 2 bash scripts/ingest_job_v2t.sh > logs/ingest_v2t.log 2>&1
echo "[MASTER] faza B: done=$(grep -c '\[DONE\]' logs/ingest_v2t.log), fail=$(grep -c '\[FAIL\]' logs/ingest_v2t.log)"
echo "[MASTER] Done. Status: bash scripts/raw_panel.sh; log: logs/v2t_master.log"
