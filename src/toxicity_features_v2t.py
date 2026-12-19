"""Docstring removed: contained non-English (Cyrillic) text."""
import argparse, re
import duckdb
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data" / "raw"
OUT_DIR = PROJECT_ROOT / "data" / "processed"
OUT_DIR.mkdir(parents=True, exist_ok=True)
MONTH_RE = re.compile(r"^20\d{2}-(0[1-9]|1[0-2])$")
TOXICITY_HORIZON_MS = 30000

QUERY = """
WITH base AS (
    SELECT
        transact_time, price, quantity, is_buyer_maker,
        CASE WHEN is_buyer_maker THEN -quantity ELSE quantity END AS signed_qty,
        CAST(transact_time / 3600000 AS BIGINT) % 24 AS hour_utc,
        CASE
            WHEN hour_utc BETWEEN 0 AND 7 THEN 'Asian'
            WHEN hour_utc BETWEEN 8 AND 12 THEN 'London'
            WHEN hour_utc BETWEEN 13 AND 20 THEN 'NY'
            ELSE 'Late_NY'
        END AS session
    FROM read_parquet('@trades_path@')
),
labeled AS (
    SELECT
        b.*,
        f.price AS future_px,
        CASE
            WHEN f.price IS NULL THEN NULL
            WHEN NOT b.is_buyer_maker AND f.price > b.price THEN 1
            WHEN b.is_buyer_maker AND f.price < b.price THEN 1
            ELSE 0
        END AS is_toxic,
        CASE WHEN b.is_buyer_maker THEN -1 ELSE 1 END
            * (f.price - b.price) / b.price * 1e4 AS dir_move_bps,
        CASE
            WHEN f.price IS NULL THEN NULL
            WHEN CASE WHEN b.is_buyer_maker THEN -1 ELSE 1 END
                 * (f.price - b.price) / b.price * 1e4 <= -15 THEN 1
            ELSE 0
        END AS is_adverse
    FROM base b
    ASOF LEFT JOIN
        (SELECT transact_time, price FROM read_parquet('@trades_path@')) f
        ON b.transact_time + 30000 <= f.transact_time
)
SELECT
    transact_time, price, quantity, is_buyer_maker,
    CAST(NULL AS DOUBLE) AS book_mid,
    CAST(NULL AS DOUBLE) AS queue_imbalance,
    signed_qty AS ofi,
    CAST(NULL AS DOUBLE) AS microprice_dev,
    session,
    future_px AS future_mid,
    is_toxic,
    ABS(SUM(signed_qty) OVER w) / NULLIF(SUM(quantity) OVER w, 0) AS vpin_approx,
    dir_move_bps,
    is_adverse
FROM labeled
WINDOW w AS (ORDER BY transact_time ROWS BETWEEN 999 PRECEDING AND CURRENT ROW)
"""

def month_idx(m):
    y, mo = m.split("-")
    return int(y) * 12 + int(mo)

def build_month(sym, mon):
    trades_path = RAW_DIR / f"{sym}_trades_{mon}.parquet"
    out_path = OUT_DIR / f"{sym}_toxicity_features_v2t_{mon}.parquet"
    if not trades_path.exists():
        print(f"  [SKIP] {mon}: no trades-file"); return False
    if out_path.exists():
        print(f"  [SKIP] {mon}: v2t is built already"); return True
    con = duckdb.connect()
    con.execute("SET memory_limit='6GB'")
    con.execute("SET threads=4")
    con.execute("SET temp_directory='" + str(PROJECT_ROOT / "data" / "tmp") + "'")
    q = QUERY.replace("@trades_path@", str(trades_path))
    diag = con.execute(
        "WITH built AS (" + q + ") SELECT COUNT(*), SUM(is_toxic), "
        "100.0*SUM(is_toxic)/COUNT(*), "
        "SUM(CASE WHEN future_mid IS NULL THEN 1 ELSE 0 END) FROM built"
    ).fetchone()
    tmp_path = out_path.with_suffix(".parquet.tmp")
    con.execute("COPY (" + q + ") TO '" + str(tmp_path) + "' (FORMAT PARQUET, COMPRESSION ZSTD)")
    con.close()
    tmp_path.rename(out_path)
    print(f"  [SUCCESS] {out_path.name}: {diag[0]:,} rows, toxic {diag[2]:.2f}%, no-future: {diag[3]}")
    return True

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("symbol", nargs="?", default="ETHUSDT")
    ap.add_argument("--months", type=str, required=True)
    a = ap.parse_args()
    months = sorted(set(t.strip() for t in a.months.split(",") if MONTH_RE.match(t.strip())),
                    key=month_idx)
    if not months:
        raise SystemExit("No valid months")
    print(f"v2t trades-only: {a.symbol}, months {months} ===")
    for m in months:
        print(f"processing {m} ...")
        build_month(a.symbol, m)

if __name__ == "__main__":
    main()
