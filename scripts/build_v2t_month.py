#!/usr/bin/env python3
import sys
sys.path.insert(0, "src")
from toxicity_features_v2 import build_month, PROCESSED_DIR
from pathlib import Path

if len(sys.argv) < 3:
    print("usage: build_v2t_month.py SYM MON"); sys.exit(2)
sym, mon = sys.argv[1], sys.argv[2]
in_path  = PROCESSED_DIR / f"{sym}_toxicity_features_v2t_{mon}.parquet"
out_path = PROCESSED_DIR / f"{sym}_toxicity_features_v2t_v2_{mon}.parquet"
try:
    ok = build_month(in_path, out_path, force=False)
    sys.exit(0 if ok else 1)
except Exception as e:
    print(f"[ERROR] {sym} {mon}: {type(e).__name__}: {e}")
    if "book_mid" in str(e) or "queue_imbalance" in str(e) or "microprice" in str(e):
        print("[HINT] modul v2 trebuet book-column(s). see docs/METHODOLOGY for the required schema")
        print("       sed -n '1,120p' src/toxicity_features_v2.py")
    sys.exit(1)
