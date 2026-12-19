#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import duckdb
from pathlib import Path
con = duckdb.connect()
for sym, mon in [("DOGEUSDT", "2024-02"), ("DOGEUSDT", "2024-03"), ("ETHUSDT", "2023-10")]:
    a = Path(f"data/processed/{sym}_toxicity_features_{mon}.parquet")
    b = Path(f"data/processed/{sym}_toxicity_features_v2t_{mon}.parquet")
    if not (a.exists() and b.exists()):
        print(f"  [MISS] {sym} {mon}: " + ("no v1" if not a.exists() else "") + ("no v2t" if not b.exists() else ""))
        continue
    n, agree = con.execute(
        f"SELECT COUNT(*), 100.0*SUM(x.is_toxic = y.is_toxic)/COUNT(*) "
        f"FROM read_parquet('{a}') x JOIN read_parquet('{b}') y ON x.transact_time = y.transact_time"
    ).fetchone()
    print(f"  [COMPAT] {sym} {mon}: label agreement = {agree:.2f}% over {n:,} rows")
