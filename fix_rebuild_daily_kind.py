#!/usr/bin/env python3
"""fix_rebuild_daily_kind.py — patch src/data_loader.py (2026-12-03, hotfix 3).

Problem: rebuild_daily uses `kind` (convert_csv_to_parquet(..., kind),
validate_parquet(..., kind)) but never receives it — its signature only
has `kind_url`. The function was never executed before the coverage gate
started routing months into it, so the latent NameError surfaced today:
every daily conversion fails, months built via daily fallback return
"no daily files available".

Fix: change the signature to accept `kind` and compute kind_url inside;
update both call sites (rebuild_from_source fallback, fetch_interval
coverage-gate rebuild) to pass `kind`.

Idempotent: safe to run twice. Aborts without writing if any anchor is
not found or matches more than once. Creates a timestamped backup.
"""

import ast
import re
import shutil
import sys
import time
from pathlib import Path

SRC = Path("src/data_loader.py")

SIG_OLD = "def rebuild_daily(symbol, kind_url, month, out_parquet):"
SIG_NEW = ('def rebuild_daily(symbol, kind, month, out_parquet):\n'
           '    kind_url = "aggTrades" if kind == "trades" else "bookTicker"')

CALL1_OLD = "return rebuild_daily(symbol, kind_url, month, out_parquet)"
CALL1_NEW = "return rebuild_daily(symbol, kind, month, out_parquet)"

CALL2_OLD = '''    kind_url = "aggTrades" if kind == "trades" else "bookTicker"
    msg = rebuild_daily(symbol, kind_url, month, out_parquet)'''
CALL2_NEW = "    msg = rebuild_daily(symbol, kind, month, out_parquet)"


def main():
    if not SRC.exists():
        sys.exit(f"ABORT: {SRC} not found (run from the project root).")
    text = SRC.read_text(encoding="utf-8")

    if CALL2_NEW in text and SIG_NEW in text:
        print("Hotfix already applied — nothing to do.")
        return

    n = text.count(SIG_OLD)
    if n != 1:
        sys.exit(f"ABORT: rebuild_daily signature matched {n} times. No changes written.")
    print("  [OK] rebuild_daily signature -> accepts kind, computes kind_url")
    text = text.replace(SIG_OLD, SIG_NEW, 1)

    n = text.count(CALL1_OLD)
    if n != 1:
        sys.exit(f"ABORT: rebuild_from_source fallback call matched {n} times. "
                 f"No changes written.")
    print("  [OK] rebuild_from_source fallback call -> passes kind")
    text = text.replace(CALL1_OLD, CALL1_NEW, 1)

    n = text.count(CALL2_OLD)
    if n != 1:
        sys.exit(f"ABORT: fetch_interval coverage-gate call matched {n} times. "
                 f"No changes written.")
    print("  [OK] fetch_interval coverage-gate call -> passes kind")
    text = text.replace(CALL2_OLD, CALL2_NEW, 1)

    try:
        ast.parse(text)
    except SyntaxError as e:
        sys.exit(f"ABORT: patched file does not parse ({e}). No changes written.")

    backup = SRC.with_suffix(f".py.bak-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.copy2(SRC, backup)
    SRC.write_text(text, encoding="utf-8")
    print(f"\nDone. Patched {SRC}, backup at {backup}")
    print("Next: kill the current runs, restart. Already-downloaded daily zips are reused.")


if __name__ == "__main__":
    main()

