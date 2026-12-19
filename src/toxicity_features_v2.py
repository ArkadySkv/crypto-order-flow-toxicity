
"""Rolling-window (v2) features: multi-horizon OFI, flow volume, toxicity lags.

Input : data/processed/{SYMBOL}_toxicity_features_{YYYY-MM}.parquet (v1 output)
Output: data/processed/{SYMBOL}_toxicity_features_v2_{YYYY-MM}.parquet

Design:
  - all rolling features are computed on a 1-second grid with windows
    EXCLUDING the current second (shift(1)), then attached to trades by
    their second -> no look-ahead within the second, no same-second leakage;
  - seconds without trades are filled with 0 flow (grid is dense);
  - output preserves all v1 columns and appends 10 v2 features.

Usage:
    python3 src/toxicity_features_v2.py            # BTCUSDT
    python3 src/toxicity_features_v2.py ETHUSDT
    python3 src/toxicity_features_v2.py --force    # rebuild existing outputs
"""
import sys
import gc
import warnings

warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

REQUIRED = ["transact_time", "is_toxic", "ofi", "vpin_approx", "book_mid"]
FEAT_COLS = ["ofi_10s", "ofi_60s", "ofi_300s", "volume_60s", "trade_rate_60s",
             "vpin_smooth", "toxic_lag1", "toxic_lag10", "vol_100", "ret_5s"]
MONTHS = ["2023-%02d" % m for m in range(6, 13)] + ["2024-%02d" % m for m in range(1, 4)]


def _rsum(series, window):
    """Rolling sum over [s-window, s-1] (current second excluded)."""
    return series.shift(1).rolling(window, min_periods=1).sum()


def build_month(in_path, out_path, force=False):
    in_path, out_path = Path(in_path), Path(out_path)
    if out_path.exists() and not force:
        print(f"  {out_path.name}: ok (existing; use --force to rebuild)")
        return True
    if not in_path.exists():
        print(f"  [ERROR] input not found: {in_path}")
        return False

    print(f"  [1/5] reading {in_path.name} ...")
    df = pq.read_table(in_path).to_pandas()
    print(f"    {len(df):,} rows; columns: {list(df.columns)}")
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"input missing required columns: {missing}")
    has_qty = "quantity" in df.columns
    if not has_qty:
        print("    WARNING: no 'quantity' column -> volume_60s = trade count")

    df["sec"] = (df["transact_time"] // 1000).astype("int64")

    print("  [2/5] per-second aggregation ...")
    g = df.groupby("sec", sort=True)
    per_sec = pd.DataFrame({
        "ofi_sec": g["ofi"].sum(),
        "n_sec": g.size(),
        "tox_sec": g["is_toxic"].sum(),
        "mid_sec": g["book_mid"].last(),
        "vpin_sec": g["vpin_approx"].mean(),
    })
    if has_qty:
        per_sec["vol_sec"] = g["quantity"].sum()
    del g

    s0, s1 = int(per_sec.index.min()), int(per_sec.index.max())
    full_idx = pd.Index(np.arange(s0, s1 + 1, dtype=np.int64), name="sec")
    per_sec = per_sec.reindex(full_idx)
    per_sec[["ofi_sec", "n_sec", "tox_sec"]] = \
        per_sec[["ofi_sec", "n_sec", "tox_sec"]].fillna(0)
    coverage = (per_sec["n_sec"] > 0).mean() * 100
    print(f"    grid: {len(per_sec):,} seconds, coverage {coverage:.1f}%")

    print("  [3/5] rolling features (windows exclude the current second) ...")
    n_sec = per_sec["n_sec"]
    ofi_sec = per_sec["ofi_sec"]
    has_vpin = per_sec["vpin_sec"].notna().astype(float)
    vw = (per_sec["vpin_sec"].fillna(0.0) * n_sec)

    feats = pd.DataFrame(index=full_idx)
    feats["ofi_10s"] = _rsum(ofi_sec, 10)
    feats["ofi_60s"] = _rsum(ofi_sec, 60)
    feats["ofi_300s"] = _rsum(ofi_sec, 300)
    if has_qty:
        feats["volume_60s"] = _rsum(per_sec["vol_sec"], 60)
    else:
        feats["volume_60s"] = _rsum(n_sec, 60)
    feats["trade_rate_60s"] = n_sec.shift(1).rolling(60, min_periods=1).sum() / 60.0

    tox_rate = (per_sec["tox_sec"] / n_sec.replace(0, np.nan)).fillna(0.0)
    feats["toxic_lag1"] = tox_rate.shift(1)
    feats["toxic_lag10"] = tox_rate.shift(1).rolling(10, min_periods=1).mean()

    denom = _rsum(n_sec * has_vpin, 60)
    feats["vpin_smooth"] = _rsum(vw, 60) / np.maximum(denom, 1.0)

    mid = per_sec["mid_sec"].ffill()
    ret_1s = mid.pct_change().replace([np.inf, -np.inf], np.nan)
    feats["ret_5s"] = (mid - mid.shift(5)) / mid.shift(5)
    feats["vol_100"] = ret_1s.rolling(100, min_periods=10).std()

    print("  [4/5] merging back to trades ...")
    sec_vals = df["sec"].to_numpy()
    for c in feats.columns:
        df[c] = feats[c].reindex(sec_vals).to_numpy()
    del feats, per_sec
    gc.collect()
    for c in df.columns:
        if str(df[c].dtype) == "float64":
            df[c] = df[c].astype("float32")

    print("  [5/5] diagnostics + writing ...")
    y = df["is_toxic"]
    for c in FEAT_COLS:
        nan_pct = df[c].isna().mean() * 100
        corr = df[c].corr(y)
        print(f"    {c:16s} NaN: {nan_pct:5.2f}%  corr(is_toxic): {corr:+.4f}")
    pq.write_table(pa.Table.from_pandas(df, preserve_index=False),
                   out_path, compression="snappy")
    print(f"  [SUCCESS] {out_path.name}: {len(df):,} rows")
    del df
    gc.collect()
    return True


def main():
    args = [a for a in sys.argv[1:] if a != "--force"]
    force = "--force" in sys.argv[1:]
    symbol = args[0] if args else "BTCUSDT"
    print(f"=== Rolling-window (v2) features: {symbol}, months {MONTHS} ===")
    ok = True
    for month in MONTHS:
        print(f"processing {month} ...")
        in_path = PROCESSED_DIR / f"{symbol}_toxicity_features_{month}.parquet"
        out_path = PROCESSED_DIR / f"{symbol}_toxicity_features_v2_{month}.parquet"
        try:
            ok &= build_month(in_path, out_path, force=force)
        except Exception as e:
            ok = False
            print(f"  [ERROR] {month}: {type(e).__name__}: {e}")
    print("All months processed." if ok else "Finished WITH ERRORS.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
