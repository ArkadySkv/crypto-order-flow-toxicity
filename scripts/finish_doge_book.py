#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import argparse, hashlib, subprocess, sys, traceback, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW, TMP, TMPM = ROOT/"data"/"raw", ROOT/"data"/"tmp", ROOT/"data"/"tmp_monthly"
LOGF = ROOT/"logs"/"finish_doge_book.log"
SYM, BASE = "DOGEUSDT", "https://data.binance.vision/data/futures/um/monthly/bookTicker"
MONTHS = [f"2023-{m:02d}" for m in range(5, 13)] + [f"2024-{m:02d}" for m in range(1, 5)]

KNOWN_PARTIAL_FIRST_DAY = {"2023-05": "2023-05-16"}
KNOWN_PARTIAL_LAST_CAP  = {"2024-04": "2024-04-01 07:00:00"}   # cut at 06:46:50 UTC (~6.8h), by design (#660)

import duckdb, pandas as pd, pyarrow.parquet as pq

def log(msg):
    line = f"[FIN-BOOK] {msg}"
    print(line, flush=True)
    LOGF.parent.mkdir(exist_ok=True)
    with open(LOGF, "a") as f: f.write(line + "\n")

def fail(msg):
    log("FATAL: " + msg)
    sys.exit(1)

def ms(ts):  # pd.Timestamp -> epoch ms
    return int(ts.value // 10**6)

def time_col(names):
    for c in ("transact_time", "event_time", "timestamp", "ts"):
        if c in names: return c
    for c in names:
        if "time" in c.lower(): return c
    fail(f"time column not found in schema: {names}")

def read_span(p):
    names = pq.read_schema(str(p)).names
    t = time_col(names)
    n, lo, hi = duckdb.execute(
        f'SELECT count(*), min({t}), max({t}) FROM read_parquet(?)', [str(p)]
    ).fetchone()
    if n == 0 or lo is None: fail(f"empty parquet: {p}")
    return int(n), int(lo), int(hi), names

def span_ok(m, lo_ms, hi_ms, n):
    """Docstring removed: contained non-English (Cyrillic) text."""
    start = pd.Timestamp(m + "-01", tz="UTC")
    end = start + pd.offsets.MonthEnd(0)
    nxt = start + pd.offsets.MonthBegin(1)
    lo_exp = pd.Timestamp(KNOWN_PARTIAL_FIRST_DAY.get(m, m + "-01"), tz="UTC")
    ok_lo = ms(lo_exp) - 86_400_000 <= lo_ms <= ms(lo_exp) + 86_400_000
    if m in KNOWN_PARTIAL_LAST_CAP:
        cap = pd.Timestamp(KNOWN_PARTIAL_LAST_CAP[m], tz="UTC")
        ok_hi = lo_ms <= hi_ms <= ms(cap)
    else:
        ok_hi = ms(nxt) - 2 * 86_400_000 <= hi_ms <= ms(nxt) + 86_400_000
    days = (hi_ms - lo_ms) / 86_400_000
    tag = ("PARTIAL-by-design"
           if m in KNOWN_PARTIAL_FIRST_DAY or m in KNOWN_PARTIAL_LAST_CAP
           else "full")
    ok = ok_lo and ok_hi and n > 0
    return ok, (f"rows={n:,} span=[{pd.to_datetime(lo_ms, unit='ms', utc=True)} .. "
                f"{pd.to_datetime(hi_ms, unit='ms', utc=True)}] ~{days:.2f}d tag={tag}"
                + ("" if ok else "  <-- SPAN GATE FAILED"))

def remote_checksum(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.read().decode().split()[0]
    except Exception:
        return None

def remote_size(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            cl = r.headers.get("Content-Length")
            if cl: return int(cl)
    except Exception: pass
    try:
        req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            cr = r.headers.get("Content-Range", "")
            return int(cr.rsplit("/", 1)[-1]) if "/" in cr else None
    except Exception:
        return None

def sha256_of(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 2**20), b""):
            h.update(chunk)
    return h.hexdigest()

def archive_ok(zip_path):
    r = subprocess.run(["unzip", "-t", str(zip_path)], capture_output=True)
    return r.returncode == 0

def extract_csv(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        members = [i for i in z.namelist() if i.endswith(".csv")]
        if len(members) != 1:
            fail(f"expected exactly 1 csv in {zip_path}, got {members}")
        TMPM.mkdir(exist_ok=True)
        z.extract(members[0], TMPM)
        return TMPM / members[0]

def convert_csv_to_book(csv_path, out_parquet):
    sys.path.insert(0, str(ROOT / "src"))
    from data_loader import convert_csv_to_parquet
    convert_csv_to_parquet(str(csv_path), str(out_parquet), "book")

def mark_verified(p):
    Path(str(p) + ".verified").touch()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--download-missing", action="store_true")
    ap.add_argument("--keep-csv", action="store_true")
    args = ap.parse_args()

    ref_schema = None
    for m in MONTHS:
        p = RAW / f"{SYM}_book_{m}.parquet"
        if p.exists():
            if (Path(str(p) + ".verified")).exists():
                ref_schema = set(pq.read_schema(str(p)).names); break
            if ref_schema is None:
                ref_schema = set(pq.read_schema(str(p)).names)
    if ref_schema is None:
        fail("net ni odnogo DOGEUSDT_book_*.parquet — ne s chem sveryat schema")

    log(f"reference schema: {sorted(ref_schema)}")

    log("== STAGE A: inventory 2023-05..2024-04 ==")
    need_download, resolvable = [], []
    for m in MONTHS:
        book  = RAW / f"{SYM}_book_{m}.parquet"
        tick  = RAW / f"{SYM}_bookTicker_{m}.parquet"
        zips  = [z for z in (TMP / f"{SYM}-bookTicker-{m}.zip", RAW / f"{SYM}-bookTicker-{m}.zip") if z.exists()]
        state = ("DONE" if book.exists() else
                 "ZIP-LOCAL" if zips else
                 "LEGACY-PARQUET" if tick.exists() else
                 "MISSING")
        log(f"  {m}: book={book.exists()} bookTicker={tick.exists()} "
            f"zip={[str(z.parent.name) for z in zips]} -> {state}")
        if not book.exists():
            (resolvable if (zips or tick.exists()) else need_download).append(m)

    log("== ETAP B: checksum-gate lokalnyh zipov ==")
    verified_zips = {}
    for m in resolvable:
        z = TMP / f"{SYM}-bookTicker-{m}.zip"
        if not z.exists():
            z = RAW / f"{SYM}-bookTicker-{m}.zip"
        if not z.exists():
            continue
        url = f"{BASE}/{SYM}/{SYM}-bookTicker-{m}.zip"
        want_size, want_sha = remote_size(url), remote_checksum(url + ".CHECKSUM")
        have_size = z.stat().st_size
        if want_size is None:
            fail(f"{m}: ne udalos poluchit Content-Length — gate nevozmozhen, STOP")
        if have_size != want_size:
            log(f"  {m}: INCOMPLETE {have_size}/{want_size} bytes — sha256 NOT computed")
            if args.download_missing:
                log(f"  {m}: aria2c resume ...")
                subprocess.run(["aria2c", "-c", "-s", "16", "-x", "16", "-k", "1M",
                                "-d", str(z.parent), url])
                have_size = z.stat().st_size
        if have_size == want_size:
            if want_sha is None:
                fail(f"{m}: CHECKSUM file(s) nedostupen — ne prinimaem na slovo")
            have_sha = sha256_of(z)
            ok = have_sha == want_sha
            log(f"  {m}: sha256 {'VERIFIED' if ok else 'MISMATCH'}")
            if ok and archive_ok(z):
                verified_zips[m] = z
            elif ok:
                log(f"  {m}: sha256 OK, no arhiv bityy (unzip -t) — FAIL")
        else:
            log(f"  {m}: zip still incomplete — queued as FAILED")

    log("== ETAP C: zakrytie month(s) ==")
    done = [m for m in MONTHS if (RAW / f"{SYM}_book_{m}.parquet").exists()]
    for m in done:
        n, lo, hi, _ = read_span(RAW / f"{SYM}_book_{m}.parquet")
        ok, s = span_ok(m, lo, hi, n)
        log(f"  {m}: {'OK' if ok else 'GATE-FAILED'} | {s}")
        if ok and not Path(str(RAW / f'{SYM}_book_{m}.parquet') + '.verified').exists():
            mark_verified(RAW / f"{SYM}_book_{m}.parquet")

    for m in resolvable:
        tgt = RAW / f"{SYM}_book_{m}.parquet"
        if tgt.exists():
            continue
        if m in verified_zips:
            csv = extract_csv(verified_zips[m])
            log(f"  {m}: converting {csv.name} ...")
            try:
                convert_csv_to_book(csv, tgt)
            except Exception:
                traceback.print_exc(); fail(f"{m}: convert_csv_to_parquet failed — the traceback is printed above")
            n, lo, hi, _ = read_span(tgt)
            ok, s = span_ok(m, lo, hi, n)
            log(f"  {m}: {'CONVERT+SPAN OK' if ok else 'SPAN GATE FAILED'} | {s}")
            if ok:
                mark_verified(tgt)
                if not args.keep_csv:
                    csv.unlink()
                    log(f"  {m}: CSV removed (zip kept)")
            else:
                tgt.unlink()
                fail(f"{m}: span vne okna — parket udalyon, see the output above rows vyshe")
        else:
            tick = RAW / f"{SYM}_bookTicker_{m}.parquet"
            if tick.exists():
                names = set(pq.read_schema(str(tick)).names)
                if names == ref_schema:
                    tick_symlink = RAW / f"{SYM}_book_{m}.parquet"
                    tick_symlink.symlink_to(tick.name)
                    n, lo, hi, _ = read_span(tick_symlink)
                    ok, s = span_ok(m, lo, hi, n)
                    log(f"  {m}: LEGACY-PARQUET schema OK -> symlink; {'OK' if ok else 'GATE-FAILED'} | {s}")
                    if ok: mark_verified(tick_symlink)
                    else:
                        tick_symlink.unlink()
                        fail(f"{m}: legacy parquet span out of window — symlink removed")
                else:
                    fail(f"{m}: schema legasi-parketa differs from canon "
                         f"(diff: {sorted(names ^ ref_schema)}) — symlink NOT created")
            elif args.download_missing:
                url = f"{BASE}/{SYM}/{SYM}-bookTicker-{m}.zip"
                log(f"  {m}: MISSING -> aria2c resume ...")
                subprocess.run(["aria2c", "-c", "-s", "16", "-x", "16", "-k", "1M",
                                "-d", str(TMP), url])
                log(f"  {m}: perezapustite skript — zip proydyot polnyy gate")
            else:
                log(f"  {m}: MISSING, --download-missing not set — stays in the queue")

    final = [m for m in MONTHS if (RAW / f"{SYM}_book_{m}.parquet").exists()]
    log(f"== FINAL: DOGE book {len(final)}/{len(MONTHS)}: {final}")
    if len(final) == len(MONTHS):
        log("DOGE BOOK CORPUS 12/12 SEALED")
        print("""
--- vstavit v DECISIONLOG.md kak sleduyuschiy punkt ---
{N}. [DOGE BOOK CORPUS CLOSED: 12/12 months
     2023-05..2024-04, known partials
     2023-05 (from 05-16) + 2024-04
     (~6.8h) preserved per #660;
     ceiling of source: Binance Vision
     has no bookTicker >= 2024-05
     (404 verified) -> OOS trades-only
     for DOGE, ETH/BTC carry OOS.
     Source of truth: logs/finish_doge_book.log]
--- konets punkta ---
""")
    else:
        log("NOT 12/12 — see MISSING above; rerun with --download-missing")

if __name__ == "__main__":
    main()
