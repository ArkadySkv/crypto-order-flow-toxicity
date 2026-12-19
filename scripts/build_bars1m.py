#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import argparse, json, sys, time
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
BARS = ROOT / "data" / "bars1m"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "DOGEUSDT"]
OOS_MONTHS = [f"{y}-{m:02d}" for y, r in [(2024, range(4, 13)), (2025, range(1, 13)), (2026, range(1, 12))]
              for m in r]
COLS = ["transact_time", "price", "quantity", "is_buyer_maker"]

_REF_P = BARS / "ETHUSDT_2023-10_1m.parquet"
REF_DTYPES = {c: t for c, t in pd.read_parquet(_REF_P).dtypes.items()}
_V2A = Path("data/processed/DOGEUSDT_toxicity_features_v2a_2023-10.parquet")
try:
    _q_dt = pq.read_schema(_V2A).field("quantity").type
    QTY_INPUT_DTYPE = "float32" if "float" in str(_q_dt) and "32" in str(_q_dt) else "float64"
except Exception:
    QTY_INPUT_DTYPE = None

def fail(msg):
    print(f"[BARS] FATAL: {msg}"); sys.exit(1)

def build_one(sym, mon):
    p = RAW / f"{sym}_trades_{mon}.parquet"
    if not p.exists():
        return None, "net syryh trade(s)"
    df = pd.read_parquet(p, columns=COLS)
    if QTY_INPUT_DTYPE is not None:
        df["quantity"] = df["quantity"].astype(QTY_INPUT_DTYPE)
    if df.empty:
        return None, "pustoy file(s)"
    df["ts"] = pd.to_datetime(df["transact_time"], unit="ms").dt.floor("1min")
    g = df.groupby("ts")
    bars = pd.DataFrame({
        "open":   g["price"].first(),
        "high":   g["price"].max(),
        "low":    g["price"].min(),
        "close":  g["price"].last(),
        "volume": g["quantity"].sum(),
        "nticks": g["price"].size(),
    }).reset_index()
    bars = bars.astype({c: t for c, t in REF_DTYPES.items() if c in bars.columns})
    lo, hi = bars["ts"].iloc[0], bars["ts"].iloc[-1]
    days = (hi - lo).total_seconds() / 86400.0
    return (bars, lo, hi, days, len(df)), None

def save(bars, sym, mon):
    BARS.mkdir(parents=True, exist_ok=True)
    bars.to_parquet(BARS / f"{sym}_{mon}_1m.parquet", index=False)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if not (a.validate or a.build or a.dry):
        fail("usage: --validate | --build [--dry]")

    if a.validate:
        sym, mon = "ETHUSDT", "2023-10"
        print(f"[BARS] VALIDATE: peresborka {sym} {mon} iz syryh trade(s) vs suschestvuyuschiy kesh")
        got, why = build_one(sym, mon)
        if why: fail(f"validate: {why}")
        bars, lo, hi, days, nrows = got
        ref_p = BARS / f"{sym}_{mon}_1m.parquet"
        if not ref_p.exists():
            fail(f"validate: no reference {ref_p}")
        ref = pd.read_parquet(ref_p)
        try:
            pd.testing.assert_frame_equal(bars, ref, check_exact=True)
            print(f"[BARS] VALIDATE PASS: {len(bars):,} bars, byte-exact "
                  f"(trades rows={nrows:,}, span {lo}..{hi}, ~{days:.2f}d)")
        except AssertionError as e:
            print("[BARS] VALIDATE FAIL — mismatch:")
            print(str(e)[:2000])
            fail("bars iz syryh trade(s) did NOT match cache — stop, investigate before build")

    if a.dry or a.build:
        plan, manifest = [], []
        for sym in SYMBOLS:
            for mon in OOS_MONTHS:
                out = BARS / f"{sym}_{mon}_1m.parquet"
                src = RAW / f"{sym}_trades_{mon}.parquet"
                plan.append((sym, mon, out.exists(), src.exists()))
        print(f"[BARS] plan: {len(plan)} cells | already built: "
              f"{sum(1 for _,_,o,_ in plan if o)} | no source: {sum(1 for _,_,_,s in plan if not s)}")
        if a.dry:
            for sym, mon, has, src in plan:
                if not has:
                    print(f"  TODO {sym} {mon} {'(no source!)' if not src else ''}")
            return
        t0 = time.time()
        done = skip = miss = 0
        for sym, mon, has, src in plan:
            if has:
                skip += 1; continue
            if not src:
                miss += 1; manifest.append({"sym": sym, "mon": mon, "status": "MISSING_RAW"}); continue
            got, why = build_one(sym, mon)
            if why:
                miss += 1; manifest.append({"sym": sym, "mon": mon, "status": why}); continue
            bars, lo, hi, days, nrows = got
            save(bars, sym, mon)
            done += 1
            print(f"  [OK] {sym} {mon}: {len(bars):,} bars, ~{days:.2f}d, src={nrows:,} rows "
                  f"({time.time()-t0:.0f}s cum)")
            manifest.append({"sym": sym, "mon": mon, "status": "OK", "bars": len(bars),
                             "days": round(days, 2)})
        (BARS / "ingest_manifest.json").write_text(json.dumps(manifest, indent=2))
        print(f"[BARS] SUMMARY: built {done}, skipped {skip}, issues {miss} "
              f"(sm. {BARS/'ingest_manifest.json'})")

if __name__ == "__main__":
    main()
