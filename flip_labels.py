
"""flip_labels.py — one-off repair: flip is_toxic to the canonical convention.

Canonical convention (what the paper should use):
    is_toxic = 1  <=>  the maker LOSES to the aggressor, i.e. the price
    moves IN the aggressor's direction right after the trade
    (positive adverse selection for the taker).

Self-guarding:
  * order-flow continuation check first: if is_buyer_maker itself looks
    inverted in the data (taker sells followed by rising price), the
    script ABORTS and refuses to flip anything;
  * label check per file: if is_toxic=1 already carries HIGHER mean
    adverse cost, the file is already canonical and is skipped
    (the script is idempotent);
  * counts of is_toxic=0/1 are verified before and after each rewrite;
  * rewrite goes to a .tmp file, validated, then atomically os.replace'd.

Run from the project root:
    python3 flip_labels.py            # all BTCUSDT + ETHUSDT files
    python3 flip_labels.py ETHUSDT    # only ETHUSDT files
"""
import os
import sys
import time
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parent
PROCESSED = PROJECT_ROOT / "data" / "processed"
PATTERNS = ["*_toxicity_features_2023-*.parquet",
            "*_toxicity_features_v2_2023-*.parquet"]

ADVERSE_EXPR = ("((future_mid - book_mid) / book_mid) * "
                "(CASE WHEN is_buyer_maker THEN -1.0 ELSE 1.0 END) * 10000.0")


def find_files(symbols):
    files = []
    for pat in PATTERNS:
        files += sorted(PROCESSED.glob(pat))
    if symbols:
        files = [f for f in files if f.stem.split("_")[0] in symbols]
    return sorted(set(files))


def continuation_check(con, path):
    """Sanity check on is_buyer_maker itself.

    Canonical order flow: a taker BUY (is_buyer_maker = False) is followed,
    on average, by a price move UP (positive bps). If the data shows the
    opposite, the side field itself is inverted -> do NOT flip labels.
    """
    rows = con.execute(f"""
        SELECT is_buyer_maker, COUNT(*) AS n,
               AVG((future_mid - book_mid) / book_mid) * 10000.0 AS move_bps
        FROM read_parquet('{path}')
        WHERE future_mid IS NOT NULL AND book_mid IS NOT NULL
        GROUP BY 1 ORDER BY 1
    """).fetchall()
    print(f"  [continuation check] {path.name}:")
    for ibm, n, mv in rows:
        print(f"    is_buyer_maker={ibm}: n={n:,}  mean move {mv:+.4f} bps")
    flags = {bool(r[0]): float(r[2]) for r in rows}
    if set(flags) != {True, False}:
        print("  ABORT: one side group is empty - send this output back.")
        return "ABORT"
    if flags[False] > 0 and flags[True] < 0:
        print("  -> continuation OK (taker buys followed by rising price).")
        return "OK"
    print("  ABORT: continuation INVERTED - is_buyer_maker looks flipped.")
    print("  Do NOT flip labels; the data loader needs the fix instead.")
    return "ABORT"


def label_check(con, path):
    """Is is_toxic already canonical in this file?

    Canonical: is_toxic=1 carries HIGHER mean adverse cost (maker loses).
    Returns 'ALREADY_CANONICAL' or 'NEEDS_FLIP'.
    """
    rows = con.execute(f"""
        SELECT is_toxic, COUNT(*) AS n,
               AVG({ADVERSE_EXPR}) AS adv_bps
        FROM read_parquet('{path}')
        WHERE future_mid IS NOT NULL AND book_mid IS NOT NULL AND is_toxic IS NOT NULL
        GROUP BY 1 ORDER BY 1
    """).fetchall()
    if len(rows) != 2:
        print(f"  [label check] {path.name}: unexpected groups {rows} - ABORT.")
        return "ABORT"
    lab = {int(r[0]): (int(r[1]), float(r[2])) for r in rows}
    n1, adv1 = lab[1]
    n0, adv0 = lab[0]
    share = 100.0 * n1 / max(n0 + n1, 1)
    print(f"  [label check] {path.name}:")
    print(f"    is_toxic=0: n={n0:,}  mean adverse {adv0:+.4f} bps")
    print(f"    is_toxic=1: n={n1:,}  mean adverse {adv1:+.4f} bps  (base {share:.2f}%)")
    if adv1 > adv0:
        print("    -> already CANONICAL, no flip needed.")
        return "ALREADY_CANONICAL"
    print("    -> REVERSED convention confirmed, will flip.")
    return "NEEDS_FLIP"


def flip_file(con, path):
    """Rewrite the parquet with is_toxic flipped, via a validated tmp file."""
    before = con.execute(f"""
        SELECT SUM(CASE WHEN is_toxic = 1 THEN 1 ELSE 0 END) AS n1,
               SUM(CASE WHEN is_toxic = 0 THEN 1 ELSE 0 END) AS n0
        FROM read_parquet('{path}')
    """).fetchone()
    n1_before, n0_before = int(before[0]), int(before[1])
    if n0_before <= 0 or n1_before <= 0:
        print(f"  ABORT: {path.name}: degenerate label counts {before}.")
        return False

    tmp = path.with_suffix(".parquet.tmp")
    t0 = time.time()
    con.execute(f"""
        COPY (
            SELECT * REPLACE (1 - CAST(is_toxic AS INTEGER) AS is_toxic)
            FROM read_parquet('{path}')
        ) TO '{tmp}' (FORMAT PARQUET, COMPRESSION ZSTD)
    """)

    after = con.execute(f"""
        SELECT SUM(CASE WHEN is_toxic = 1 THEN 1 ELSE 0 END) AS n1,
               SUM(CASE WHEN is_toxic = 0 THEN 1 ELSE 0 END) AS n0,
               COUNT(*) AS ntot
        FROM read_parquet('{tmp}')
    """).fetchone()
    n1_after, n0_after, ntot = int(after[0]), int(after[1]), int(after[2])

    ok = (n1_after == n0_before and n0_after == n1_before
          and ntot == n1_before + n0_before)
    if not ok:
        print(f"  ABORT: {path.name}: flip validation failed "
              f"(before 1={n1_before:,} 0={n0_before:,}; after 1={n1_after:,} 0={n0_after:,}).")
        tmp.unlink(missing_ok=True)
        return False

    os.replace(tmp, path)
    print(f"  [FLIPPED] {path.name}: {ntot:,} rows, is_toxic 1: {n1_before:,} -> {n1_after:,} "
          f"({time.time() - t0:.1f}s)")
    return True


def main():
    symbols = set(a.upper() for a in sys.argv[1:])
    files = find_files(symbols)
    if not files:
        print(f"No parquet files matching {PATTERNS} under {PROCESSED}")
        return
    print(f"=== flip_labels.py: {len(files)} file(s) under {PROCESSED} ===\n")

    con = duckdb.connect()
    flipped, skipped, aborted = 0, 0, 0
    for path in files:
        print(f"--- {path.name} ---")
        if continuation_check(con, path) != "OK":
            aborted += 1
            break
        verdict = label_check(con, path)
        if verdict == "ABORT":
            aborted += 1
            break
        if verdict == "ALREADY_CANONICAL":
            skipped += 1
            continue
        if flip_file(con, path):
            flipped += 1
        else:
            aborted += 1
            break
        print()

    print(f"\n=== done: flipped {flipped}, already canonical {skipped}, aborted {aborted} ===")
    if flipped:
        print("Next steps:")
        print("  python3 src/execution_simulator_v2.py   # expect SIGN AUDIT -> OK CANONICAL,")
        print("                                          # OOS AUC vs canonical labels, fresh PnL tables")
        print("  # then update HYPOTHESIS.md on the new numbers (I will do it with you)")


if __name__ == "__main__":
    main()
