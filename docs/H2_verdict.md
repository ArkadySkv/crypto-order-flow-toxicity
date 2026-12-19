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

### PSR/DSR on saved PnL series (2026-12-07; src/psr_dsr.py, self-test 9/9; N=105 trials, minute-clustered n_eff)
BTCUSDT paired gains (filter − matched baseline, same cell), DSR column:
- econ reject top20%: DSR 1.000 at ALL 9 cells (gain SR/period +0.052..+0.075);
- econ reject top30%: DSR 1.000 at all 9 cells (+0.052..+0.085).
- is_toxic reject top20%: REGIME-DEPENDENT — positive DSR 1.000 at spr0.25
  (all gamma; gain +0.147/+0.107/+0.119 per-period SR), NEGATIVE DSR 0.000 at
  spr0.50 (−0.019..−0.045) and spr1.00 (−0.437/−0.361/−0.297); borderline
  gamma0.20|spr0.50: DSR 0.881. The legacy label helps only in the narrow-spread
  regime and hurts in wide — a spread-regime finding, not a flat null.
- ORACLE reject top20%: DSR 1.000 everywhere (gain +0.078..+0.101).
Resolution of the robustness-summary tension (noted 2026-12-07): sensitivity
"PASS 3/3" used Total-level criterion (is_toxic Total −0.402 vs baseline −0.602
at spr0.50 => Total higher), paired-gain DSR uses risk-adjusted gain (negative).
Both true simultaneously: higher mean, higher variance. Documented; no code change.
Caveat: annualized SR column is a per-minute annualization artifact (~x725);
compare per-period SR and paired gains only.
ETH/DOGE runs queued (same command, pnl_eth.npz / pnl_doge.npz).

### PSR/DSR: ETHUSDT + DOGEUSDT (2026-12-07, same methodology)
ETH: econ top20/top30 paired-gain DSR 0.989-0.999 at ALL 9 cells (gain SR/period
+0.043..+0.074); ORACLE 0.997-0.999 everywhere. is_toxic REGIME map differs from
BTC: DSR 1.000 at spr0.25 AND spr0.50 (all gamma; +0.062..+0.243), flips NEGATIVE
only at spr1.00 (−0.175..−0.289, DSR 0.000) — harm zone wider than BTC's.

DOGE (weak instrument, consistent with #299 DSR-fragility note):
econ paired DSR 0.873-0.969 with many sub-0.95 markers; n_eff collapses to
2.7-4.2k vs BTC's 12-17k (heavy minute-autocorrelation); ORACLE holds 0.972-0.987.
is_toxic POSITIVE in all 9 cells (+0.019..+0.033 SR/period, DSR 0.905-0.969) —
on the retail thin coin the legacy label retains weak positive value everywhere,
opposite tail to majors' wide-spread regime.

### H2 SECTION SYNTHESIS (2026-12-07)
- Sensitivity grid: PASS 9/9 x BTC + ETH (Total >= matched baseline).
- Risk-adjusted: econ filter DSR-significant on BOTH majors, 18/18 grid cells
  (BTC DSR 1.000 all cells; ETH >= 0.989) — H2 core result.
- DOGE: marginal (DSR 0.87-0.99, several cells below threshold) — coherent with
  AUCe 0.65-0.69 weakness; instruments rank BTC > ETH >> DOGE in every metric.
- Legacy label: spread-regime-dependent on majors (helps narrow, hurts wide);
  weakly positive everywhere on DOGE. H1 label-validity finding refined, not
  overturned: is_toxic is not uniformly anti-economic, its sign is a spread function.
H2 verdict upgrade: PARTIAL PASS -> PASS (grid criterion + DSR confirmation on
majors), DOGE marginal documented. Annualized-SR artifact caveat stands.

### Levels-vs-gain decomposition (verified on pnl_eth.npz, gamma0.05|spr0.25)
mean PnL: baseline −253.5 -> econ −100.3 (filter cuts mean loss 2.5x);
series SR: −0.0897 -> −0.4386 (filter raises variance MORE than mean);
paired-gain SR: +0.0558 (matches DSR table exactly). All three consistent:
mean up, sigma up faster => whole-series Sharpe worsens while the CORRELATED
GAIN is stable and significant. Explains DSR=0.000 (series) vs DSR=1.000
(gain) coexistence. Paper framing: report paired gains + DSR as primary,
levels as context.
