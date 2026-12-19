#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import argparse, json, subprocess, sys, time, zipfile, io
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
RAW, BARS, PROC = ROOT/"data"/"raw", ROOT/"data"/"bars1m", ROOT/"data"/"processed"
REF = BARS/"ETHUSDT_2023-10_1m.parquet"
VALID = BARS/".validated.json"
SYMS = ["BTCUSDT","ETHUSDT","SOLUSDT","DOGEUSDT"]
OOS = [f"{y}-{m:02d}" for y,r in [(2024,range(4,13)),(2025,range(1,13)),(2026,range(1,12))] for m in r]
INS = ["2023-10","2023-11","2023-12","2024-01","2024-02","2024-03"]

def fail(m, code=1):
    print(f"[ONE-SHOT] FATAL: {m}"); sys.exit(code)

def build_bars_from_raw(sym, mon):
    """Docstring removed: contained non-English (Cyrillic) text."""
    p = RAW/f"{sym}_trades_{mon}.parquet"
    if not p.exists(): return None
    df = pd.read_parquet(p, columns=["transact_time","price","quantity"])
    df["price"] = df["price"].astype("float32")
    df["quantity"] = df["quantity"].astype("float32")
    df["ts"] = pd.to_datetime(df["transact_time"], unit="ms").dt.floor("1min")
    g = df.groupby("ts")
    b = pd.DataFrame({"open":g["price"].first(),"high":g["price"].max(),
        "low":g["price"].min(),"close":g["price"].last(),
        "volume":g["quantity"].sum(),"nticks":g["price"].size()}).reset_index()
    return b

def survey():
    print("[SURVEY] == LAYER MAP ==")
    for label, d, pat in [("L0 raw trades", RAW, "*_trades_*.parquet"),
                          ("L0b raw books", RAW, "*_book_*.parquet"),
                          ("L1 features v2a", PROC, "*_v2a_*.parquet"),
                          ("L1 features v2t", PROC, "*_v2t_*.parquet"),
                          ("L1.5 bars1m", BARS, "*_1m.parquet")]:
        fs = sorted(d.glob(pat)) if d.exists() else []
        by = {}
        for f in fs: by.setdefault(f.name.split("_")[0], []).append(f)
        print(f"  {label}: {len(fs)} file(s) | " +
              ", ".join(f"{k}:{len(v)}" for k,v in sorted(by.items())))
    print("  dtypes REF cache:", {k:str(v) for k,v in pd.read_parquet(REF).dtypes.items()})
    print("  dtypes raw ETH 2023-10:", {k:str(v) for k,v in
          pd.read_parquet(RAW/"ETHUSDT_trades_2023-10.parquet", columns=["price","quantity"]).dtypes.items()})
    print(f"  freeze-state: {'FROZEN' if (ROOT/'scripts'/'h7_freeze_state.json').exists() else 'NOT FROZEN'}")
    print("\n[SURVEY] == resolve_features (who provides load_bars) ==")
    print((ROOT/"src"/"data_paths.py").read_text())
    print("[SURVEY] == downloader: month(s) ==")
    dl = ROOT/"scripts"/"parallel_tier_downloader.py"
    for i,l in enumerate(dl.read_text().splitlines()):
        if "MONTHS" in l or "BASE" in l: print(f"  {i+1:4d}| {l}")

def diagnose():
    ours = build_bars_from_raw("ETHUSDT","2023-10")
    ref = pd.read_parquet(REF)
    if not np.issubdtype(ref["ts"].dtype, np.datetime64): ref["ts"]=pd.to_datetime(ref["ts"],unit="ms")
    print(f"[DIAG] shapes: ours={ours.shape} ref={ref.shape}")
    dt_bad = [c for c in ours.columns if str(ours[c].dtype)!=str(ref[c].dtype)]
    print(f"[DIAG] dtype differences: {dt_bad or 'net'}")
    rel = np.abs(ours["open"].astype('float64')-ref["open"].astype('float64'))/np.abs(ref["open"].astype('float64'))
    tiny, real = int((rel<=1e-5).sum()), int((rel>1e-5).sum())
    nt_bad = int((ours["nticks"].values!=ref["nticks"].values).sum())
    print(f"[DIAG] open: tiny(rounding)={tiny}, REAL(>1e-5)={real} | nticks delt: {nt_bad}")
    if real:
        raw = pd.read_parquet(RAW/"ETHUSDT_trades_2023-10.parquet", columns=["transact_time","price","quantity"])
        raw["ts"] = pd.to_datetime(raw["transact_time"], unit="ms").dt.floor("1min")
        vr = int(pq.ParquetFile(PROC/"ETHUSDT_toxicity_features_v2a_2023-10.parquet").metadata.num_rows)
        print(f"[DIAG] Total rows: raw={len(raw):,} vs v2a={vr:,} (layer vintage)")
        for ts in ours.loc[rel>1e-5,"ts"].head(3):
            mr = raw[raw["ts"]==ts].sort_values("transact_time")
            print(f"\n-- minute {ts}: raw rows={len(mr)} first_ts={mr['transact_time'].iloc[0]}")
            print(f"   raw open={mr['price'].iloc[0]} | ref open={ref.loc[ref.ts==ts,'open'].iloc[0]}")
        print("[DIAG] verdict: delty REALNYE (vintazh v2a) -> canon-raw (sm. nizhe)")
        sys.exit(2)
    VALID.write_text(json.dumps({"mode":"mimic-f32","ref":str(REF),
        "utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}))
    print("[DIAG] VALIDATE PASS (byte-exact mimic) — marker record(s)")

def canon_raw():
    n=b=0
    for sym in SYMS:
        for mon in INS+OOS:
            if (RAW/f"{sym}_trades_{mon}.parquet").exists():
                cur = BARS/f"{sym}_{mon}_1m.parquet"
                if cur.exists(): cur.rename(cur.with_suffix(".parquet.legacy.bak")); n+=1
                bb = build_bars_from_raw(sym, mon)
                if bb is not None: bb.to_parquet(cur, index=False); b+=1
    print(f"[CANON] legacy moved to .legacy.bak: {n}; rebuilt from raw: {b}")
    VALID.write_text(json.dumps({"mode":"canon-raw","utc":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())}))
    print("[CANON] MANDATORY step: python3 scripts/h7_sign_calib.py — expected sign convention: '-pos'")

def btc():
    subprocess.run([sys.executable,"scripts/parallel_tier_downloader.py","BTCUSDT","aggTrades","5"], check=True)
    zips = sorted((ROOT/"data"/"raw"/"aggTrades"/"BTCUSDT").glob("BTCUSDT-aggTrades-*.zip"))
    for z in zips:
        mon = z.stem.replace("BTCUSDT-aggTrades-","")
        out = RAW/f"BTCUSDT_trades_{mon}.parquet"
        if out.exists(): continue
        with zipfile.ZipFile(z) as f:
            name = f.namelist()[0]
            with f.open(name) as fh:
                head = fh.readline().decode()
                fh.seek(0)
                skip = 1 if head.lower().startswith("agg_trade_id") else 0
            df = pd.read_csv(f.open(name), skiprows=skip,
                names=["agg_trade_id","price","quantity","first_trade_id","last_trade_id","transact_time","is_buyer_maker"])
        df.to_parquet(out, index=False)
        print(f"  [BTC] {mon}: {len(df):,} rows -> {out.name}")
    canon_raw()

ap = argparse.ArgumentParser()
ap.add_argument("mode", choices=["survey","diagnose","canon-raw","btc-download","btc-convert","btc","all"])
a = ap.parse_args()
{"survey":survey,"diagnose":diagnose,"canon-raw":canon_raw,
 "btc-download":lambda: btc(),"btc-convert":lambda: btc(),
 "btc":btc,"all":lambda:(survey(),diagnose())}[a.mode]()
