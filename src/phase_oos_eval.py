#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import json
import numpy as np
import duckdb
from pathlib import Path

IS = ["2023-10","2023-11","2023-12","2024-01","2024-02","2024-03"]
SAMPLE = "hash(transact_time) % 20 = 0"

con = duckdb.connect()
con.execute("SET memory_limit='4GB'")
con.execute("SET temp_directory='data/tmp'")

tr = con.execute(f"""
    SELECT is_toxic::INT AS y, vpin_approx AS x
    FROM ({' UNION ALL '.join(
        f"SELECT is_toxic, vpin_approx, transact_time FROM read_parquet("
        f"'data/processed/ETHUSDT_toxicity_features_v2t_{m}.parquet')" for m in IS)})
    WHERE {SAMPLE} AND vpin_approx IS NOT NULL
    ORDER BY transact_time""").fetchnumpy()
X = np.column_stack([np.ones(len(tr["y"])), np.asarray(tr["x"], float)])
y = np.asarray(tr["y"], float)
b = np.zeros(2)
for _ in range(50):
    p = 1/(1+np.exp(-(X@b)))
    g = X.T @ (y - p)
    H = (X.T*(p*(1-p)))@X + 1e-6*np.eye(2)
    step = np.linalg.solve(H, g); b += step
    if np.max(np.abs(step)) < 1e-8: break
print(f"frozen coefficients: intercept={b[0]:+.4f}, slope(vpin)={b[1]:+.4f}")

def auc(yv, s):
    yv, s = np.asarray(yv, float), np.asarray(s, float)
    order = np.argsort(s, kind="mergesort")
    ss, yy = s[order], yv[order]
    ranks = np.empty(len(ss)); i = 0
    while i < len(ss):
        j = i
        while j+1 < len(ss) and ss[j+1] == ss[i]: j += 1
        ranks[i:j+1] = (i+j)/2.0 + 1.0
        i = j+1
    n1, n0 = yy.sum(), (1-yy).sum()
    return float((ranks[yy==1].sum()-n1*(n1+1)/2)/(n1*n0))

out = []
for p in sorted(Path("data/processed").glob("ETHUSDT_toxicity_features_v2t_*.parquet")):
    m = p.stem.replace("ETHUSDT_toxicity_features_v2t_", "")
    if m in IS: continue
    d = con.execute(f"""
        SELECT is_toxic::INT AS y, vpin_approx AS x
        FROM read_parquet('{p}')
        WHERE {SAMPLE} AND vpin_approx IS NOT NULL""").fetchnumpy()
    xv = np.asarray(d["x"], float); yv = np.asarray(d["y"], float)
    s = 1/(1+np.exp(-(b[0]+b[1]*xv)))
    a = auc(yv, s)
    out.append({"month": m, "n": int(len(yv)), "base_rate": float(yv.mean()), "auc": a})
    print(f"OOS {m}: n={len(yv):,} base={yv.mean():.3f} AUC={a:.4f}")

Path("data/processed/phase_oos_eval.json").write_text(json.dumps(
    {"coef": list(b), "oos": out}, indent=2))
if out:
    aa = [o["auc"] for o in out]
    print(f"\nmean OOS AUC: {np.mean(aa):.4f} over {len(aa)} months "
          f"(IS reference: 0.5153)")
print("-> data/processed/phase_oos_eval.json")
