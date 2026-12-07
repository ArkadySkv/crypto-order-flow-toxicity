#!/usr/bin/env python3
"""Monthly bookTicker backfill (futures um): download -> checksum -> convert -> coverage gate.

Contracts (#214): layer 0 = monthly zips (SHA256 via .CHECKSUM, size-only fallback reported),
layer 1 = data/raw/{SYM}_book_{YYYY-MM}.parquet, transact_time = int64 ms, row order preserved.
Idempotency: parquet + .verified marker -> skip; parquet WITHOUT marker -> loud FAIL
(DOGE 2023-05 partial-month case: rm data/raw/DOGEUSDT_book_2023-05.parquet first).

Usage:
  python3 scripts/rebuild_monthly.py                     # full cycle
  python3 scripts/rebuild_monthly.py --skip-download     # zips already fetched
  python3 scripts/rebuild_monthly.py --only DOGEUSDT:2023-05
"""
import sys, hashlib, zipfile, subprocess, argparse, calendar, duckdb
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
RAW = ROOT / "data" / "raw"
TMP = ROOT / "data" / "tmp_monthly"
ALLOWED_TYPES = {"BIGINT", "DOUBLE", "VARCHAR", "INTEGER", "FLOAT", "REAL", "HUGEINT"}
TIME_COL = "transact_time"
MS_DAY = 86_400_000

def sha256(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()

def verify_checksum(zp):
    cs = Path(str(zp) + ".CHECKSUM")
    if not cs.exists():
        return None  # no checksum published -> size-only fallback
    return sha256(zp) == cs.read_text().split()[0].strip().lower()

def unzip_csv(zp):
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / (zp.stem + ".csv")
    with zipfile.ZipFile(zp) as z:
        name = [n for n in z.namelist() if n.endswith(".csv")][0]
        with z.open(name) as src, open(out, "wb") as dst:
            for b in iter(lambda: src.read(1 << 22), b""):
                dst.write(b)
    return out

def daily_schema(con, symbol):
    cands = sorted(RAW.glob(f"{symbol}_book_*.parquet"))
    if not cands:
        return None
    rows = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{cands[-1]}')").fetchall()
    return [(n, t) for n, t, *_ in rows]

def convert(csv_path, out_path, schema, symbol, month):
    names = [n for n, _ in schema]
    types = [t for _, t in schema]
    bad = [t for t in types if t not in ALLOWED_TYPES]
    if bad:
        raise RuntimeError(f"schema types not ingestable from raw CSV: {bad}; paste daily parquet DESCRIBE to chat")
    if TIME_COL not in names:
        raise RuntimeError(f"'{TIME_COL}' missing in daily schema - contract #214 violated")
    con = duckdb.connect()
    with open(csv_path, "r", errors="replace") as f:
        first = f.readline().strip()
    if first.lower().startswith("update_id"):
        csv_cols = [c.strip() for c in first.split(",")]
        colmap = {}
        for n in names:
            if n == "transact_time" and "transaction_time" in csv_cols:
                colmap[n] = "transaction_time"
            elif n in csv_cols:
                colmap[n] = n
            else:
                raise RuntimeError(f"canonical column '{n}' missing in monthly CSV header {csv_cols}")
        sel = ", ".join(f'CAST("{colmap[n]}" AS {t}) AS "{n}"' for n, t in schema)
        read = f"read_csv('{csv_path}', header=true)"
    else:
        src = con.execute(f"DESCRIBE SELECT * FROM read_csv('{csv_path}', header=false)").fetchall()
        if len(src) != len(names):
            raise RuntimeError(f"CSV has {len(src)} columns, canonical schema has {len(names)} - order mismatch, manual review")
        sel = ", ".join(f'CAST("{c}" AS {t}) AS "{n}"' for (c, *_), (n, t) in zip(src, schema))
        read = f"read_csv('{csv_path}', header=false)"
    con.execute(f"COPY (SELECT {sel} FROM {read}) TO '{out_path}' (FORMAT PARQUET, COMPRESSION ZSTD)")
    con.close()

def coverage_gate(out_path, month, ref_rpd=None):
    con = duckdb.connect()
    y, m = map(int, month.split("-"))
    start = int(datetime(y, m, 1).timestamp() * 1000)
    last = calendar.monthrange(y, m)[1]
    end = int(datetime(y, m, last, 23, 59, 59).timestamp() * 1000)
    n, days, tmin, tmax = con.execute(
        f"SELECT count(*), count(DISTINCT CAST({TIME_COL}/{MS_DAY} AS INT)), "
        f"min({TIME_COL}), max({TIME_COL}) FROM read_parquet('{out_path}')").fetchone()
    con.close()
    exp = last
    ok_rows = n > 0
    ok_days = days >= int(0.9 * exp)
    ok_span = tmin is not None and start - MS_DAY <= tmin <= end and start - MS_DAY <= tmax <= end + MS_DAY
    rpd = n / max(days, 1)
    ok_dens = ref_rpd is None or rpd >= 0.1 * ref_rpd
    print(f"    coverage: rows={n:,}, days={days}/{exp} "
          f"{'OK' if ok_days else 'FAIL'}; span={'OK' if ok_span else 'FAIL'} ({tmin}..{tmax}); "
          f"rows/day={rpd:,.0f} (ref {ref_rpd:,.0f}) {'OK' if ok_dens else 'FAIL: sparse/truncated'}")
    return ok_rows and ok_days and ok_span and ok_dens

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--urls", default=str(ROOT / "scripts" / "monthly_bookTicker_urls.txt"))
    ap.add_argument("--skip-download", action="store_true")
    ap.add_argument("--only", default=None, help="SYMBOL:YYYY-MM")
    a = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    jobs = []
    for line in Path(a.urls).read_text().splitlines():
        line = line.strip()
        if not line.startswith("https") or not line.endswith(".zip"):
            continue
        mm = re.search(r"/([A-Z0-9]+)/[A-Z0-9]+-bookTicker-(\d{4}-\d{2})\.zip$", line)
        if mm and (a.only is None or a.only == f"{mm.group(1)}:{mm.group(2)}"):
            jobs.append((mm.group(1), mm.group(2), line))
    fails = 0
    for sym, month, url in jobs:
        out = RAW / f"{sym}_book_{month}.parquet"
        marker = Path(str(out) + ".verified")
        print(f"--- {sym} {month} ---")
        if out.exists() and marker.exists():
            print("    [skip] verified"); continue
        if out.exists():
            print(f"    [FAIL] parquet exists WITHOUT marker -> partial month. Fix: rm {out}"); fails += 1; continue
        if not a.skip_download:
            subprocess.run(["wget", "-qc", url], cwd=str(RAW), check=True)
            subprocess.run(["wget", "-qc", url + ".CHECKSUM"], cwd=str(RAW), check=False)
        zp = RAW / url.split("/")[-1]
        if not zp.exists():
            print("    [FAIL] zip missing"); fails += 1; continue
        ck = verify_checksum(zp)
        print(f"    checksum: {'OK' if ck else ('SIZE-ONLY (no .CHECKSUM)' if ck is None else 'FAIL')}")
        if ck is False:
            print("    [FAIL] checksum mismatch"); fails += 1; continue
        csvp = unzip_csv(zp)
        con = duckdb.connect()
        schema = daily_schema(con, sym)
        ref_rpd = None
        cands = sorted(RAW.glob(f"{sym}_book_*.parquet"))
        if cands:
            n_ref, d_ref = con.execute(
                f"SELECT count(*), count(DISTINCT CAST({TIME_COL}/{MS_DAY} AS INT)) FROM read_parquet('{cands[-1]}')").fetchone()
            ref_rpd = n_ref / max(d_ref, 1)
        con.close()
        if not schema:
            print(f"    [FAIL] no existing daily parquet for {sym} -> cannot inherit canonical schema"); fails += 1; continue
        try:
            convert(csvp, out, schema, sym, month)
        except Exception as e:
            print(f"    [FAIL] convert: {e}"); out.unlink(missing_ok=True); fails += 1; continue
        if coverage_gate(out, month, ref_rpd):
            marker.write_text(f"verified {datetime.utcnow().isoformat()}Z\n")
            csvp.unlink(missing_ok=True)
            print("    [OK] verified")
        else:
            out.rename(out.with_suffix(".parquet.failed"))
            print("    [FAIL] coverage gate - parquet parked as .failed"); fails += 1
    print(f"\n[done] jobs={len(jobs)} fails={fails}")
    sys.exit(1 if fails else 0)

import re
main()
