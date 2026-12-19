#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import concurrent.futures as ex, datetime, hashlib, io, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path
import pandas as pd

try:
    import pyarrow  # noqa: F401
except ImportError:
    sys.exit("FATAL: pyarrow not in this interpreter — run inside virtenv (source <venv>/bin/activate)")

SYM, BASE = "BTCUSDT", "https://data.binance.vision/data/futures/um/monthly/aggTrades"
OUT_ZIP = Path("data/raw/aggTrades")/SYM; OUT_ZIP.mkdir(parents=True, exist_ok=True)
OUT_RAW = Path("data/raw")
MONTHS = [f"{y}-{m:02d}" for y,r in [(2024,range(6,13)),(2025,range(1,13)),(2026,range(1,12))] for m in r]
WORKERS = 5
COLS = ["agg_trade_id","price","quantity","first_trade_id","last_trade_id","transact_time","is_buyer_maker"]

def log(m): print(f"[{datetime.datetime.now():%H:%M:%S}] {m}", flush=True)

def remote_size(url):
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=30) as r: return int(r.headers["Content-Length"])

def remote_sha(url):
    with urllib.request.urlopen(url, timeout=30) as r: return r.read().decode().split()[0]

def one_month(m):
    zp = OUT_ZIP/f"{SYM}-aggTrades-{m}.zip"
    out = OUT_RAW/f"{SYM}_trades_{m}.parquet"
    if out.exists(): return f"{m}: parquet exists, skip"
    url = f"{BASE}/{SYM}/{SYM}-aggTrades-{m}.zip"
    if not zp.exists():
        want_size, want_sha = remote_size(url), remote_sha(url + ".CHECKSUM")
        log(f"{m}: downloading ({want_size/1e9:.2f} GB)")
        part = zp.with_suffix(".zip.part")
        ok = False
        for attempt in range(1, 6):
            try:
                have = part.stat().st_size if part.exists() else 0
                if have >= want_size:
                    part.unlink(missing_ok=True); have = 0
                headers = {"Range": f"bytes={have}-"} if have else {}
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                    resumed = (r.status == 206) if have else False
                    dl_deadline = time.time() + 900
                    with open(part, "ab" if resumed else "wb") as fh:
                        while True:
                            chunk = r.read(1 << 20)
                            if not chunk:
                                break
                            fh.write(chunk)
                            if time.time() > dl_deadline:
                                raise TimeoutError("download deadline 900s exceeded")
                if part.stat().st_size != want_size:
                    raise ValueError(f"byte-count {part.stat().st_size} != {want_size}")
                hh = hashlib.sha256()
                with open(part, "rb") as fh:
                    for blk in iter(lambda: fh.read(1 << 20), b""):
                        hh.update(blk)
                if hh.hexdigest() != want_sha:
                    raise ValueError("sha256 mismatch")
                part.rename(zp)
                ok = True
                break
            except Exception as e:
                log(f"{m}: attempt {attempt}/5: {type(e).__name__}: {e}")
                if attempt < 5:
                    time.sleep(20 * attempt)
        if not ok:
            return f"{m}: FATAL download failed after 5 attempts"
    with zipfile.ZipFile(zp) as f:
        name = f.namelist()[0]
        with f.open(name) as fh:
            head = fh.readline().decode().lower()
            fh.seek(0)
            skip = 1 if head.startswith("agg_trade_id") else 0
            df = pd.read_csv(fh, skiprows=skip, names=COLS,
                             dtype={"price":"float64","quantity":"float64",
                                    "transact_time":"int64","is_buyer_maker":"string"})
    df["is_buyer_maker"] = df["is_buyer_maker"].str.lower().eq("true")
    df.to_parquet(out, index=False)
    return f"{m}: {len(df):,} rows -> {out.name}"

def main():
    ok, bad = 0, []
    with ex.ThreadPoolExecutor(WORKERS) as pool:
        futs = {pool.submit(one_month, m): m for m in MONTHS}
        for fut in ex.as_completed(futs):
            try:
                msg = fut.result(); ok += (not msg.startswith("FATAL"))
                if "FATAL" in msg: bad.append(msg)
                log(msg)
            except Exception as e:
                bad.append(f"{futs[fut]}: EXC {type(e).__name__}: {e}"); log(f"{futs[fut]}: EXC {type(e).__name__}: {e}")
    log(f"== DONE: ok={ok}/{len(MONTHS)}, failed={bad or 'none'} ==")
    if bad: sys.exit(1)

if __name__ == "__main__":
    main()
