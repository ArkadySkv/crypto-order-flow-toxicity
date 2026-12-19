"""
fix_vpin.py - one-off in-place repair of the constant vpin_approx.

Root cause (src/toxicity_features.py, COPY block): ABS was applied per trade,
    AVG(ABS(quantity * sign)) / AVG(quantity) == AVG(quantity) / AVG(quantity) == 1.0
for every row, so vpin_approx is a constant and vpin_smooth inherits it.

Correct rolling proxy over the last 1000 trades:
    vpin = |sum(signed qty)| / sum(qty)      in [0, 1]

Repairs base parquets in place (tmp file + validation + os.replace, the same
pattern as flip_labels.py). v2 files are NOT patched here: rebuild them from
the repaired base files afterwards.

Usage:
    python3 fix_vpin.py              # all symbols in data/processed
    python3 fix_vpin.py BTCUSDT      # one symbol
"""
import os
import sys
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

WIN = "ROWS BETWEEN 1000 PRECEDING AND CURRENT ROW"
VPIN_EXPR = (
    f"ABS(SUM(CASE WHEN is_buyer_maker THEN -quantity ELSE quantity END) "
    f"OVER (ORDER BY transact_time {WIN})) "
    f"/ NULLIF(SUM(quantity) OVER (ORDER BY transact_time {WIN}), 0.0)"
)


def patch_one(con, path):
    name = Path(path).name
    cols = [r[0] for r in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()]
    if "vpin_approx" not in cols:
        print(f"  [SKIP] {name}: no vpin_approx column")
        return False
    old_n, old_d = con.execute(
        f"SELECT COUNT(*), COUNT(DISTINCT vpin_approx) FROM read_parquet('{path}')"
    ).fetchone()
    if old_d > 1:
        print(f"  [SKIP] {name}: vpin_approx already varies ({old_d:,} distinct values)")
        return False
    print(f"  [FIX ] {name}: {old_n:,} rows, vpin_approx constant -> recomputing")
    tmp = Path(str(path) + ".tmp")
    con.execute(f"""
        COPY (
            SELECT * REPLACE ({VPIN_EXPR} AS vpin_approx)
            FROM read_parquet('{path}')
        ) TO '{tmp}' (FORMAT PARQUET, COMPRESSION SNAPPY)
    """)
    new_n, new_d, vmin, vmax, vmean = con.execute(f"""
        SELECT COUNT(*), COUNT(DISTINCT vpin_approx),
               MIN(vpin_approx), MAX(vpin_approx), AVG(vpin_approx)
        FROM read_parquet('{tmp}')""").fetchone()
    if (new_n != old_n or new_d <= 1 or vmin is None or vmax is None
            or not (0.0 <= vmin and vmax <= 1.0 + 1e-9)):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(
            f"validation failed for {name}: n {new_n:,} vs {old_n:,}, "
            f"distinct {new_d:,}, range [{vmin}, {vmax}]")
    corr = con.execute(
        f"SELECT CORR(vpin_approx, CAST(is_toxic AS DOUBLE)) FROM read_parquet('{tmp}')"
    ).fetchone()[0]
    os.replace(tmp, path)
    print(f"         fixed: {new_d:,} distinct, range [{vmin:.3f}, {vmax:.3f}], "
          f"mean {vmean:.3f}, corr(is_toxic) {corr:+.4f}")
    return True


def main():
    symbol = sys.argv[1] if len(sys.argv) > 1 else None
    pattern = (f"{symbol}_toxicity_features_20*.parquet" if symbol
               else "*_toxicity_features_20*.parquet")
    files = sorted(PROCESSED_DIR.glob(pattern))
    if not files:
        print(f"no files matching {pattern} in {PROCESSED_DIR}")
        return
    con = duckdb.connect()
    fixed = 0
    for p in files:
        if patch_one(con, p):
            fixed += 1
    con.close()
    print(f"\ndone: patched {fixed} of {len(files)} file(s)")
    print("next: python3 src/toxicity_features_v2.py BTCUSDT   # rebuild v2 (vpin_smooth)")
    print("      python3 src/toxicity_features_v2.py ETHUSDT")
    print("      python3 src/execution_simulator_v3.py [--symbol ETHUSDT]")


if __name__ == "__main__":
    main()
