#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import json
import numpy as np
import duckdb
from pathlib import Path

N_PERM, SAMPLE = 200, "hash(transact_time) % 20 = 0"
rng = np.random.default_rng(506)

con = duckdb.connect()
con.execute("SET memory_limit='4GB'")
con.execute("SET temp_directory='data/tmp'")

def auc(y, s):
    o = np.argsort(s, kind="mergesort")
    ss, yy = s[o], y[o]
    ranks = np.empty(len(ss)); i = 0
    while i < len(ss):
        j = i
        while j+1 < len(ss) and ss[j+1] == ss[i]: j += 1
        ranks[i:j+1] = (i+j)/2.0 + 1.0
        i = j+1
    n1 = yy.sum(); n0 = len(yy) - n1
    return (ranks[yy==1].sum() - n1*(n1+1)/2) / (n1*n0)

results = {}
for p in sorted(Path("data/processed").glob("ETHUSDT_toxicity_features_v2t_*.parquet")):
    m = p.stem.replace("ETHUSDT_toxicity_features_v2t_", "")
    d = con.execute(f"""
        SELECT is_toxic::INT AS y, vpin_approx AS x
        FROM read_parquet('{p}')
        WHERE {SAMPLE} AND vpin_approx IS NOT NULL
        ORDER BY transact_time""").fetchnumpy()
    y = np.asarray(d["y"], float); x = np.asarray(d["x"], float)
    obs = auc(y, x)
    shift_min = len(x) // 30
    null = np.empty(N_PERM)
    for k in range(N_PERM):
        s = int(rng.integers(shift_min, len(x) - shift_min))
        null[k] = auc(y, np.roll(x, s))
    pval = float((null >= obs).mean())
    results[m] = {"obs_auc": round(obs, 5), "p_value": pval,
                  "null_mean": round(float(null.mean()), 5),
                  "null_std": round(float(null.std()), 5), "n": len(y)}
    print(f"{m}: obs={obs:.4f}  null={null.mean():.4f}±{null.std():.4f}  p={pval:.3f}")

Path("data/processed/phase_perm_test.json").write_text(json.dumps(results, indent=2))
below = [m for m, r in results.items() if r["p_value"] < 0.05]
print(f"\n{len(below)}/{len(results)} month(s) s p<0.05")
print("-> data/processed/phase_perm_test.json")
