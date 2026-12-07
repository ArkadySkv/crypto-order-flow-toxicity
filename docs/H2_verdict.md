# H2 — Execution economics: can toxicity filtering become measurable PnL?

**Registered criterion (verbatim, HYPOTHESIS_v2_addendum.md):** "PASS criterion: Total >= matched baseline across the grid — holds on all points."

## Result: PARTIAL PASS — sensitivity CLOSED (grid + bootstrap verified); PSR/DSR + final Sharpe pending

### Bootstrap (minute-clustered, 44,640 clusters; spread 0.50, gamma 0.10, matched baseline)
| filter | BTCUSDT gain [95% CI] | ETHUSDT gain [95% CI] |
|---|---|---|
| econ reject top-20% | +0.263 [+0.245,+0.283] SIGNIF(+) | +0.289 [+0.261,+0.319] SIGNIF(+) |
| econ reject top-30% | +0.315 [+0.295,+0.340] SIGNIF(+) | +0.340 [+0.310,+0.372] SIGNIF(+) |
| is_toxic reject top-20% | −0.009 [−0.016,−0.002] SIGNIF(−) | −0.038 [−0.047,−0.030] SIGNIF(−) |
| ORACLE reject top-20% | +0.566 [+0.540,+0.596] SIGNIF(+) | +0.585 [+0.550,+0.622] SIGNIF(+) |

**Headline nuance (now confirmed in PnL space):** the legacy is_toxic label is
significantly NEGATIVE for maker PnL on both majors at the canonical cost point —
the H1 label-validity finding survives the transition to execution economics.

### Grid detail (levels, bps/quote; gains reconcile with bootstrap exactly:
econ −0.253 vs baseline −0.515 => +0.262 ≈ bootstrap +0.263)
Half-spread 1.00, uniform fills (lam 0.3→1.0), BTC: baseline −0.031..−0.102;
econ top20 +0.057..+0.190; top30 +0.076..+0.255; is_toxic −0.022..−0.074;
oracle +0.226..+0.753. ETH: baseline −0.054..−0.179; econ top20 +0.040..+0.132;
top30 +0.059..+0.196; is_toxic −0.056..−0.187; oracle +0.208..+0.692.
Half-spread 1.00, adverse-linked fills: BTC oracle top20 +0.325 (γ=0.05) → +0.287
(0.10) → +0.225 (0.20); ETH +0.299 → +0.263 → +0.206. The oracle ceiling degrades
as the fill-probability link strengthens — the Albers et al. (2025) fill/post-fill
trade-off visible directly in our grid.
Spread 0.50, adverse-linked: BTC econ top20 −0.211/−0.253/−0.325 per-quote across
γ 0.05/0.10/0.20 (levels; per-quote gain turns negative — the addendum's retained
nuance), ETH −0.232/−0.270/−0.334; oracle at γ=0.20: BTC +0.001, ETH −0.019 —
ceiling collapses under heavy adverse-linked fills.

### Robustness summary (script verdict) — OPEN TENSION
Script prints "PASS 3/3" for econ top20/top30 AND is_toxic top20 at all three
spreads. Bootstrap, however, shows is_toxic SIGNIFICANTLY NEGATIVE at
spread 0.50/γ 0.10. The semantics of "matched baseline" for is_toxic in the
robustness summary must be checked against src/execution_simulator source before
either claim enters the paper. [OPEN ITEM — not resolved by guessing.]

### Oracle ceiling reference (v2 run, test 2023-12; HYPOTHESIS.md)
BTC +0.475/+0.665/+0.822; ETH +0.509/+0.722/+0.895 (top-10/20/30 bps).

### Remaining (per addendum, unchanged)
- PSR/DSR on the final maker-sim Sharpe (src/psr_dsr.py; Bailey & Lopez de Prado 2014)
  — no results located yet; command below.
- Final Sharpe re-stated on full4m grids before paper freeze.

## Files
logs/sensitivity_btc_sub30.log; logs/sensitivity_eth_sub30.log;
logs/sens_savepnl_doge.log; docs/HYPOTHESIS_v2_addendum.md.

## Links
- Bailey & Lopez de Prado (2014), JPM 40(5) — PSR/DSR.
- Albers, Cucuringu, Howison, Shestopaloff (2025), arXiv:2502.18625 — fill realism.
- Rajendran & Singaravelu (2026), IREF — benchmark (costs excluded there; ours included).
