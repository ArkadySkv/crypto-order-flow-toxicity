#!/usr/bin/env python3
"""fix_month_span_ok.py — patch src/data_loader.py (2026-12-03, hotfix 2).

Problem: month_span_ok hard-coded the timestamp column as
"transact_time" for books and "ts" for trades. The actual trades schema
has NO "ts" column (it is transact_time there too), so the coverage gate
crashed with duckdb.BinderException on every trades month and killed the
ingestion run.

Fix: detect the timestamp column from the actual parquet schema
(transact_time -> ts -> timestamp, whichever exists). No more assumptions.

Idempotent: safe to run twice. Aborts without writing if the anchor is
not found or matches more than once. Creates a timestamped backup.
"""

import ast
import re
import shutil
import sys
import time
from pathlib import Path

SRC = Path("src/data_loader.py")

OLD_FN = '''def month_span_ok(path, kind, month):
    """Coverage gate: the timestamp span must cover ~90% of the month's
    days. Catches truncated months that are still structurally valid
    parquet (the 'one-day month' class of failures)."""
    tscol = "transact_time" if kind == "book" else "ts"
    year, mon = int(month[:4]), int(month[5:7])
    n_days = calendar.monthrange(year, mon)[1]
    con = duckdb.connect()
    try:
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
'''

NEW_FN = '''def month_span_ok(path, kind, month):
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
'''


def main():
    if not SRC.exists():
        sys.exit(f"ABORT: {SRC} not found (run from the project root).")
    text = SRC.read_text(encoding="utf-8")

    if "timestamp column is DETECTED" in text:
        print("Hotfix already applied — nothing to do.")
        return

    n = text.count(OLD_FN)
    if n != 1:
        sys.exit(f"ABORT: month_span_ok body matched {n} times (need exactly 1). "
                 f"No changes written. Send me `sed -n` output around the function.")
    print("  [OK] month_span_ok located")

    text = text.replace(OLD_FN, NEW_FN, 1)

    try:
        ast.parse(text)
    except SyntaxError as e:
        sys.exit(f"ABORT: patched file does not parse ({e}). No changes written.")

    backup = SRC.with_suffix(f".py.bak-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.copy2(SRC, backup)
    SRC.write_text(text, encoding="utf-8")
    print(f"\nDone. Patched {SRC}, backup at {backup}")


if __name__ == "__main__":
    main()

