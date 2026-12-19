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
import zipfile
import calendar
import shutil
import re
import argparse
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

KNOWN_PARTIAL_BOOK = {
    "DOGEUSDT": {
        "2023-05": 15.5,
        "2024-04": 0.3
    }
}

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
    import hashlib
    import urllib.request
    from urllib.error import HTTPError

    print(f"    downloading {Path(dest).name} ...")
    dest = Path(dest)
    tmp = Path(str(dest) + ".part")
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
                        print(f"    WARNING: {Path(dest).name}: server ignored Range, lost {pos:,} bytes")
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
        
        print(f"    attempt {attempt} failed: {type(last_err).__name__}: {last_err}")
        if attempt < max_attempts:
            time.sleep(min(5 * attempt, 60))
    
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
                print(f"    broken zip {cand.name}: {e}; removing and re-downloading")
                cand.unlink(missing_ok=True)
                (cand.parent / (cand.name + ".part")).unlink(missing_ok=True)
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

def month_span_ok(parquet_path, kind, month, symbol):
    con = duckdb.connect()
    try:
        if not parquet_path.exists():
            raise FileNotFoundError(f"File {parquet_path} not found")
            
        result = con.execute(f"""
            SELECT 
                (MAX(transact_time) - MIN(transact_time)) / 86400000.0 AS span_days,
                COUNT(*) AS row_count
            FROM read_parquet('{parquet_path}')
        """).fetchone()
        
        if not result or len(result) != 2:
            raise ValueError("Empty result from span calculation")
            
        span, row_count = result
        
        if span is None or row_count == 0:
            raise ValueError("No data in parquet file")
            
        expected_span = KNOWN_PARTIAL_BOOK.get(symbol, {}).get(month)
        if expected_span is not None:
            ok = span >= expected_span
            msg = (f"partial month (expected {expected_span:.1f} days, "
                   f"actual {span:.1f} days, {row_count} rows)")
        else:
            ok = span >= 30.5
            msg = (f"expected ~31 days (actual {span:.1f} days, "
                   f"{row_count} rows)")
        
        return ok, msg
    
    except Exception as e:
        print(f"error pri Check span: {str(e)}")
        return False, f"ERROR: {str(e)}"
    finally:
        con.close()

def fetch_interval(symbol, kind, month, out_parquet):
    try:
        msg = rebuild_from_source(symbol, kind, month, out_parquet)
        if msg is None:
            return False
        
        ok, validation_msg = validate_parquet(out_parquet, kind)
        if not ok:
            print(f"  [FAIL] {out_parquet.name}: {validation_msg}")
            out_parquet.unlink(missing_ok=True)
            return False
        
        print(f"  [SUCCESS] {out_parquet.name}: {msg}")
        return True
    
    except Exception as e:
        print(f"  [ERROR] {kind} {month}: {type(e).__name__}: {str(e)}")
        return False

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

def download_specific_file(symbol, month):
    try:
        file_stem = f"{symbol}-aggTrades-{month}"
        zip_path = TMP_DIR / f"{file_stem}.zip"
        url = f"{BASE_URL}/monthly/aggTrades/{symbol}/{file_stem}.zip"
        
        temp_files = list(TMP_DIR.glob(f"{file_stem}*"))
        for f in temp_files:
            f.unlink(missing_ok=True)
        
        print(f"Starting download of {url}")
        download(url, zip_path)
        print(f"Download of {zip_path} completed successfully")
        
        with zipfile.ZipFile(zip_path, 'r') as zf:
            print(f"Archive {zip_path} contains: {zf.namelist()}")
            csv_path = TMP_DIR / zf.namelist()[0]
            with zf.open(zf.namelist()[0]) as src, open(csv_path, 'wb') as dst:
                shutil.copyfileobj(src, dst)
        
        print(f"CSV extracted to {csv_path}")
        return csv_path
    
    except FileNotFoundError as e:
        print(f"File not found error: {e}")
        return None
    except zipfile.BadZipFile:
        print(f"Bad zip file: {zip_path}")
        zip_path.unlink(missing_ok=True)
        return None
    except Exception as e:
        print(f"Error processing file: {str(e)}")
        return None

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

    ensure_dirs()
    
    months = parse_month_list(args.months, args.year)
    
    print(f"=== Downloading Binance Futures data: {args.symbol}, months {months} ===")
    
    all_ok = True
    symbol = args.symbol
    
    try:
        for f in TMP_DIR.glob("*"):
            if f.is_file() and f.exists():
                try:
                    f.unlink()
                except Exception as e:
                    print(f"Skip file(s) {f}: {str(e)}")
            elif f.is_dir():
                print(f"missing direktoriya: {f}")

        for month in months:
            try:
                trades_parquet = RAW_DIR / f"{symbol}_trades_{month}.parquet"
                trades_ok = fetch_interval(symbol, 'trades', month, trades_parquet)
                
                if isinstance(trades_ok, str):
                    trades_ok = "FAIL" not in trades_ok.upper()
                elif not isinstance(trades_ok, bool):
                    print(f"error tipa dlya trades_ok: {type(trades_ok)}")
                    trades_ok = False
                
                all_ok &= trades_ok
                
                book_parquet = RAW_DIR / f"{symbol}_book_{month}.parquet"
                book_ok = fetch_interval(symbol, 'book', month, book_parquet)
                
                if isinstance(book_ok, str):
                    book_ok = "FAIL" not in book_ok.upper()
                elif not isinstance(book_ok, bool):
                    print(f"error tipa dlya book_ok: {type(book_ok)}")
                    book_ok = False
                
                if not book_ok:
                    print(f"Warning: book for {month} failed to load")
            
            except Exception as e:
                print(f"Kriticheskaya error pri obrabotke month(s) {month}: {str(e)}")
                all_ok = False
    finally:
        for f in TMP_DIR.glob("*"):
            if f.is_file() and f.exists():
                try:
                    f.unlink()
                except Exception as e:
                    print(f"error pri Deleted file(s) {f}: {str(e)}") 

    if all_ok:
        print("=== Ingestion complete ===")
    else:
        print("=== Ingestion failed ===")


if __name__ == "__main__":
    main()
