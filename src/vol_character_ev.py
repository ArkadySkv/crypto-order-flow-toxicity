#!/usr/bin/env python3
"""EV check: does monthly toxic share track vol LEVEL or vol CHARACTER?

Two predictors per month (v1 parquets, canonical pool, no 2023-05):
  (a) LEVEL: monthly realized vol = std of per-trade mid returns
      (bps), annualized nowhere - raw std is the comparable unit;
  (b) CHARACTER: share of days with a trend reversal, where a day
      is 'reversal' if sign(cum return 00:00-12:00) !=
      sign(cum return 12:00-24:00) and both |returns| exceed a
      noise floor (10th pct of daily |return| that month).
Targets: monthly toxic share (is_toxic mean), monthly mean |adverse|
  if the column exists, else toxic share only.
Output: Spearman corr of toxic share vs (a), vs (b), partial-style
  comparison table, and a scatter dump to reports/vol_character_ev.png.

Usage: python3 src/vol_character_ev.py
"""
import glob, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

PROC = Path("data/processed")
POOL = ([f"BTCUSDT_toxicity_features_{m}.parquet"
         for m in ["2023-06","2023-07","2023-08","2023-09","2023-10",
                   "2023-11","2023-12","2024-01","2024-02","2024-03"]]
      + [f"ETHUSDT_toxicity_features_{m}.parquet"
         for m in ["2023-10","2023-11","2023-12",
                   "2024-01","2024-02","2024-03"]])

def month_stats(path):
    df = pd.read_parquet(path, columns=["transact_time","price","is_toxic"])
    v = df["transact_time"].iloc[0]
    if np.issubdtype(df["transact_time"].dtype, np.number):
        unit = "us" if v > 1e14 else ("ms" if v > 1e11 else "s")
        t = pd.to_datetime(df["transact_time"], unit=unit, utc=True)
    else:
        t = pd.to_datetime(df["transact_time"], utc=True)
    df["ret_bps"] = df["price"].pct_change() * 1e4
    df = df.dropna(subset=["ret_bps"])
    df["day"] = t.dt.date
    vol_level = df["ret_bps"].std()
    daily = df.groupby("day")["ret_bps"].sum()
    half = df.groupby(["day", t.dt.hour < 12])["ret_bps"].sum().unstack()
    if half.shape[1] == 2:
        s1, s2 = np.sign(half[True]), np.sign(half[False])
        noise = daily.abs().quantile(0.10)
        rev = ((s1 * s2 < 0) & (half.abs().min(axis=1) > noise)).mean()
    else:
        rev = np.nan
    return {"month": Path(path).stem.split("_")[-1],
            "sym": "BTC" if "BTC" in str(path) else "ETH",
            "toxic_share": df["is_toxic"].mean(),
            "vol_level": vol_level, "rev_share": rev}

rows = [month_stats(PROC / f) for f in POOL if (PROC / f).exists()]
res = pd.DataFrame(rows)
print(res.to_string(index=False))
for col in ("vol_level", "rev_share"):
    rho, p = spearmanr(res["toxic_share"], res[col], nan_policy="omit")
    print(f"Spearman(toxic_share, {col:>9}) rho={rho:+.2f}  p={p:.3f}")
res.to_csv("results/vol_character_ev.csv", index=False)

