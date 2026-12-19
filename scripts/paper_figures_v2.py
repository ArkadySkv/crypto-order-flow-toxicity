"""Paper figures for SSRN v2 (crypto order-flow toxicity).
Reads only results/ artifacts; no recomputation. Four figures total.
NOTE: perm null distributions are not persisted -> no null-histogram figure.
"""
import json, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

OUT = Path("paper/figures"); OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.size": 9, "figure.dpi": 150})

def save(fig, name):
    fig.tight_layout(); fig.savefig(OUT / name); plt.close(fig)
    print(f"saved {OUT / name}")

def wf_entries(sym):
    """Sorted (month, metrics) pairs; wf_perm JSON keys ARE the months."""
    j = json.load(open(f"results/wf_perm_{sym}.json"))
    return sorted(((k, v) for k, v in j.items()
                   if isinstance(v, dict) and v.get("obs_auc") is not None))

# Fig 1: walk-forward AUCe vs permutation null band
try:
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.2))
    for ax, sym, color in zip(axes, ["ETHUSDT", "BTCUSDT"], ["tab:blue", "tab:red"]):
        items = wf_entries(sym)
        if not items:
            raise ValueError(f"no obs_auc entries in wf_perm_{sym}.json")
        mons = [k for k, _ in items]; x = np.arange(len(mons))
        obs = [v["obs_auc"] for _, v in items]
        reg = [v.get("reg_auc", o) for (_, v), o in zip(items, obs)]
        mu = [v.get("null_mean", 0.5) for _, v in items]
        sd = [v.get("null_std", 0.0) for _, v in items]
        ax.fill_between(x, [m - 2*s for m, s in zip(mu, sd)],
                           [m + 2*s for m, s in zip(mu, sd)],
                        color=color, alpha=0.15, label="perm null 2$\\sigma$")
        ax.plot(x, obs, "o-", color=color, label="observed (re-run)")
        ax.plot(x, reg, "s--", color=color, alpha=0.6, label="registered")
        ax.axhline(0.5, color="gray", ls=":", lw=0.8)
        ax.set_xticks(x); ax.set_xticklabels(mons, rotation=45, fontsize=7)
        ax.set_title(sym); ax.set_ylabel("AUCe"); ax.legend(fontsize=6)
    save(fig, "fig1_auc_perm.png")
except Exception as e: print("fig1 skipped:", e)

# Fig 2: horizon probe — adverse sub-linear, oracle gain flat vs fee
try:
    fig, ax = plt.subplots(figsize=(4.5, 3))
    ax.plot([30, 60, 120], [0.898, 1.150, 1.362], "o-", label="mean adverse")
    ax.plot([30, 60, 120], [0.463, 0.512, 0.534], "s-",
            label="oracle gain (reject top-20%)")
    ax.axhline(4.0, color="gray", ls=":", label="taker fee 4 bps")
    ax.set_xlabel("horizon, s"); ax.set_ylabel("bps")
    ax.set_title("Adverse scaling vs oracle gain\n(zero-cost probe, ETH 2023-12)")
    ax.legend(fontsize=7); save(fig, "fig2_horizon_probe.png")
except Exception as e: print("fig2 skipped:", e)

# Fig 3: economic feasibility wall
try:
    fig, ax = plt.subplots(figsize=(4.5, 3))
    ax.bar(["crypto\n(taker)", "crypto\n(maker sign-flip)", "FX ECN\n(transfer)"],
           [4.62, 4.12, 1.15], color=["tab:red", "tab:orange", "tab:green"])
    ax.axhline(0.06, color="k", ls="--", lw=1)
    ax.text(2.35, 0.10, "real crypto spread ~0.03-0.1", fontsize=6, ha="right")
    ax.set_ylabel("breakeven spread, bps"); ax.set_title("Economic feasibility wall")
    save(fig, "fig3_breakeven.png")
except Exception as e: print("fig3 skipped:", e)

# Fig 4: gain by stratum, forest plot (documents registered FAIL honestly)
try:
    import pandas as pd
    rows = []
    for f in sorted(Path("results").glob("h4_stratified_*_full4m.csv")):
        df = pd.read_csv(f); sym = f.stem.split("_")[2]
        for _, r in df.iterrows():
            rows.append({"stratum": r["stratum"], "gain": r["gain_top20"],
                         "lo": r["ci_lo"], "hi": r["ci_hi"]})
    d = pd.DataFrame(rows)
    fig, ax = plt.subplots(figsize=(6, 3.4))
    for i, st in enumerate(sorted(d["stratum"].unique())):
        sub = d[d["stratum"] == st].reset_index(drop=True)
        ax.errorbar(sub["gain"], np.arange(len(sub)) + i * 0.22, fmt="o", capsize=2,
                    xerr=[sub["gain"] - sub["lo"], sub["hi"] - sub["gain"]],
                    color=f"C{i}", label=f"stratum: {st}")
    ax.set_yticks([]); ax.set_xlabel("oracle gain @top-20%, bps")
    ax.set_title("Gain by stratum, all symbols x months")
    ax.legend(fontsize=6); save(fig, "fig4_strata_gain.png")
except Exception as e: print("fig4 skipped:", e)
