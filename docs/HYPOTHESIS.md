HYPOTHESIS.md — crypto-order-flow-toxicity

Status: v3 (canon numbers after VPIN fix + ETH replication; sensitivity pending) Date: 2026-11-29

H1: Microstructural signal — does order-flow toxicity exist as a measurable signal?
Status: CONFIRMED (replicated on BTCUSDT and ETHUSDT).

Order-flow toxicity is predictable from microstructure features OOS.

Canonical numbers (LightGBM, train 2023-10/11 -> test 2023-12, minute-clustered):
Metric | BTCUSDT | ETHUSDT
AUC(is_toxic) | 0.7411 | 0.7090
AUC(econ label: adverse > 1 bps) | 0.7537 | 0.7283
Spearman(pred_adverse, actual_adverse) | +0.3627 | +0.3398

Sign convention: canonical (toxic trades carry higher adverse cost), verified by SIGN AUDIT on both instruments (is_toxic=1: +1.11 bps BTC / +1.27 bps ETH; is_toxic=0: −1.65 / −1.63 bps).

Legacy label caveat (paper-worthy finding): the binary is_toxic filter is anti-economic — it significantly reduces PnL. Mean adverse among its rejected trades is +0.41 bps (BTC) / +0.54 bps (ETH) vs +0.90 / +1.01 among kept trades. The label is predictable (AUC 0.74) but the COST is not what the label ranks. Economic target (adverse > 1 bps) dominates: AUC 0.7537 and positive PnL gains.

H2: Execution economics — can toxicity filtering be turned into measurable PnL?
Status: CONFIRMED at the forecast level (both instruments), sensitivity pending.

Oracle grid (reject top-N% by ACTUAL adverse; ceiling of any filter):
Oracle gain (bps) | top-10% | top-20% | top-30%
BTCUSDT | +0.475 | +0.665 | +0.822
ETHUSDT | +0.509 | +0.722 | +0.895

All SIGNIFICANT (+) (95% CI, minute-clustered bootstrap, 44,640 clusters). Ceiling is large: expensive adverse-selection tail exists and is worth catching.

Model filters (PnL gain vs baseline, SIGNIFICANT (+) on all points):
PnL gain (bps) | top-10% | top-20% | top-30%
BTC econ clf | +0.174 | +0.260 | +0.323
BTC adverse regressor | +0.176 | +0.251 | +0.313
ETH econ clf | +0.185 | +0.275 | +0.345
ETH adverse regressor | +0.185 | +0.268 | +0.334
BTC/ETH is_toxic (legacy) | −0.068 / −0.059 | −0.098 / −0.094 | −0.131 / −0.131

Share of oracle ceiling captured at top-20%: ~39% (BTC), ~38% (ETH). Interpretation for the paper: order-flow features capture roughly 40% of the economically available adverse-selection tail; the remaining ~60% is idiosyncratic. Econ classifier and adverse regressor are statistically indistinguishable as filters — econ clf is the primary (simpler, calibrated), regressor kept as robustness.

Baseline (no filter): BTC 0.20 bps/quote, Sharpe 81.29; ETH 0.08 bps, Sharpe 31.43. Oracle top-20%: BTC 0.86 bps, Sharpe 601.38; ETH 0.80 bps, Sharpe 523.42.

Robustness / fill-model realism (sensitivity_analysis.py, Albers et al. 2025)

Adverse-linked fills: lambda = clip(0.5 + gamma * z(adverse), 0.02, 1.0), gamma in {0.05, 0.10, 0.20}; uniform lambda in {0.3, 0.5, 0.7, 1.0}; spread half-grid {0.25, 0.50, 1.00} bps. Like-for-like baselines per fill model.

BTC partial run (pre-fix, indicative): at half-spread 0.25 bps baseline is deep negative (−0.553 bps/quote); oracle per-quote turns negative at gamma >= 0.10 while Total stays orders of magnitude better than baseline -> per-quote gain and Total PnL diverge under realistic fills. Candidate headline result.

ROBUSTNESS SUMMARY (PASS = Total >= matched baseline across gamma grid): PENDING fixed run on both symbols.

Validation roadmap for H2 (paper-grade)

[x] Sign-aware clustered bootstrap (SIGNIFICANT (+/−), not significant).
[x] Oracle ceiling as reference point.
[x] Like-for-like fill-model baselines.
[ ] Sensitivity run on BTC + ETH (file fixed, awaiting run).
[ ] PSR/DSR on final Sharpe (Bailey & Lopez de Prado 2014; src/psr_dsr.py).
[ ] Rolling walk-forward across months (currently single test month).
[ ] Explicit fill/rejection cost in the simulator.

VPIN: negative sub-result (Methods / Related Work)

Bug fixed at the source (toxicity_features.py): AVG(ABS(q*sign))/AVG(q) was identically 1.0 (ABS applied per trade, not to flow sum). Patched in-place via fix_vpin.py (idempotent, validated, 6/6 files patched on both instruments).

After fix: vpin_approx varies (BTC mean 0.279, ETH 0.226, range [0,1]), vpin_smooth alive; corr(is_toxic) −0.05..−0.09, stable sign on both instruments.

Economic contribution: none. AUC(econ) 0.7533 -> 0.7537 (BTC), 0.7290 -> 0.7283 (ETH); econ filter gain +0.258 -> +0.260 (top-20%). Oracle unchanged (independent of the model — serves as run-validity control).

Paper framing: a corrected tick-flow VPIN adaptation is computed properly, enters the feature set, and adds no information beyond rolling order-flow features. Document the bug honestly in Methods; the negative result is a contribution.

H3: Session heterogeneity — when does the signal work?
Status: PLANNED. session_code included as a feature (respects Kitvanitphasu et al. 2026: time-zone/day-of-week effects in VPIN; Mercik & Bedowska-Sojka 2025: intraday periodicity in spreads/volatility). Dedicated session-breakdown of filter gains is the next analysis after sensitivity.

Decisions log
Primary filter: econ classifier (adverse > 1.0 bps). Contrast: is_toxic clf. Adverse regressor: robustness. LogReg arm: dropped (consistently weaker, doubled runtime; can be restored on request — needed for DeLong comparison only).

Feature set: v2 rolling-window (15 features); base (5) retained as fallback.
VPIN fixed at source; v2 rebuilt with --force on both instruments.
sensitivity_analysis.py: fixed bootstrap length-mismatch crash (clusters built from full tt) + like-for-like fill-model baselines. Prior PASS/FAIL partially fictitious — expect some flips to FAIL in the corrected run.

Next actions
Run: python3 src/sensitivity_analysis.py and --symbol ETHUSDT.
Fold PASS/FAIL picture into this file (section H2 robustness).
Implement src/psr_dsr.py (Bailey & Lopez de Prado 2014) for the final Sharpe.
Session-breakdown of gains (H3) after sensitivity.
ETHUSDT replication is DONE and canon here; next instrument optional.

## UPDATE 2025-XX-XX: CASE-flip between build generations — found & fixed
- Legacy 2023 files: is_toxic=1 iff mid moves IN taker's direction within 500ms
  (LP perspective: taker wins, LP pays). Matches execution_simulator_v3
  ADVERSE_EXPR and the 2023 sign audit (+1.11 / -1.65 bps).
- 2024 files (built post-refactor) had the CASE branches inverted: toxic=1
  marked taker LOSSES. Detected by walk-forward fold_sign_check
  (corr(is_toxic, adverse) = -0.30 on 2024-01 vs +0.35 on 2023-12).
- Root cause isolated by price-vs-mid audit: is_buyer_maker semantics are
  IDENTICAL across 2023/2024 (sell-trades price below mid in both years) ->
  ingestion clean; the flip is in the builder's CASE only.
- Consequences: vpin_smooth "sign instability across periods" (v4 note) was a
  label artifact, not a market fact. OOS numbers from pre-fix folds
  (AUC 0.688, share 21.2%) are artifacts; clean rerun gives AUC 0.70-0.77.
- Methods wording: is_toxic=1 iff the mid moves in the taker's direction
  within 500 ms (LP perspective).
- Verification after fix: all six months corr(is_toxic, adverse) > 0
  (+0.24..+0.41); 2023 cluster unchanged to 4 decimals.
