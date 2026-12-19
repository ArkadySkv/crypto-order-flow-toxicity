#!/usr/bin/env python3
"""wf_perm_test — registered WF permutation null (design frozen 2026-12-18).
Null: circular shift of model preds within a test month. Labels in place;
autocorrelation preserved, signal<->outcome link broken. AUCe + gain@20.
Fast null: rank-based AUC (roll-invariant ranks) + roll-invariant quantile
mask, with EXACT-EQUIVALENCE GATE vs roc_auc_score on 3 real rolls.
Sources of truth (imported): walk_forward.SEED/.AUC_SAMPLE; REPRO_GATE_AUC
parsed from src/h4_stratified.py. REPRO gate: |obs-reg| <= AUC_TOL.
Usage: python3 src/wf_perm_test.py SYMBOL  ->  results/wf_perm_{SYMBOL}.json
"""
import json, re, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.metrics import roc_auc_score

SYMBOL = sys.argv[1] if len(sys.argv) > 1 else "SOLUSDT"
N_PERM, FRAC = 1000, 0.20

sys.path.insert(0, str(Path("src").resolve()))
from walk_forward import SEED as WF_SEED, AUC_SAMPLE  # noqa: E402

src = Path("src/h4_stratified.py").read_text()
m = re.search(r"REPRO_GATE_AUC\s*=\s*(\{[^}]*\})", src)
assert m, "REPRO_GATE_AUC not found in src/h4_stratified.py — abort (L4)"
REG_AUC = eval(m.group(1))
REPRO_GATE_AUC_BY_SYMBOL = {
    "SOLUSDT": {"2023-12": 0.6485, "2024-01": 0.6702, "2024-02": 0.7008, "2024-03": 0.6555},
    "ETHUSDT": {"2023-12": 0.7416, "2024-01": 0.7140, "2024-02": 0.7357, "2024-03": 0.6825},
    "BTCUSDT": {"2023-08": 0.8420, "2023-09": 0.8154, "2023-10": 0.7791, "2023-11": 0.7725,
                "2023-12": 0.7763, "2024-01": 0.7403, "2024-02": 0.7691, "2024-03": 0.7037},
}
if SYMBOL in REPRO_GATE_AUC_BY_SYMBOL:
    REPRO_GATE_AUC = dict(REPRO_GATE_AUC_BY_SYMBOL[SYMBOL])
    REG_AUC = REPRO_GATE_AUC

m2 = re.search(r"AUC_TOL\s*=\s*([\d.]+)", src)
TOL_AUC = float(m2.group(1)) if m2 else 0.01
m3 = re.search(r"SIGN_GATE_REF\s*=\s*(\{[^}]*\})", src)
SIGN_REF = eval(m3.group(1)) if m3 else {}

def gain20(adv, pred):
    kept = pred < np.quantile(pred, 1.0 - FRAC)
    return float(adv.mean() - adv[kept].mean())

def holm(ps):
    order = np.argsort(ps); mm = len(ps)
    out = np.empty(mm); runmax = 0.0
    for rank, i in enumerate(order):
        runmax = max(runmax, (mm - rank) * ps[i]); out[i] = min(1.0, runmax)
    return out

files = sorted(Path("data/processed").glob(f"h4_preds_{SYMBOL}_*.npz"))
assert files, f"no h4_preds npz for {SYMBOL}"
cells, out = [], {}
for f in files:
    month = f.stem.replace(f"h4_preds_{SYMBOL}_", "")
    d = np.load(f)
    pred, adv, y, tt = (d["pred"].astype("float64"), d["adverse"].astype("float64"),
                        d["y"], d["tt"])
    idx = np.arange(len(pred))
    if len(pred) > AUC_SAMPLE:  # same sampling as base WF: time-sorted after draw
        idx = np.random.default_rng(WF_SEED).choice(len(pred), AUC_SAMPLE, replace=False)
    idx = idx[np.argsort(tt[idx], kind="mergesort")]
    p_, a_, y_ = pred[idx], adv[idx], y[idx]

    obs_auc, obs_gain = float(roc_auc_score(y_, p_)), gain20(a_, p_)
    reg_auc = REG_AUC.get(month)
    gate_auc = (abs(obs_auc - reg_auc) <= TOL_AUC) if reg_auc is not None else None

    rng = np.random.default_rng(507)  # perm seed frozen; independent of WF_SEED
    shift_min = max(1, len(p_) // 30)  # >= ~1 day of ticks
    n_pos = int(y_.sum()); n_neg = int(len(y_) - y_.sum())
    ranks = rankdata(p_)  # average ties; LGBM preds continuous -> ties ~ none

    def auc_fast(r):
        return float((r[y_.astype(bool)].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))

    # EXACT-EQUIVALENCE GATE: fast AUC vs roc_auc_score on 3 real rolls
    # (separate rng, so frozen perm shifts below are unchanged)
    for _ in range(3):
        s_chk = int(np.random.default_rng(508).integers(shift_min, len(p_) - shift_min))
        fa, sa = auc_fast(np.roll(ranks, s_chk)), roc_auc_score(y_, np.roll(p_, s_chk))
        assert abs(fa - sa) < 1e-9, f"fast/slow AUC mismatch: {fa} vs {sa}"

    q = np.quantile(p_, 1.0 - FRAC)     # roll-invariant: quantile values unchanged
    kept = p_ < q
    kept_n, a_mean = int(kept.sum()), float(a_.mean())
    na, ng = np.empty(N_PERM), np.empty(N_PERM)
    for k in range(N_PERM):
        s = int(rng.integers(shift_min, len(p_) - shift_min))
        na[k] = auc_fast(np.roll(ranks, s))
        ng[k] = a_mean - float((a_ * np.roll(kept, s)).sum()) / kept_n
    p_auc = float((na >= obs_auc).sum() + 1) / (N_PERM + 1)
    p_gain = float((ng >= obs_gain).sum() + 1) / (N_PERM + 1)
    cells += [(f"{month}|auc", p_auc), (f"{month}|gain20", p_gain)]

    out[month] = {"obs_auc": round(obs_auc, 5), "reg_auc": reg_auc, "gate_auc": gate_auc,
                  "obs_gain20": round(obs_gain, 4),
                  "sign_ref": SIGN_REF.get(month),
                  "null_auc": [round(float(na.mean()), 5), round(float(na.std()), 5)],
                  "null_gain": [round(float(ng.mean()), 4), round(float(ng.std()), 4)],
                  "p_auc": p_auc, "p_gain": p_gain, "n_sub": int(len(p_)), "n_perm": N_PERM}
    g = {True: "OK", False: "GATE-FAIL", None: "no-ref"}[gate_auc]
    print(f"{month}: AUCe obs={obs_auc:.4f} (reg {reg_auc}) null={na.mean():.4f}±{na.std():.4f} "
          f"p={p_auc:.4f} [{g}] | gain20 obs={obs_gain:.4f} null={ng.mean():.4f}±{ng.std():.4f} "
          f"p={p_gain:.4f} (sign_ref={SIGN_REF.get(month)})", flush=True)

hp = holm(np.array([p for _, p in cells]))
out["_holm"] = {n: {"raw": round(p, 5), "holm": round(float(h), 5)} for (n, p), h in zip(cells, hp)}
gates = [c["gate_auc"] for c in out.values() if isinstance(c, dict) and "gate_auc" in c]
print(f"\n{SYMBOL}: REPRO gates: {gates} (AUC_TOL={TOL_AUC}); none=False means no registered ref")
sig = [n for n, v in out["_holm"].items() if v["holm"] < 0.05]
print(f"cells passing Holm q<0.05: {len(sig)}/{len(cells)} -> {sig or '—'}")
Path(f"results/wf_perm_{SYMBOL}.json").write_text(json.dumps(out, indent=2))
print(f"-> results/wf_perm_{SYMBOL}.json")
