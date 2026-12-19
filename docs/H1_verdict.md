# H1 — Microstructural signal: does order-flow toxicity exist as a measurable signal?

**Registered statement (verbatim, docs/HYPOTHESIS.md):** "Order-flow toxicity is predictable from microstructure features OOS."
**Status (verbatim):** "Status: CONFIRMED (replicated on BTCUSDT and ETHUSDT)."

## Result: PASS

### Canonical run (v2 features; train 2023-10/11 -> test 2023-12, minute-clustered)
| metric | BTCUSDT | ETHUSDT |
|---|---|---|
| AUC(is_toxic) | 0.7411 | 0.7090 |
| AUC(econ: adverse > 1 bps) | 0.7537 | 0.7283 |
| Spearman(pred, actual adverse) | +0.3627 | +0.3398 |

Sign audit (canonical, verified): is_toxic=1 mean adverse +1.11 bps (BTC) / +1.27 (ETH);
is_toxic=0: −1.65 / −1.63.

### Legacy-label caveat (numbers verbatim from HYPOTHESIS.md)
The binary is_toxic filter is anti-economic: mean adverse among its REJECTED trades
+0.41 bps (BTC) / +0.54 (ETH) vs +0.90 / +1.01 among kept. The label is predictable
(AUC 0.74) but the COST is not what it ranks — the economic target (adverse > 1 bps)
dominates. A&B-style decoupling evidence; one of the paper's headline findings.

### vpin_approx: null economic contribution (negative result — Methods-worthy)
Post-fix: vpin_approx varies (BTC mean 0.279, ETH 0.226, range [0,1]),
corr(is_toxic) −0.05..−0.09 stable; AUC(econ) 0.7533→0.7537 (BTC), 0.7290→0.7283 (ETH);
econ filter gain +0.258→+0.260 (top-20%). Pre-fix OOS numbers (AUC 0.688, share 21.2%)
are artifacts of the label bug. Post-fix check: all six months corr(is_toxic, adverse) > 0
(+0.24..+0.41); 2023 cluster unchanged to 4 decimals.

### Expanding-grid confirmation (full4m, minute-clustered)
**BTCUSDT** (logs/wf_supervisor.log, 8 folds; month order below per fold sequence — verify: `grep "^fold:" logs/wf_supervisor.log`)
| test | AUCe | Spearman | gain@10 | gain@20 | gain@30 |
|---|---|---|---|---|---|
| 2023-08 | 0.8420 | +0.4398 | +0.1580 | +0.2579 | +0.3273 |
| 2023-09 | 0.8154 | +0.4501 | +0.1504 | +0.2282 | +0.2907 |
| 2023-10 | 0.7791 | +0.3789 | +0.1562 | +0.2444 | +0.3131 |
| 2023-11 | 0.7725 | +0.3837 | +0.1882 | +0.2767 | +0.3421 |
| 2023-12 | 0.7763 | +0.4143 | +0.1781 | +0.2748 | +0.3428 |
| 2024-01 | 0.7403 | +0.3401 | +0.2172 | +0.3480 | +0.4268 |
| 2024-02 | 0.7691 | +0.3809 | +0.1753 | +0.2593 | +0.3131 |
| 2024-03 | 0.7037 | +0.3137 | +0.2128 | +0.3058 | +0.3707 |

Median AUCe **0.7744**; all 24 gain CIs strictly positive; monotone frac gradient.

**ETHUSDT** (logs/wf_eth_full4m_regen.log, 4 folds, REGEN — canonical provenance):
0.7416/+0.3734; 0.7140/+0.3106; 0.7357/+0.3567; 0.6825/+0.2905. Gain@20: +0.2854,
+0.2364, +0.2826, +0.3199 — all CIs positive. Median AUCe **0.7249**.

**SOLUSDT** (logs/wf_sol_full4m.log): 2 folds visible — 2023-12: 0.6485/+0.1060/
+0.1606 [+0.1491,+0.1722]; 2024-01: 0.6702/+0.1446/+0.2238 [+0.1370,+0.3297].
[VERIFY fold count — earlier section summary claimed 4; reconciliation pending.]

**DOGEUSDT** (logs/wf_doge.log, 2 folds): 2023-12: 0.6695/+0.2173/+0.2877
[+0.2448,+0.3460]; 2024-01: 0.6594/+0.1956/+0.2241 [+0.1786,+0.2978].
[Cross-check REPRO in logs/h4_doge.log vs my H4 doc's 0.6690 figure.]

### Label contrast (session-config runs, test 2023-12)
BTC econ 0.7614 / is_toxic 0.7829; DOGE 0.6585 / 0.6695; ETH 0.7283 / **0.7090**
(direction flips by instrument) — near-equal AUCs, opposite economics: the H4/H5
structural tests exist to resolve what the legacy label measures.

### DeLong (LightGBM vs LogReg, correlated ROC; DeLong et al. 1988)
[PENDING — no results files located; DeLong comparison not yet computed.]

## Files
logs/wf_supervisor.log (BTC canonical); logs/wf_eth_full4m_regen.log; logs/wf_sol_full4m.log;
logs/wf_doge.log; logs/wf_pilot.log (precursor 6-fold, superseded); logs/session_*.log;
docs/HYPOTHESIS.md (canonical numbers).

## Links
- Easley, Lopez de Prado, O'Hara (2012), RFS 25(5) — vpin_approx adaptation anchor.
- Cont, Kukanov, Stoikov (2014), JFEC 12(3) — OFI.
- Andersen & Bondarenko (2013), CREATES RP 2013-43 — label-validity framing.
- DeLong, DeLong, Clarke-Pearson (1988), Biometrics 44(3).
