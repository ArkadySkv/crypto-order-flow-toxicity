#!/usr/bin/env python3
import sys, os, subprocess
sys.path.insert(0, "src")
import pyarrow.parquet as pq

months, y, m = [], 2024, 4
while (y, m) <= (2026, 11):
    months.append(f"{y}-{m:02d}"); m += 1
    if m == 13: y, m = y + 1, 1
pairs = [(s, mo) for s in ["ETHUSDT", "SOLUSDT", "DOGEUSDT"] for mo in months]
pairs += [("DOGEUSDT", "2024-02"), ("DOGEUSDT", "2024-03")]
rebuild = "--rebuild" in sys.argv
bad = []
for sym, mon in pairs:
    f = f"data/processed/{sym}_toxicity_features_v2a_{mon}.parquet"
    if not os.path.exists(f) or os.path.getsize(f) == 0:
        bad.append((sym, mon)); continue
    try:
        pq.ParquetFile(f).metadata.num_rows
    except Exception:
        bad.append((sym, mon))
print(f"OK: {len(pairs)-len(bad)}/{len(pairs)}")
if bad:
    for s, mo in bad: print(f"  BAD/MISSING: {s} {mo}")
    if rebuild:
        for s, mo in bad:
            subprocess.run(["bash", "scripts/ingest_job.sh", s, mo])
