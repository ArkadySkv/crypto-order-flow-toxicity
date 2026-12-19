#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import json
import numpy as np
import duckdb

IS = ["2023-10","2023-11","2023-12","2024-01","2024-02","2024-03"]
SAMPLE = "hash(transact_time) % 20 = 0"
INTENS = ("COUNT(*) OVER (ORDER BY transact_time "
          "RANGE BETWEEN 60000 PRECEDING AND CURRENT ROW)")

con = duckdb.connect()
con.execute("SET memory_limit='4GB'")
con.execute("SET temp_directory='data/tmp'")

qs = []
for m in IS:
    q = con.execute(f"""SELECT quantile_cont(vpin_approx, 0.9)
        FROM read_parquet('data/processed/ETHUSDT_toxicity_features_v2t_{m}.parquet')
        WHERE vpin_approx IS NOT NULL""").fetchone()[0]
    qs.append(q)
    print(f"{m}: vpin q90 = {q:.6g}")
Q90 = float(np.median(qs))
print(f"frozen upper threshold q90: {Q90:.6g}\n")

months = {}
for m in IS:
    rows = con.execute(f"""
        SELECT is_toxic::INT AS y, vpin_approx AS vpin, ({INTENS}) AS intensity
        FROM read_parquet('data/processed/ETHUSDT_toxicity_features_v2t_{m}.parquet')
        WHERE {SAMPLE} AND vpin_approx IS NOT NULL
        ORDER BY transact_time""").fetchnumpy()
    months[m] = rows
    print(f"{m}: n={len(rows['y']):,}")

def arr(d, k): return np.asarray(d[k], dtype=float)

def auc(y, s):
    y, s = np.asarray(y, dtype=float), np.asarray(s, dtype=float)
    order = np.argsort(s, kind="mergesort")
    ss, yy = s[order], y[order]
    ranks = np.empty(len(ss)); i = 0
    while i < len(ss):
        j = i
        while j + 1 < len(ss) and ss[j+1] == ss[i]: j += 1
        ranks[i:j+1] = (i+j)/2.0 + 1.0
        i = j + 1
    n1, n0 = yy.sum(), (1-yy).sum()
    if n1 == 0 or n0 == 0: return float("nan")
    return (ranks[yy==1].sum() - n1*(n1+1)/2.0) / (n1*n0)

def fit_logit(X, y, iters=50):
    X = np.column_stack([np.ones(len(y))] + X)
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1/(1+np.exp(-(X@b)))
        g = X.T @ (y - p)
        H = (X.T * (p*(1-p))) @ X + 1e-6*np.eye(X.shape[1])
        step = np.linalg.solve(H, g)
        b += step
        if np.max(np.abs(step)) < 1e-8: break
    return b

def predict(b, X):
    X = np.column_stack([np.ones(len(X[0]))] + list(X))
    return 1/(1+np.exp(-(X@b)))

VARIANTS = {
    "A vpin_hi":  lambda d: [arr(d,"vpin") > Q90],
    "B vpin_raw": lambda d: [arr(d,"vpin")],
    "C intensity":lambda d: [arr(d,"intensity")],
    "A+C":        lambda d: [(arr(d,"vpin") > Q90), arr(d,"intensity")],
    "B+C":        lambda d: [arr(d,"vpin"), arr(d,"intensity")],
}

print("\n=== walk-forward (expanding) ===")
res = {k: [] for k in VARIANTS}
for i in range(2, 6):
    tr_m, va_m = IS[:i], IS[i]
    tr = {k: np.concatenate([arr(months[m], k) for m in tr_m])
          for k in ("y","vpin","intensity")}
    yv, va = arr(months[va_m],"y"), months[va_m]
    line = f"val={va_m}:"
    for name, fx in VARIANTS.items():
        b = fit_logit(fx(tr), tr["y"])
        a = auc(yv, predict(b, fx(va)))
        res[name].append(a)
        line += f"  {name}={a:.4f}"
    print(line)

print("\n=== srednie po fold(s) ===")
for name, vals in res.items():
    print(f"{name:12s}: mean AUC={np.nanmean(vals):.4f} "
          f"(folds: {' '.join(f'{v:.4f}' for v in vals)})")
best_single = max(np.nanmean(res[k]) for k in ("A vpin_hi","B vpin_raw","C intensity"))
for combo in ("A+C","B+C"):
    u = np.nanmean(res[combo]) - best_single
    print(f"uplift {combo} vs best single: {u:+.4f} (gate 0.002)")

json.dump({"q90_threshold": Q90,
           "variants_mean_auc": {k: float(np.nanmean(v)) for k, v in res.items()},
           "folds": {k: [float(x) for x in v] for k, v in res.items()}},
          open("data/processed/phase_h_stage2b.json","w"), indent=2)
print("-> data/processed/phase_h_stage2b.json")
