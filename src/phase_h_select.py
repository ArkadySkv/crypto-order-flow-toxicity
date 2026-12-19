#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import json, statistics, sys
from pathlib import Path
import duckdb

SYMBOLS = sys.argv[1:] or ["ETHUSDT", "SOLUSDT", "DOGEUSDT"]
IS_MONTHS = ["2023-10", "2023-11", "2023-12", "2024-01", "2024-02", "2024-03"]
TH_IC = 0.01
RHO = 0.9

FEATURE_EXPRS = {
    "ofi": "ofi",
    "vpin_approx": "vpin_approx",
    "hour_utc": "(transact_time // 3600000) % 24",
}

con = duckdb.connect()
con.execute("SET memory_limit='4GB'")
con.execute("SET temp_directory='data/tmp'")

def cols_of(path):
    return {r[0] for r in con.execute(
        f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()}

def ic(con, path, expr):
    v = con.execute(f"""
        WITH s AS (
            SELECT ({expr}) AS f, is_toxic::INT AS y
            FROM read_parquet('{path}')
            WHERE ({expr}) IS NOT NULL AND hash(transact_time) % 20 = 0
        )
        SELECT corr(rf, y) FROM (
            SELECT percent_rank() OVER (ORDER BY f) AS rf, y FROM s)""").fetchone()[0]
    return None if v is None else float(v)

def rho(con, path, e1, e2):
    v = con.execute(f"""
        WITH s AS (
            SELECT ({e1}) AS a, ({e2}) AS b FROM read_parquet('{path}')
            WHERE ({e1}) IS NOT NULL AND ({e2}) IS NOT NULL
              AND hash(transact_time) % 20 = 0
        )
        SELECT corr(ra, rb) FROM (
            SELECT percent_rank() OVER (ORDER BY a) AS ra,
                   percent_rank() OVER (ORDER BY b) AS rb FROM s)""").fetchone()[0]
    return None if v is None else float(v)

def session_rates(con, path):
    try:
        return con.execute(f"""
            SELECT session, COUNT(*), 100.0*AVG(is_toxic::INT)
            FROM read_parquet('{path}') WHERE session IS NOT NULL
            GROUP BY 1 ORDER BY 1""").fetchall()
    except duckdb.BinderException:
        return []

results, feats_by_sym = {}, {}
for sym in SYMBOLS:
    ics = {f: [] for f in FEATURE_EXPRS}
    n_ok = 0
    for m in IS_MONTHS:
        p = Path(f"data/processed/{sym}_toxicity_features_v2t_{m}.parquet")
        if not p.exists():
            print(f"[MISS] {sym} {m}: no v2t (the master builds after the wave)")
            continue
        if sym not in feats_by_sym:
            avail = cols_of(str(p))
            feats_by_sym[sym] = {k: v for k, v in FEATURE_EXPRS.items()
                                 if k == "hour_utc" or k in avail}
            if "session" not in avail:
                print(f"[NOTE] {sym}: column(s) session net — table stavOK missing")
        ics = {k: v for k, v in ics.items() if k in feats_by_sym[sym]}
        for f, expr in feats_by_sym[sym].items():
            ics[f].append((m, ic(con, str(p), expr)))
        n_ok += 1
        sr = session_rates(con, str(p))
        if sr:
            print(f"[OK] {sym} {m}: " +
                  ", ".join(f"{s}={t:.1f}% (n={n:,})" for s, n, t in sr))
    results[sym] = ics
    if n_ok == 0:
        print(f"[---] {sym}: net ni odnogo IS-month(s) v2t")

print("\n=== IC po month(s) (Spearman, ~5% sample) ===")
survivors = {}
for sym in SYMBOLS:
    rep = Path(f"data/processed/{sym}_toxicity_features_v2t_{IS_MONTHS[0]}.parquet")
    passed = []
    for f, pairs in results[sym].items():
        vals = [v for _, v in pairs if v is not None]
        if len(vals) < 5:
            print(f"{sym:8s} {f:14s}: month(s) {len(vals)}/6 — vne vorot G1")
            continue
        med = statistics.median(vals)
        n_pos = sum(v > 0 for v in vals)
        stable = max(n_pos, len(vals) - n_pos) >= len(vals) - 1
        ok_mag = abs(med) >= TH_IC
        row = " ".join(f"{v:+.3f}" for _, v in pairs if v is not None)
        print(f"{sym:8s} {f:14s}: {row} | med={med:+.4f} "
              f"stable={'Y' if stable else 'N'} mag={'Y' if ok_mag else 'N'}")
        if stable and ok_mag:
            passed.append((f, feats_by_sym[sym][f], abs(med)))
    passed.sort(key=lambda x: -x[2])
    kept = []
    for f, expr, _ in passed:
        clash = any(abs(rho(con, str(rep), expr, e2)) > RHO for _, e2 in kept)
        if clash:
            print(f"  [G3] {sym} {f}: izbytochen (|rho|>{RHO}) — vybroshen")
        else:
            kept.append((f, expr))
    survivors[sym] = [f for f, _ in kept]
    print(f"  -> {sym}: survivors {survivors[sym]}")

Path("data/processed/phase_h_stage1.json").write_text(json.dumps(
    {"survivors": survivors,
     "ic": {s: {f: pairs for f, pairs in d.items()} for s, d in results.items()}},
    indent=2))
print("\nzamorozhennyy spisOK stage 1 -> data/processed/phase_h_stage1.json")
