import time
import os
"""
Download and convert Binance Futures um data (aggTrades + bookTicker), 12 months of 2024.

Input : monthly archives from data.binance.vision (fallback: daily files)
Output: data/raw/{SYMBOL}_trades_{YYYY-MM}.parquet   (aggTrades, canonical schema)
        data/raw/{SYMBOL}_book_{YYYY-MM}.parquet     (bookTicker, canonical schema)

Robustness features:
  - strict post-conversion schema validation (column names + plausibility),
  - in-place repair of parquet files with wrong column names (no re-download),
  - rebuild from source when repair is impossible,
  - reuse of already-downloaded CSV/ZIP in data/raw and data/tmp,
  - CSV/ZIP kept on failure (diagnostics), deleted only after success,
  - header detection never trusts content letters alone: first token must be
    numeric or true/false to be treated as data,
  - version-robust DESCRIBE introspection (positional column access).

Usage:
    python3 src/data_loader.py                      # BTCUSDT, all 12 months of 2024
    python3 src/data_loader.py ETHUSDT              # replication instrument
    python3 src/data_loader.py ETHUSDT --year 2024  # explicitly the 12 months of the year
    python3 src/data_loader.py BTCUSDT --months 2024-01,2024-03
    python3 src/data_loader.py BTCUSDT --inspect    # validate already-downloaded raw
"""
import sys
import zipfile
import calendar
import shutil
import re
import argparse
import urllib.request
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

import duckdb

BASE_URL = "https://data.binance.vision/data/futures/um"
MONTHS = ["2024-%02d" % m for m in range(1, 13)]
DEFAULT_SYMBOL = "BTCUSDT"

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
TMP_DIR = PROJECT_ROOT / "data" / "tmp"

# epoch-ms plausibility window: 2017-01-01 .. 2030-01-01
TS_MIN = 1_480_000_000_000
TS_MAX = 1_898_000_000_000

# Canonical schemas: list of (canonical_name, sql_type); None -> column dropped.
TRADES_SCHEMA = [
    ("agg_trade_id", "BIGINT"),
    ("price", "DOUBLE"),
    ("quantity", "DOUBLE"),
    ("first_trade_id", "BIGINT"),
    ("last_trade_id", "BIGINT"),
    ("transact_time", "BIGINT"),
    ("is_buyer_maker", "BOOLEAN"),
]
BOOK_SCHEMA_7 = [  # futures um monthly bookTicker: duplicate qty column at index 5
    ("update_id", "BIGINT"),
    ("best_bid_price", "DOUBLE"),
    ("best_bid_qty", "DOUBLE"),
    ("best_ask_price", "DOUBLE"),
    ("best_ask_qty", "DOUBLE"),
    (None, None),                # duplicated qty column -> dropped
    ("transact_time", "BIGINT"),
]
BOOK_SCHEMA_6 = [
    ("update_id", "BIGINT"),
    ("best_bid_price", "DOUBLE"),
    ("best_bid_qty", "DOUBLE"),
    ("best_ask_price", "DOUBLE"),
    ("best_ask_qty", "DOUBLE"),
    ("transact_time", "BIGINT"),
]

# Plausibility price column depends on data kind.
PRICE_COL = {"trades": "price", "book": "best_bid_price"}


def ensure_dirs():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

def schema_for(kind, n_cols):
    """Pick canonical schema by data kind and physical column count."""
    if kind == "trades":
        if n_cols != 7:
            raise ValueError(f"aggTrades expects 7 columns, got {n_cols}")
        return TRADES_SCHEMA
    # bookTicker
    if n_cols == 7:
        return BOOK_SCHEMA_7
    if n_cols == 6:
        return BOOK_SCHEMA_6
    raise ValueError(f"bookTicker expects 6 or 7 columns, got {n_cols}")


def build_select(schema, src_names=None, src_is_csv=True):
    """Build 'CAST(col AS type) AS name' list. src_names: explicit source column
    names (parquet repair); otherwise c0..cN (CSV read with forced names)."""
    parts = []
    for i, (name, typ) in enumerate(schema):
        if name is None:
            continue
        if src_is_csv:
            col = f"c{i}"
        else:
            col = f'"{src_names[i]}"'
        parts.append(f"CAST({col} AS {typ}) AS {name}")
    return ", ".join(parts)


def is_number_like(token):
    try:
        float(token)
        return True
    except ValueError:
        return False


def _first_line(path):
    if str(path).endswith(".zip"):
        zf = zipfile.ZipFile(path)
        member = next(m for m in zf.namelist() if m.endswith(".csv"))
        with zf.open(member) as f:
            first = f.readline().decode("utf-8", errors="replace").strip()
        zf.close()
    else:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            first = f.readline().strip()
    return first


def detect_header(path):
    """Content-based header detection.

    A line is a header only if its first token is neither numeric nor
    true/false. aggTrades data lines end with is_buyer_maker in {true,false}
    and must never be mistaken for a header.
    Returns (has_header, n_fields)."""
    first = _first_line(path)
    toks = [t.strip() for t in first.split(",")]
    if not toks:
        return False, 0
    t0 = toks[0].strip('"').lower()
    has_header = not is_number_like(t0) and t0 not in ("true", "false")
    return has_header, len(toks)


def convert_csv_to_parquet(csv_path, out_parquet, kind):
    """Convert a Binance CSV (with or without header) to canonical parquet."""
    has_header, n_cols = detect_header(csv_path)
    schema = schema_for(kind, n_cols)

    col_names = ",".join([f"'c{i}': 'VARCHAR'" for i in range(n_cols)])
    select_expr = build_select(schema, src_is_csv=True)
    header_clause = "true" if has_header else "false"

    con = duckdb.connect()
    sql = f"""
        COPY (
            SELECT {select_expr}
            FROM read_csv('{csv_path}',
                          header = {header_clause},
                          columns = {{{col_names}}},
                          sep = ',', quote = '', escape = '',
                          all_varchar = true,
                          strict_mode = false)
        ) TO '{out_parquet}' (FORMAT PARQUET, COMPRESSION SNAPPY);
    """
    con.execute(sql)
    con.close()


def describe_names(con, path):
    """Positional DESCRIBE introspection.

    The name of the first column of a DESCRIBE result changed between DuckDB
    versions ('name' vs 'column_name'), so we never reference it by name:
    row[0] is the column name on every version tested (0.9 .. 2.x)."""
    rows = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()
    return [r[0] for r in rows]


def repair_parquet_inplace(path, kind):
    """Rewrite parquet positionally when column names are wrong but the
    column count matches the expected layout. Returns True on success."""
    con = duckdb.connect()
    try:
        names = describe_names(con, path)
        if len(set(names)) != len(names):
            print(f"  [REPAIR-FAIL] {path.name}: duplicate source column names, "
                  "positional repair ambiguous")
            return False
        schema = schema_for(kind, len(names))
        select_expr = build_select(schema, src_names=names, src_is_csv=False)
        tmp = str(path) + ".repaired"
        con.execute(f"""
            COPY (
                SELECT {select_expr}
                FROM read_parquet('{path}')
            ) TO '{tmp}' (FORMAT PARQUET, COMPRESSION SNAPPY);
        """)
        con.close()
        Path(tmp).replace(path)
        return True
    except Exception as e:
        print(f"  [REPAIR-FAIL] {path.name}: {type(e).__name__}: {e}")
        try:
            con.close()
        except Exception:
            pass
        return False


def validate_parquet(path, kind):
    """Strict validation: canonical column names + value plausibility."""
    con = duckdb.connect()
    try:
        names = describe_names(con, path)
        schema = schema_for(kind, len(names))
        expected = [n for n, _ in schema]
        if names != expected:
            return False, f"columns {names} != {expected}"
        price_col = PRICE_COL[kind]
        n, ts_min, ts_max, price_min = con.execute(
            f"""
            SELECT COUNT(*), MIN(transact_time), MAX(transact_time),
                   MIN({price_col}) FROM read_parquet('{path}')
            """
        ).fetchone()
        if n == 0:
            return False, "file is empty"
        if ts_min is None or ts_max is None:
            return False, "transact_time is NULL"
        if not (TS_MIN <= ts_min <= TS_MAX and TS_MIN <= ts_max <= TS_MAX):
            return False, (f"transact_time out of plausible range: "
                           f"[{ts_min}, {ts_max}]")
        if price_min is None or price_min <= 0:
            return False, f"price implausible: min={price_min}"
        return True, f"{n:,} rows, ts [{ts_min} .. {ts_max}]"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
    finally:
        con.close()


def print_schema_and_sample(path):
    """Diagnostics on failure: actual schema + two sample rows."""
    print("    schema of " + str(path).rsplit("/", 1)[-1] + ":")
    con = duckdb.connect()
    try:
        rows = con.execute(
            f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()
        for r in rows:
            print(f"      {r[0]}: {r[1]}")
        for s in con.execute(
                f"SELECT * FROM read_parquet('{path}') LIMIT 2").fetchall():
            print(f"      sample: {s}")
    except Exception as e:
        print(f"    cannot inspect {path.name}: {type(e).__name__}: {e}")
    finally:
        con.close()


def download(url, dest, max_attempts=30):
    """Resumable, verified download.

    Streams to a .part file and resumes via the Range header after
    dropped connections (up to max_attempts with backoff). An existing
    destination file is adopted as the resume base. On success the file
    is verified: against Content-Length and — when the server publishes
    one — against the MD5 in <url>.CHECKSUM. Renamed into place only on
    success."""
    import hashlib
    import urllib.request
    from urllib.error import HTTPError

    print(f"    downloading {Path(dest).name} ...")
    dest = Path(dest)
    tmp = Path(str(dest) + ".part")
    if not tmp.exists() and dest.exists():
        dest.rename(tmp)  # adopt existing file as resume base
    last_err = None
    for attempt in range(1, max_attempts + 1):
        pos = tmp.stat().st_size if tmp.exists() else 0
        req = urllib.request.Request(url)
        if pos:
            req.add_header("Range", f"bytes={pos}-")
            print(f"    resuming {Path(dest).name} at {pos:,} bytes (attempt {attempt})")
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                cl = resp.headers.get("Content-Length")
                if resp.status == 200:
                    if pos:  # server ignored our Range header
                        print(f"    WARNING: {Path(dest).name}: server "
                              f"ignored Range, lost {pos:,} bytes "
                              f"(restart from 0, attempt {attempt})")
                    tmp.unlink(missing_ok=True)
                    pos, mode = 0, "wb"
                    expected = int(cl) if cl else None
                else:  # 206 Partial Content
                    mode = "ab"
                    expected = pos + int(cl) if cl else None
                with open(tmp, mode) as f:
                    shutil.copyfileobj(resp, f, length=1 << 20)
            size = tmp.stat().st_size
            if expected is not None and size != expected:
                raise IOError(f"truncated: {size} of {expected} bytes")
            try:
                with urllib.request.urlopen(url + ".CHECKSUM", timeout=60) as r:
                    md5_want = r.read().decode().split()[0].strip().lower()
            except Exception:
                print(f"    no .CHECKSUM for {dest.name}; size check only")
            else:
                h = (hashlib.sha256 if len(md5_want) == 64 else hashlib.md5)() 
                with open(tmp, "rb") as f:
                    for chunk in iter(lambda: f.read(1 << 22), b""):
                        h.update(chunk)
                if h.hexdigest() != md5_want:
                    tmp.unlink(missing_ok=True)  # wrong content: start over
                    raise IOError(f"checksum mismatch: {h.hexdigest()} != {md5_want}")
                print(f"    checksum ok: {dest.name}")
            os.replace(tmp, dest)
            return
        except HTTPError as e:
            if e.code == 416 and tmp.exists():
                os.replace(tmp, dest)  # already complete
                return
            if 400 <= e.code < 500:  # F7 (2026-12-03): 4xx is permanent — raise, no retry
                raise
            last_err = e
        except Exception as e:
            last_err = e
        print(f"    attempt {attempt} failed: "
              f"{type(last_err).__name__}: {last_err}")
        if attempt < max_attempts:
            time.sleep(min(5 * attempt, 30))
    raise last_err
def local_csv_candidates(stem):
    """Exact monthly files only. Daily files carry a -DD suffix and must
    never match a month stem (that bug produced one-day 'months')."""
    out = []
    for d in (RAW_DIR, TMP_DIR):
        p = d / f"{stem}.csv"
        if p.exists():
            out.append(p)
        p = d / f"{stem}.zip"
        if p.exists():
            out.append(p)
    return out


def rebuild_from_source(symbol, kind, month, out_parquet):
    """Rebuild raw parquet: reuse local CSV/ZIP, else monthly archive,
    else daily files. CSV/ZIP kept on failure, deleted after success."""
    kind_url = "aggTrades" if kind == "trades" else "bookTicker"
    stem = f"{symbol}-{kind_url}-{month}"

    csv_path = None
    for cand in local_csv_candidates(stem):
        if cand.suffix == ".zip":
            try:
                with zipfile.ZipFile(cand) as zf:
                    member = next(m for m in zf.namelist()
                                  if m.endswith(".csv"))
                    csv_path = TMP_DIR / Path(member).name
                    with zf.open(member) as src, open(csv_path, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    print(f"    reused {cand.name} -> {csv_path.name}")
                    break
            except Exception as e:
                print(f"    broken zip {cand.name}: {e}; will re-download")
                continue
        else:
            csv_path = cand
            print(f"    reused {cand.name}")
            break

    if csv_path is None:
        zip_path = TMP_DIR / f"{stem}.zip"
        url = f"{BASE_URL}/monthly/{kind_url}/{symbol}/{stem}.zip"
        try:
            download(url, zip_path)
        except Exception as e:
            print(f"    monthly archive failed: {e}; falling back to daily")
            return rebuild_daily(symbol, kind, month, out_parquet)
        try:
            with zipfile.ZipFile(zip_path) as zf:
                member = next(m for m in zf.namelist() if m.endswith(".csv"))
                csv_path = TMP_DIR / Path(member).name
                with zf.open(member) as src, open(csv_path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        except Exception as e:
            print(f"    broken zip: {e}")
            return None

    try:
        convert_csv_to_parquet(str(csv_path), str(out_parquet), kind)
        ok, msg = validate_parquet(out_parquet, kind)
        if ok:
            csv_path.unlink(missing_ok=True)
            (TMP_DIR / f"{stem}.zip").unlink(missing_ok=True)
            return msg
        print("  [FAIL] " + str(out_parquet).rsplit("/", 1)[-1] + ": " + msg)
        print_schema_and_sample(out_parquet)
        out_parquet.unlink(missing_ok=True)
        return None
    except Exception as e:
        print(f"  [FAIL] conversion of {csv_path.name}: {type(e).__name__}: {e}")
        return None


def rebuild_daily(symbol, kind, month, out_parquet):
    kind_url = "aggTrades" if kind == "trades" else "bookTicker"
    """Download daily files for the whole month, convert each separately
    (its own header/width detection), then merge into one canonical parquet."""
    year, mon = int(month[:4]), int(month[5:7])
    n_days = calendar.monthrange(year, mon)[1]
    day_parquets = []
    for day in range(1, n_days + 1):
        stem = f"{symbol}-{kind_url}-{year}-{mon:02d}-{day:02d}"
        zip_path = TMP_DIR / f"{stem}.zip"
        url = f"{BASE_URL}/daily/{kind_url}/{symbol}/{stem}.zip"
        csv_path = None
        for attempt in range(2):
            if not zip_path.exists():
                try:
                    download(url, zip_path)
                except Exception as e:
                    print(f"    daily {stem} unavailable ({e}); skipped")
                    break
            try:
                with zipfile.ZipFile(zip_path) as zf:
                    member = next(m for m in zf.namelist() if m.endswith(".csv"))
                    csv_path = TMP_DIR / Path(member).name
                    with zf.open(member) as src, open(csv_path, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                break
            except Exception as e:
                print(f"    broken zip {stem}: {e}; re-downloading")
                zip_path.unlink(missing_ok=True)
        if csv_path is None:
            continue
        day_pq = TMP_DIR / (stem + ".parquet")
        try:
            convert_csv_to_parquet(str(csv_path), str(day_pq), kind)
            day_parquets.append(day_pq)
            csv_path.unlink(missing_ok=True)
        except Exception as e:
            print(f"    conversion failed for {stem}: {type(e).__name__}: {e}")
    if not day_parquets:
        print("    [FAIL] no daily files available for this month")
        return None
    lst = ", ".join(f"'{p}'" for p in day_parquets)
    con = duckdb.connect()
    try:
        con.execute(f"""
            COPY (
                SELECT * FROM read_parquet([{lst}])
            ) TO '{out_parquet}' (FORMAT PARQUET, COMPRESSION SNAPPY);
        """)
        con.close()
    except Exception as e:
        con.close()
        print(f"    [FAIL] merge of daily files: {type(e).__name__}: {e}")
        return None
    ok, msg = validate_parquet(out_parquet, kind)
    if ok:
        for p in day_parquets:
            p.unlink(missing_ok=True)
        return msg
    print("  [FAIL] " + str(out_parquet).rsplit("/", 1)[-1] + ": " + msg)
    print_schema_and_sample(out_parquet)
    return None


def month_span_ok(path, kind, month):
    """Coverage gate: the timestamp span must cover ~90% of the month's
    days. Catches truncated months that are still structurally valid
    parquet (the 'one-day month' class of failures).

    The timestamp column is DETECTED from the parquet schema — never
    hard-coded (candidate order: transact_time, ts, timestamp)."""
    year, mon = int(month[:4]), int(month[5:7])
    n_days = calendar.monthrange(year, mon)[1]
    con = duckdb.connect()
    try:
        cols = [r[0] for r in con.execute(
            f"DESCRIBE SELECT * FROM read_parquet('{path}')"
        ).fetchall()]
        tscol = next((c for c in ("transact_time", "ts", "timestamp")
                      if c in cols), None)
        if tscol is None:
            return False, f"no timestamp column (have: {cols[:5]})"
        lo_ms, hi_ms = con.execute(
            f"SELECT min({tscol}), max({tscol}) FROM read_parquet('{path}')"
        ).fetchone()
    finally:
        con.close()
    if lo_ms is None:
        return False, "empty table"
    span_days = (hi_ms - lo_ms) / 86400000
    if span_days < (n_days - 1) * 0.9:
        return False, f"span {span_days:.1f} days < expected ~{n_days}"
    return True, f"span {span_days:.1f} days"


def fetch_interval(symbol, kind, month, out_parquet):
    """Ensure a validated raw parquet exists for (symbol, kind, month)."""
    if out_parquet.exists():
        ok, msg = validate_parquet(out_parquet, kind)
        if ok:
            ok_cov, cov_msg = month_span_ok(str(out_parquet), kind, month)
            if ok_cov:
                print(f"  {kind} {month}: ok (existing, validated: {msg}, coverage {cov_msg})")
                return True
            print(f"  {kind} {month}: existing parquet FAILS coverage ({cov_msg}) -> rebuilding")
            out_parquet.unlink(missing_ok=True)
        print(f"  {kind} {month}: existing parquet invalid ({msg}) -> repairing")
        if repair_parquet_inplace(out_parquet, kind):
            ok, msg = validate_parquet(out_parquet, kind)
            if ok:
                print(f"  {kind} {month}: repaired in place ({msg})")
                return True
        print(f"  {kind} {month}: in-place repair impossible -> rebuilding")
        out_parquet.unlink(missing_ok=True)
    try:
        msg = rebuild_from_source(symbol, kind, month, out_parquet)
    except Exception as e:
        print(f"  [ERROR] {kind} {month}: {type(e).__name__}: {e}")
        return False
    if msg is None:
        return False
    ok_cov, cov_msg = month_span_ok(str(out_parquet), kind, month)
    if ok_cov:
        print(f"  [SUCCESS] {out_parquet.name}: {msg} (coverage {cov_msg})")
        return True
    print(f"  [FAIL] coverage {out_parquet.name}: {cov_msg} -> rebuild via daily")
    out_parquet.unlink(missing_ok=True)
    msg = rebuild_daily(symbol, kind, month, out_parquet)
    if msg is None:
        return False
    ok_cov, cov_msg = month_span_ok(str(out_parquet), kind, month)
    if not ok_cov:
        print(f"  [FAIL] coverage after daily rebuild: {cov_msg}")
        return False
    print(f"  [SUCCESS] {out_parquet.name}: {msg} (coverage {cov_msg})")
    return True


def inspect():
    ensure_dirs()
    files = sorted(RAW_DIR.glob("*.parquet"))
    if not files:
        print(f"no parquet files in {RAW_DIR}")
        return
    for p in files:
        kind = "trades" if "_trades_" in p.name else "book"
        ok, msg = validate_parquet(p, kind)
        print(f"{p.name}: {'OK' if ok else 'INVALID'} ({msg})")
        if not ok:
            print_schema_and_sample(p)


MONTH_RE = re.compile(r"^20\d{2}-(0[1-9]|1[0-2])$")


def month_idx(m):
    y, mo = m.split("-")
    return int(y) * 12 + int(mo)


def parse_month_list(months_arg, year_arg):
    """Validate, dedupe and chronologically sort requested months.

    Empty result -> fall back to the default MONTHS list (12 months of 2024)."""
    wanted = []
    if months_arg:
        for tok in months_arg.split(","):
            tok = tok.strip()
            if not tok:
                continue
            if not MONTH_RE.match(tok):
                raise SystemExit(f"invalid month format: {tok!r} (expected YYYY-MM)")
            wanted.append(tok)
    if year_arg is not None:
        if not (2017 <= int(year_arg) <= 2030):
            raise SystemExit(f"implausible year: {year_arg}")
        for mo in range(1, 13):
            wanted.append(f"{year_arg}-{mo:02d}")
    if not wanted:
        return list(MONTHS)
    return sorted(set(wanted), key=month_idx)


def main():
    ap = argparse.ArgumentParser(description="Binance Futures raw ingestion (aggTrades + bookTicker).")
    ap.add_argument("symbol", nargs="?", default=DEFAULT_SYMBOL)
    ap.add_argument("--months", default=None,
                    help="comma-separated YYYY-MM list (default: all 12 months of 2024)")
    ap.add_argument("--year", type=int, default=None,
                    help="full calendar year, e.g. --year 2024")
    ap.add_argument("--inspect", action="store_true",
                    help="validate already-downloaded raw files and exit")
    args = ap.parse_args()

    if args.inspect:
        ensure_dirs()
        inspect()
        return

    months = parse_month_list(args.months, args.year)
    ensure_dirs()
    print(f"=== Downloading Binance Futures data: {args.symbol}, months {months} ===")
    all_ok = True
    for month in months:
        for kind in ("trades", "book"):
            out = RAW_DIR / f"{args.symbol}_{kind}_{month}.parquet"
            ok = fetch_interval(args.symbol, kind, month, out)
            all_ok &= ok
    if not all_ok:
        sys.exit(1)
    print("=== Ingestion complete ===")


if __name__ == "__main__":
    main()
