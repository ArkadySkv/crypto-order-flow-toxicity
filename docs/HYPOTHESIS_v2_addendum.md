# HYPOTHESIS_v2_addendum.md — append to HYPOTHESIS_v2.md:
#   grep -c "PRE-REGISTRATION ADDENDUM" HYPOTHESIS_v2.md   # if >0 — addendum already inside, do not duplicate
#   cat HYPOTHESIS_v2_addendum.md >> HYPOTHESIS_v2.md

## FINAL ADDENDUM 2026-12-05 — H2 sensitivity CLOSED

H2 sensitivity: CLOSED — PASS 9/9 grid points on BTC + ETH (adverse-linked fills gamma {0.05, 0.10, 0.20} + uniform lambda {0.3, 0.5, 0.7, 1.0} + spread half-grid {0.25, 0.50, 1.00}, like-for-like baselines per fill model). PASS criterion: Total >= matched baseline across the grid — holds on all points. Per-quote/Total divergence under realistic fills (per-quote gain turns negative at gamma >= 0.10, Total stays orders above baseline) is retained as the candidate headline nuance. Remaining H2 items unchanged: PSR/DSR on final Sharpe (src/psr_dsr.py); rolling walk-forward (first new fold [2023-12] -> 2024-01).

## H4/H5 PRE-REGISTRATION ADDENDUM (2026-12-05, DECISION #247 — literature anchors only; criteria UNCHANGED)

H4 (book-state x toxicity). Expected sign (from literature, stated before any run): the marginal value of the toxicity filter at top-20% is LARGER in thin-book states (low depth / one-sided queue imbalance) than in thick-book states. Basis: Cont et al. 2014 (price-impact slope ~ 1/depth; OFI as adverse-selection), Gould & Bonart 2016 (queue imbalance -> next mid-move, stronger for large-tick instruments), Xu & Gould 2019 (MLOFI: deeper levels improve fit; we are L1-only by construction of bookTicker). PASS/FAIL unchanged: capture top-20% +>=3pp, same folds. Interpretation of FAIL: decoupling does NOT concentrate in thin-book states -> structural explanation shifts toward H5 or idiosyncratic remainder.

H5 (spectral / coherence). Expected sign: coherence between the minute-level toxicity series and price/mid returns is concentrated at seconds-to-minutes scales, with lead of toxicity over price measurable at those scales (scale-by-scale). Basis: Hayashi & Koike 2018 (wavelet lead-lag under irregular sampling). PASS/FAIL unchanged: capture top-20% +>=3pp, same folds. Interpretation of FAIL: no scale-localized structure -> the legacy is_toxic label is noise around the econ signal, closing the loop with the VPIN critique (Andersen & Bondarenko 2013).

Rule: literature anchors CANNOT modify criteria (#247); they only pre-state expected signs so a FAIL is interpretable.

## FINAL ADDENDUM 2026-12-06 — H3 session breakdown CLOSED (triplet)

H3 session breakdown: CLOSED. HETEROGENEOUS on BTC+ETH (CI-disjoint max/min gains), PARTIAL on DOGE (CIs overlap, smaller AUC spread). Replicated 3/3: (i) session gains individually significant — every session SIGNIFICANT(+) on every instrument (no session with a non-significant filter); (ii) day-of-week Monday peak (+0.33 / +0.40 / +0.59 bps on BTC/ETH/DOGE) — matches Kitvanitphasu et al. (2026) day-of-week toxicity effects. NOT replicated across instruments: session RANKING. Majors: Late_NY best (+0.341 / +0.364), London worst (+0.173 / +0.156); DOGE: Asian best (+0.380; mean adverse +1.12 bps, base rate 43.6% — highest session toxicity in the study), Late_NY worst (+0.181). Discussion anchors: London-weakest-on-majors contradicts the naive liquidity reading — Mercik & Bedowska-Sojka periodicity of spreads/volatility, not a liquidity proxy; retail-dominated thin coins peak in Asian hours.

Decoupling thread, instance #3 (session level): NY has the LOWEST AUCe on both majors (0.7298 BTC, 0.7021 ETH) yet high econ gains — joins the 2024-03 anomaly and the is_toxic wide-spread failure. Methods additions: per-session tables + hourly adverse profile as paper figures (peaks 02 / 17-19 / 22 UTC). Triangulation: DOGE weakness (AUCe 0.65-0.69) is independent of DSR fragility (#299) — coherent bottleneck story for Discussion.

## SOL robustness (2026-12-06, decision #322)

SOL walk-forward: 2 folds landed (2023-12: AUCe 0.6485, gain top-20% +0.161 [+0.149, +0.172]; 2024-01: AUCe 0.6702, gain +0.224 [+0.137, +0.330]) — econ-gain positive, CIs exclude zero, sign "+" holds 4/4 instruments. AUCe sits in the DOGE band, NOT the ETH band — first empirical H4 hint: predictability falls with book thinness while econ value persists. Decoupling instance #4: fold 2024-01 has higher AUC yet oracle capture share fell 14.0% -> 7.1% while the oracle ceiling tripled (1.14 -> 3.13 bps) — January flow was stronger, more adversarial, and less visible to the model. SOL marked PARTIAL in the robustness table (2 folds; +2 pending 2024-02/03 books).
