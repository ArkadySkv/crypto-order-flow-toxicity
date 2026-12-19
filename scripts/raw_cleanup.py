#!/usr/bin/env python3
import sys, os
import pyarrow.parquet as pq
apply_ = "--apply" in sys.argv
pairs = [(s, m) for s in ["ETHUSDT","SOLUSDT","DOGEUSDT"]
         for m in ["2023-10","2023-11","2023-12","2024-01","2024-02","2024-03"]]
freed = 0
for sym, mon in pairs:
    v2a = f"data/processed/{sym}_toxicity_features_v2a_{mon}.parquet"
    try:
        pq.ParquetFile(v2a).metadata.num_rows
    except Exception:
        continue
    for kind in ("trades","book"):
        raw = f"data/raw/{sym}_{kind}_{mon}.parquet"
        if os.path.exists(raw):
            sz = os.path.getsize(raw); freed += sz
            if apply_: os.remove(raw)
            print(f"{'DEL' if apply_ else 'WOULD DEL'} {sym} {kind} {mon}: {sz/1e9:.1f} GB")
print(f"{'osvobozhdeno' if apply_ else 'can free'}: {freed/1e9:.1f} GB")
