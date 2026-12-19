#!/usr/bin/env python3
# parallel_tier_downloader.py v2 (entry #115)
# USAGE: python3 scripts/parallel_tier_downloader.py DOGEUSDT aggTrades 5
# SHA-256 vs portal CHECKSUM = ADVISORY (stale checksums on binance.vision);
# zip CRC integrity (unzip -t) = HARD gate. Verified marker: .zip.verified.
import concurrent.futures as cf, subprocess, pathlib, datetime, sys, time

def log(m): print(f"[{datetime.datetime.now():%H:%M:%S}] {m}", flush=True)
def run(c): return subprocess.run(c, shell=True, capture_output=True, text=True)

SYMBOL  = sys.argv[1] if len(sys.argv) > 1 else "DOGEUSDT"
STREAM  = sys.argv[2] if len(sys.argv) > 2 else "aggTrades"
WORKERS = int(sys.argv[3]) if len(sys.argv) > 3 else 5
MONTHS  = ["2023-06","2023-07","2023-08","2023-09","2023-10",
           "2023-11","2023-12","2024-01","2024-02","2024-03"]
BASE = "https://data.binance.vision/data/spot/monthly"

def month_days(m):
    y, mo = map(int, m.split("-"))
    nd = [31,29 if y%4==0 and (y%100!=0 or y%400==0) else 28,
          31,30,31,30,31,31,30,31,30,31][mo-1]
    return [f"{y}-{mo:02d}-{d:02d}" for d in range(1, nd+1)]

def one_month(m):
    out = pathlib.Path(f"data/raw/{STREAM}/{SYMBOL}"); out.mkdir(parents=True, exist_ok=True)
    if STREAM == "aggTrades":
        pairs = [(f"{SYMBOL}-aggTrades-{m}.zip", f"{BASE}/aggTrades/{SYMBOL}/{SYMBOL}-aggTrades-{m}.zip")]
    else:
        pairs = [(f"{SYMBOL}-bookTicker-{d}.zip", f"{BASE}/bookTicker/{SYMBOL}/{SYMBOL}-bookTicker-{d}.zip")
                 for d in month_days(m)]
    t0 = time.time()
    for fname, url in pairs:
        stem = fname[:-4]
        if (out / (stem + ".zip.verified")).exists():
            continue
        for suffix in ("", ".CHECKSUM"):
            dst = out / (fname + suffix)
            if not (dst.exists() and dst.stat().st_size > 0):
                r = run(f"curl -sS -f --retry 3 --retry-delay 5 -o '{dst}' '{url}{suffix}'")
                if r.returncode != 0:
                    dst.unlink(missing_ok=True)
                    return m, "FAIL", f"download {dst.name}: {r.stderr.strip()[:60]}"
        r = run(f"cd '{out}' && sha256sum -c {fname}.CHECKSUM")
        if r.returncode != 0:
            h = run(f"cd '{out}' && sha256sum {fname}").stdout.split()[0]
            e = (out / (fname + ".CHECKSUM")).read_text(errors="replace").split()[0]
            log(f"    [ADVISORY] {fname}: portal sha mismatch actual={h[:16]}.. expected={e[:16]}.. — canon note, zip kept")
        r = run(f"cd '{out}' && unzip -t -q {fname}")
        if r.returncode != 0:
            (out / fname).unlink(missing_ok=True)
            return m, "FAIL", f"zip CRC failed {fname} — deleted, rerun re-downloads"
        r = run(f"cd '{out}' && unzip -o -q {fname}")
        if r.returncode != 0:
            return m, "FAIL", f"unzip {fname}: {r.stderr.strip()[:60]}"
        (out / (stem + ".zip.verified")).touch()
    return m, "OK", f"{len(pairs)} file(s), {time.time()-t0:.0f}s"

log(f"== START: {SYMBOL} / {STREAM} / {len(MONTHS)} months / {WORKERS} workers ==")
done, failed = 0, []
with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
    futs = {ex.submit(one_month, m): m for m in MONTHS}
    for fu in cf.as_completed(futs):
        m, status, info = fu.result()
        log(f"    [{status}] {m}: {info}")
        if status == "OK": done += 1
        else: failed.append(m)
log(f"== DONE: {done}/{len(MONTHS)} OK, failed: {failed or 'none'} ==")
