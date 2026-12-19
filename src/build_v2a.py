#!/usr/bin/env python3
"""build_v2a (2026-12-04): reconstruction of the unpersisted v2a producer.
Formula: 1-day rolling quantiles of aggressor-signed adverse move (bps).
Validated against BTC 2023-12 ground truth: p90 corr .986 / medabs .91,
p99 corr .993 / medabs 2.76 — recorded as validated approximation
(decisions 156); exact-interpolation refinement on E3 backlog.
Usage: python3 src/build_v2a.py SYMBOL 2023-11,2023-12,2024-01"""
import gc, sys
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq
from pathlib import Path

PROCESSED = Path("data/processed")
REF_COLS = pq.read_schema(PROCESSED / "BTCUSDT_toxicity_features_v2a_2023-12.parquet").names

def build(symbol, month, force=False):
    out = PROCESSED / f"{symbol}_toxicity_features_v2a_{month}.parquet"
    if out.exists() and not force:
        print(f"  {out.name}: ok (existing)"); return True
    df = pq.read_table(PROCESSED / f"{symbol}_toxicity_features_v2_{month}.parquet").to_pandas()
    adv = (((df.future_mid - df.book_mid) / df.book_mid * 1e4).to_numpy()
           * np.where(df.is_buyer_maker.to_numpy(), -1.0, 1.0))
    s = pd.Series(adv, index=pd.to_datetime(df.transact_time, unit="ms").to_numpy()).sort_index()
    for q, name in ((0.90, "adverse_sev_p90_1d"), (0.99, "adverse_sev_p99_1d")):
        df[name] = s.rolling("1D").quantile(q).shift(1).to_numpy()   # point-in-time safe
    df = df[REF_COLS]
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False), out, compression="snappy")
    print(f"  [SUCCESS] {out.name}: {len(df):,} rows x {len(df.columns)} cols")
    del df; gc.collect(); return True

if __name__ == "__main__":
    sym = sys.argv[1] if len(sys.argv) > 1 else "DOGEUSDT"
    for m in (sys.argv[2].split(",") if len(sys.argv) > 2 else ["2024-01"]):
        build(sym, m)
