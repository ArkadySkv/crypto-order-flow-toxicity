"""Recompute Holm q from raw p in h5_spectral CSVs. FIX #388: family is
(month, level) — 6 verdict scales per month-level cell, matching the
registered criterion and the in-script #381 Holm (run_month is per-month).
v1 bug: grouped by level across ALL months (m=60) -> multipliers x60 ->
q >= 0.3 everywhere -> spurious 0/10 PASS."""
import sys, numpy as np, pandas as pd
for f in sys.argv[1:]:
    df = pd.read_csv(f)
    m_ = (df["variant"] == "resid") & df["j"].between(1, 6)
    for (mo, lvl), g in df[m_].groupby(["month", "level"]):
        idx = g.index
        ps = df.loc[idx, "p"].to_numpy(); m = len(ps)
        order = np.argsort(ps); q = np.empty(m); run = 0.0
        for r, i2 in enumerate(order):
            run = max(run, ps[i2] * (m - r)); q[i2] = run
        df.loc[idx, "q_holm"] = q
    df.to_csv(f, index=False)
    print(f"q recomputed (Holm per month x level, m=6): {f}")
