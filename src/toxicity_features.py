"""
Build microstructure features + toxicity target for each month of raw data.
Input:  data/raw/{SYMBOL}_trades_{YYYY-MM}.parquet + {SYMBOL}_book_{YYYY-MM}.parquet
Output: data/processed/{SYMBOL}_toxicity_features_{YYYY-MM}.parquet

Features: mid, microprice, queue_imbalance, ofi (Cont et al. 2014), microprice_dev,
vpin_approx (rolling 1000-trade proxy: |sum signed qty| / sum qty), session
(Asian/London/NY/Late_NY, UTC).
Target: is_toxic - LP-side adverse selection: mid moves IN the aggressor's direction within TOXICITY_HORIZON_MS (taker wins, LP pays). Matches v1.0 2023 files and execution_simulator_v3 ADVERSE_EXPR.

Usage:
    python3 src/toxicity_features.py            # BTCUSDT
    python3 src/toxicity_features.py ETHUSDT    # replication instrument
"""

import argparse
import calendar
import re
import sys
import time
import duckdb
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = PROJECT_ROOT / "data/raw"
PROCESSED_DIR = PROJECT_ROOT / "data/processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

MONTH_RE = re.compile(r"^20\d{2}-(0[1-9]|1[0-2])$")

# Horizon to determine toxicity in milliseconds
TOXICITY_HORIZON_MS = 500

def month_from_filename(path):
    name = Path(path).name          # e.g. BTCUSDT_trades_2023-10.parquet
    return name.split("_trades_")[1].replace(".parquet", "")


def month_idx(m):
    y, mo = m.split("-")
    return int(y) * 12 + int(mo)


def parse_month_list(months_arg, year_arg):
    """Validate, dedupe and chronologically sort requested months."""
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
    return sorted(set(wanted), key=month_idx)

def build_month(trades_path, book_path, output_path):
    con = duckdb.connect()
    con.execute(f"CREATE VIEW trades AS SELECT * FROM read_parquet('{trades_path}')")
    con.execute(f"CREATE VIEW book AS SELECT * FROM read_parquet('{book_path}')")

    print("  Calculating microstructure features and toxicity target...")

    query_book = f"""
    WITH book_metrics AS (
        SELECT
            transact_time,
            best_bid_price,
            best_bid_qty,
            best_ask_price,
            best_ask_qty,
            (best_bid_price + best_ask_price) / 2.0 AS mid_price,
            (best_bid_price * best_ask_qty + best_ask_price * best_bid_qty)
                / (best_bid_qty + best_ask_qty) AS microprice,
            (best_bid_qty - best_ask_qty)
                / (best_bid_qty + best_ask_qty + 1e-9) AS queue_imbalance,
            LAG(best_bid_price) OVER (ORDER BY transact_time) AS prev_bid_p,
            LAG(best_bid_qty)   OVER (ORDER BY transact_time) AS prev_bid_q,
            LAG(best_ask_price) OVER (ORDER BY transact_time) AS prev_ask_p,
            LAG(best_ask_qty)   OVER (ORDER BY transact_time) AS prev_ask_q,
            LAG((best_bid_price + best_ask_price) / 2.0)
                OVER (ORDER BY transact_time) AS prev_mid,
            CAST(transact_time / 3600000 AS BIGINT) % 24 AS hour_utc
        FROM book
    ),
    book_ofi AS (
        SELECT
            *,
            -- Order Flow Imbalance (Cont et al. 2014)
            CASE
                WHEN best_bid_price > prev_bid_p THEN best_bid_qty
                WHEN best_bid_price < prev_bid_p THEN -prev_bid_q
                ELSE best_bid_qty - prev_bid_q
            END
            -
            CASE
                WHEN best_ask_price < prev_ask_p THEN best_ask_qty
                WHEN best_ask_price > prev_ask_p THEN -prev_ask_q
                ELSE best_ask_qty - prev_ask_q
            END AS ofi,
            (microprice - mid_price) / mid_price AS microprice_dev,
            CASE
                WHEN hour_utc BETWEEN 0 AND 7 THEN 'Asian'
                WHEN hour_utc BETWEEN 8 AND 12 THEN 'London'
                WHEN hour_utc BETWEEN 13 AND 20 THEN 'NY'
                ELSE 'Late_NY'
            END AS session
        FROM book_metrics
    )
    SELECT
        transact_time AS book_time,
        mid_price,
        microprice,
        queue_imbalance,
        ofi,
        microprice_dev,
        session
    FROM book_ofi
    WHERE ofi IS NOT NULL
    """
    con.execute("CREATE TABLE book_features AS " + query_book)

    con.execute(f"""
        CREATE TABLE trades_with_features AS
        SELECT
            t.transact_time,
            t.price,
            t.quantity,
            t.is_buyer_maker,
            b.mid_price AS book_mid,
            b.queue_imbalance,
            b.ofi,
            b.microprice_dev,
            b.session
        FROM trades t
        ASOF LEFT JOIN book_features b
        ON t.transact_time >= b.book_time
    """)

    n_trades = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]

    con.execute(f"""
        CREATE TABLE final_dataset AS
        WITH future_mid AS (
            SELECT
                t.transact_time,
                t.price,
                t.quantity,
                t.is_buyer_maker,
                t.book_mid,
                t.queue_imbalance,
                t.ofi,
                t.microprice_dev,
                t.session,
                b.mid_price AS future_mid
            FROM trades_with_features t
            ASOF LEFT JOIN book_features b
            ON b.book_time >= (t.transact_time + {TOXICITY_HORIZON_MS})
        )
        SELECT
            *,
            CASE
                WHEN is_buyer_maker = False AND future_mid > book_mid THEN 1
                WHEN is_buyer_maker = True  AND future_mid < book_mid THEN 1
                ELSE 0
            END AS is_toxic
        FROM future_mid
        WHERE future_mid IS NOT NULL
    """)

    print("  Calculating VPIN proxy and exporting...")
    con.execute(f"""
        COPY (
            SELECT
                *,
                -- vpin proxy over the last 1000 trades: |sum signed qty| / sum qty.
                -- ABS must wrap the SUM, not the per-trade term: with ABS applied
                -- per trade the numerator equals the denominator and vpin_approx
                -- is identically 1.0 (bug fixed; see fix_vpin.py for repairing
                -- already-built files without a raw-data rerun).
                ABS(SUM(CASE WHEN is_buyer_maker THEN -quantity ELSE quantity END)
                        OVER (ORDER BY transact_time ROWS BETWEEN 1000 PRECEDING AND CURRENT ROW))
                    / NULLIF(SUM(quantity)
                        OVER (ORDER BY transact_time ROWS BETWEEN 1000 PRECEDING AND CURRENT ROW), 0.0)
                    AS vpin_approx
            FROM final_dataset
        ) TO '{output_path}' (FORMAT PARQUET, COMPRESSION SNAPPY);
    """)

    df_check = con.execute(
        f"SELECT COUNT(*) AS rows, SUM(is_toxic) AS toxic_trades "
        f"FROM read_parquet('{output_path}')").fetchdf()
    n, t = df_check['rows'].iloc[0], df_check['toxic_trades'].iloc[0]
    print(f"  [SUCCESS] {output_path.name}: {n:,} trades, toxic {t:,} ({t / n * 100:.2f}%)")

    # ---- Diagnostics (no change to the pipeline, reporting only) ----

    # 1. Lost rows: trades dropped by the future_mid IS NOT NULL filter
    lost = n_trades - n
    print(f"  [DIAGNOSTIC] rows lost (no book snapshot at t+{TOXICITY_HORIZON_MS}ms): "
          f"{lost:,} ({lost / n_trades * 100:.2f}%)")

    # 2. Target sign convention check (aggressor-direction mid move in bps)
    df_diag = con.execute(f"""
        SELECT
            is_toxic,
            COUNT(*) AS cnt,
            AVG(CASE WHEN is_buyer_maker THEN -1.0 ELSE 1.0 END
                * (future_mid - book_mid) / book_mid * 1e4) AS dir_move_bps
        FROM read_parquet('{output_path}')
        GROUP BY is_toxic
        ORDER BY is_toxic
    """).fetchdf()
    m1 = df_diag.loc[df_diag['is_toxic'] == 1, 'dir_move_bps']
    m1 = float(m1.iloc[0]) if len(m1) else float('nan')
    if m1 > 0:
        print(f"  [DIAGNOSTIC] sign check: toxic trades move +{m1:.4f} bps in aggressor "
              f"direction -> CANONICAL adverse-selection sign. No action needed.")
    else:
        print(f"  [DIAGNOSTIC] sign check: toxic trades move {m1:.4f} bps in aggressor "
              f"direction -> REVERSAL convention detected. All v1.0 results were produced "
              f"on this same convention, so the pipeline is internally consistent, but "
              f"document the convention in Methods OR flip the CASE branches in this "
              f"script and rerun the full pipeline BEFORE submission.")
    df_diag['dir_move_bps'] = df_diag['dir_move_bps'].round(5)
    print("  [DIAGNOSTIC] by label:", df_diag.to_string(index=False))

    # 3. Session distribution (sanity check for H3)
    df_sess = con.execute(f"""
        SELECT session, COUNT(*) AS n, COUNT(*) * 100.0 / {n} AS share_pct
        FROM read_parquet('{output_path}')
        GROUP BY session ORDER BY n DESC
    """).fetchdf()
    df_sess['share_pct'] = df_sess['share_pct'].round(2)
    print("  [DIAGNOSTIC] session distribution:", df_sess.to_string(index=False))

    con.close()

def main():
    ap = argparse.ArgumentParser(description="Build base microstructure features + toxicity target.")
    ap.add_argument("symbol", nargs="?", default="BTCUSDT")
    ap.add_argument("--months", default=None,
                    help="comma-separated YYYY-MM list (default: all raw months present)")
    ap.add_argument("--year", type=int, default=None)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    wanted = parse_month_list(args.months, args.year)
    if wanted:
        print(f"requested months: {', '.join(wanted)}")

    trades_files = sorted((RAW_DIR).glob(f"{args.symbol}_trades_*.parquet"))
    if not trades_files:
        print(f"ERROR: no raw files matching {args.symbol}_trades_*.parquet in {RAW_DIR}. "
              "Run src/data_loader.py first.")
        sys.exit(1)
    if wanted:
        have = {month_from_filename(p) for p in trades_files}
        missing_raw = [m for m in wanted if m not in have]
        if missing_raw:
            print(f"[WARN] no raw trades for: {', '.join(missing_raw)} - run src/data_loader.py first")
        trades_files = [p for p in trades_files if month_from_filename(p) in wanted]
        if not trades_files:
            print("nothing to process.")
            sys.exit(1)

    done = skipped = no_book = 0
    for trades_path in trades_files:
        month = month_from_filename(trades_path)
        book_path = RAW_DIR / f"{args.symbol}_book_{month}.parquet"
        output_path = PROCESSED_DIR / f"{args.symbol}_toxicity_features_{month}.parquet"
        if output_path.exists() and not args.force:
            print(f"skip (exists): {output_path.name}")
            skipped += 1
            continue
        if not book_path.exists():
            print(f"[ERROR] missing book file for {month}: {book_path.name}")
            no_book += 1
            continue
        print(f"processing {month} ...")
        build_month(trades_path, book_path, output_path)
        done += 1
    print(f"\nAll months processed: built {done}, skipped {skipped}, missing book {no_book}.")


if __name__ == "__main__":
    main()
