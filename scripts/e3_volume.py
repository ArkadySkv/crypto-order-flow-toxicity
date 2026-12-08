#!/usr/bin/env python3
# E3: liquidity proxy (month volume) vs 1m-sig count. EXPLORATORY, n<=16.
import sys, glob
sys.path.insert(0, "src")
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from data_paths import month_volume

out = open("results/e3_volume_20261208.txt", "w")
def w(*a):
    s = " ".join(map(str, a)); print(s); out.write(s + "\n")

rows = []
for f in sorted(glob.glob("results/h5_spectral_*USDT_*_p199_*.csv")):
    p = f.split("/")[-1].split("_"); sym, mon = p[2], p[3]
    df = pd.read_csv(f)
    r = df[(df.variant == "resid") & (df.level == "1m") & df.j.between(1, 6)]
    sig = int((r.q_holm < 0.05).sum())
    try:
        vol = month_volume(sym, mon)
    except Exception as e:
        vol = np.nan; print(f"[skip vol] {sym} {mon}: {e}")
    rows.append(dict(symbol=sym, month=mon, sig1m=sig, vol=vol))
t = pd.DataFrame(rows)
w(t.to_string(index=False))
t2 = t.dropna()
rho, pval = spearmanr(t2.vol, t2.sig1m)
w(f"\nSpearman(vol, sig_1m) over {len(t2)}/{len(t)} symbol-months: rho={rho:.3f}, p={pval:.3f}")
w("NOTE: n<=16, exploratory; sig regime-confounded (E1) — descriptive only.")
out.close()
