#!/usr/bin/env python3
"""check_sign_convention.py — standalone sign-convention audit for
existing feature parquets (2026-12-03).

Replicates the inline [DIAGNOSTIC] sign check from toxicity_features.py
(section 2) verbatim, but reads already-built parquets — no feature
rebuild. Used to validate the three legacy months (2023-07/08/09) that
skipped build-time diagnostics before they enter the 9-fold walk-forward.

CANONICAL: toxic trades move the mid in the AGGRESSOR direction
(dir_move_bps > 0 for is_toxic = 1).
"""

import sys
from pathlib import Path

import duckdb

con = duckdb.connect()

FILES = [
    "data/processed/BTCUSDT_toxicity_features_2023-07.parquet",
    "data/processed/BTCUSDT_toxicity_features_2023-08.parquet",
    "data/processed/BTCUSDT_toxicity_features_2023-09.parquet",
]

verdicts = []
for path in FILES:
    p = Path(path)
    if not p.exists():
        print(f"[MISS] {p} — not found, check the path")
        verdicts.append(None)
        continue
    df = con.execute(f"""
        SELECT
            is_toxic,
            COUNT(*) AS cnt,
            AVG(CASE WHEN is_buyer_maker THEN -1.0 ELSE 1.0 END
                * (future_mid - book_mid) / book_mid * 1e4) AS dir_move_bps
        FROM read_parquet('{p}')
        GROUP BY is_toxic
        ORDER BY is_toxic
    """).fetchdf()
    m1 = df.loc[df["is_toxic"] == 1, "dir_move_bps"]
    m1 = float(m1.iloc[0]) if len(m1) else float("nan")
    if m1 > 0:
        verdict = "CANONICAL"
        print(f"[OK] {p.name}: toxic trades move +{m1:.4f} bps in aggressor "
              f"direction -> CANONICAL adverse-selection sign.")
    else:
        verdict = "REVERSAL"
        print(f"[!!] {p.name}: toxic trades move {m1:.4f} bps in aggressor "
              f"direction -> REVERSAL convention detected. These files must NOT "
              f"enter the same walk-forward pool as CANONICAL months.")
    df["dir_move_bps"] = df["dir_move_bps"].round(5)
    print("     by label:")
    print(df.to_string(index=False))
    verdicts.append(verdict)

ok = sum(v == "CANONICAL" for v in verdicts if v is not None)
print(f"\nSummary: {ok}/{len(verdicts)} CANONICAL. "
      f"Only months with CANONICAL verdicts go into the 9-fold.")
sys.exit(0 if ok == len(verdicts) else 1)

