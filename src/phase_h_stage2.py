#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import json
import numpy as np
import duckdb

THR = json.load(open("data/processed/phase_h_freeze.json"))["vpin_q30_threshold"]
IS = ["2023-10", "2023-11", "2023-12", "2024-01", "2024-02", "2024-03"]
SAMPLE = "hash(transact_time) % 20 = 0"
SYMBOL = "ETHUSDT"

CAND_EXPRS = {
    "intensity_60s":
        "COUNT(*) OVER (ORDER BY transact_time RANGE BETWEEN 60000 PRECEDING AND CURRENT ROW)",
    "avg_qty_100":
        "AVG(quantity) OVER (ORDER BY transact_time ROWS BETWEEN 99 PRECEDING AND CURRENT ROW)",
    "log_gap_ms":
        "ln(greatest(transact_time - LAG(transact_time) OVER (ORDER BY transact_time), 1))",
}

con = duckdb.connect()
con.execute("SET memory_limit='4GB'")
con.execute("SET temp_directory='data/tmp'")

def load_month(m):
    exprs = ", ".join(f"({e}) AS {k}" for k, e in CAND_EXPRS.items())
    rows = con.execute(f"""
        SELECT is_toxic::INT AS y,
               (vpin_approx < {THR})::INT AS vpin_bin,
               {exprs}
        FROM read_parquet('data/processed/{SYMBOL}_toxicity_features_v2t_{m}.parquet')
        WHERE {SAMPLE} AND vpin_approx IS NOT NULL
        ORDER BY transact_time""").fetchnumpy()
    return rows

def auc(y, s):
    y, s = np.asarray(y), np.asarray(s, dtype=float)
    order = np.argsort(s, kind="mergesort")
    ss, yy = s[order], y[order]
    ranks = np.empty(len(s))
    i = 0
    while i < len(ss):
        j = i
        while j + 1 < len(ss) and ss[j + 1] == ss[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    n1, n0 = yy.sum(), (1 - yy).sum()
    if n1 == 0 or n0 == 0:
        return float("nan")
    return (ranks[yy == 1].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0)

def fit_logit(X, y, iters=30):
    X = np.column_stack([np.ones(len(y))] + X)
    b = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-(X @ b)))
        g = X.T @ (y - p)
        H = (X.T * (p * (1 - p))) @ X + 1e-6 * np.eye(X.shape[1])
        step = np.linalg.solve(H, g)
        b += step
        if np.max(np.abs(step)) < 1e-8:
            break
    return b

def predict(b, X):
    X = np.column_stack([np.ones(len(X[0]))] + list(X))
    return 1.0 / (1.0 + np.exp(-(X @ b)))

def col(d, k):
    v = np.asarray(d[k], dtype=float)
    return v[~np.isnan(v)] if k != "y" and k != "vpin_bin" else v

print(f"=== candidate IC (thr={THR:.6g}) ===")
per_month = {}
for m in IS:
    d = load_month(m)
    y = np.asarray(d["y"])
    per_month[m] = d
    ics = {}
    for k in CAND_EXPRS:
        v = np.asarray(d[k], dtype=float)
        ok = ~np.isnan(v)
        s, yy = v[ok], y[ok]
        ics[k] = auc(yy, s)  # AUC -> IC: (2*AUC - 1)
    print(f"{m}: " + " ".join(f"{k}={2*v-1:+.3f}" for k, v in ics.items()))

surv = []
for k in CAND_EXPRS:
    vals = [2 * auc(np.asarray(per_month[m]["y"]), np.asarray(per_month[m][k], dtype=float)[
        ~np.isnan(np.asarray(per_month[m][k], dtype=float))]) - 1
        if not np.all(np.isnan(np.asarray(per_month[m][k], dtype=float))) else np.nan for m in IS]
    vv = [v for v in vals if not np.isnan(v)]
    med = float(np.median(vv)) if vv else np.nan
    n_pos = sum(v > 0 for v in vv)
    stable = max(n_pos, len(vv) - n_pos) >= len(vv) - 1
    ok_mag = abs(med) >= 0.01
    print(f"{k:14s}: med={med:+.4f} stable={'Y' if stable else 'N'} mag={'Y' if ok_mag else 'N'}")
    if stable and ok_mag:
        surv.append(k)
print(f"candidates after gates: {surv}")

# --- 2) walk-forward: base (vpin_bin) vs base+candid ---
print("\n=== walk-forward (train = expanding, val = sleduyuschiy month(s)) ===")
folds = list(range(2, 6))   # val: 2023-12 .. 2024-03
base_a, full_a, upl = [], [], []
for i in folds:
    tr_m, va_m = IS[:i], IS[i]
    def pack(d, feats):
        y = np.asarray(d["y"], dtype=float)
        X = [np.asarray(d["vpin_bin"], dtype=float)] + \
            [np.asarray(d[k], dtype=float) for k in feats]
        ok = np.all([~np.isnan(x) for x in X], axis=0)
        return y[ok], [x[ok] for x in X]
    yt, Xt = pack(per_month[tr_m[-1]] if False else {k: np.concatenate(
        [np.asarray(per_month[m][k], dtype=float) for m in tr_m]) for k in
        ["y", "vpin_bin"] + surv}, ["vpin_bin"] + surv)
    yv, Xv = pack(per_month[va_m], ["vpin_bin"] + surv)
    b_base = fit_logit([Xt[0]], yt)
    b_full = fit_logit(Xt, yt)
    a0 = auc(yv, predict(b_base, [Xv[0]]))
    a1 = auc(yv, predict(b_full, Xv))
    base_a.append(a0); full_a.append(a1); upl.append(a1 - a0)
    print(f"val={va_m}: base AUC={a0:.4f}, full AUC={a1:.4f}, uplift={a1-a0:+.4f} (n_val={len(yv):,})")
print(f"\nmean uplift: {np.nanmean(upl):+.4f} (gate 0.002)")

json.dump({"survivors_stage1": ["vpin_approx(binned,q30)"],
           "candidates_passed_ic": surv,
           "walk_forward": {"val_months": IS[2:], "base_auc": base_a,
                            "full_auc": full_a, "uplift": upl}},
          open("data/processed/phase_h_stage2.json", "w"), indent=2)
print("-> data/processed/phase_h_stage2.json")
