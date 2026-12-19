#!/usr/bin/env python3
import sys
sys.path.insert(0, "src")
from toxicity_features_v2 import build_month, PROCESSED_DIR
from pathlib import Path

if len(sys.argv) < 3:
    print("usage: build_v2_month.py SYM MON"); sys.exit(2)
sym, mon = sys.argv[1], sys.argv[2]
in_path  = PROCESSED_DIR / f"{sym}_toxicity_features_{mon}.parquet"
out_path = PROCESSED_DIR / f"{sym}_toxicity_features_v2_{mon}.parquet"
try:
    ok = build_month(in_path, out_path, force=False)
    sys.exit(0 if ok else 1)
except Exception as e:
    print(f"[ERROR] {sym} {mon}: {type(e).__name__}: {e}")
    sys.exit(1)
