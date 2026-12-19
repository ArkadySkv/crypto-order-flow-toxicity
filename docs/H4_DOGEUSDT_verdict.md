# H4 — Book-state × Toxicity: DOGEUSDT

**Registered criterion (capture):** thin-book capture@20 minus thick-book capture@20
>= +3pp per fold → PASS; verdict by fold median. Source: HYPOTHESIS_v2_addendum.md.

## Result: FAIL

- Grid: walk_forward_DOGEUSDT.csv, 2 folds (test 2023-12, 2024-01).
- Verdict: median Δ(thin−thick) = −10.8pp → **FAIL 2/2 folds**.

| test | Δ capture@20 thin−thick | thin/mid/thick capture | thin adv vs thick adv | REPRO AUCe |
|---|---|---|---|---|
| 2023-12 | −20.3pp | 13.8/33.0/34.1 | +1.295 > +0.645 | 0.6690 vs 0.6695 (≤0.0005) |
| 2024-01 | −1.2pp  | 12.9/19.2/14.2 | +1.264 > +0.746 | 0.6594 exact |

## Secondary finding (post-hoc, descriptive)
Level effect: 2/2 folds. The zero-fold case is diagnostic: near-equal oracles
(+1.823 vs +1.775) with near-equal gain@20 (+0.2360 vs +0.2517) → Δ capture
collapses to −1.2pp, isolating the denominator-artifact channel directly.

## Notes
- SIGN GATE: not triggered (no SOL refs for DOGE months; strict sign check n/a
  for this symbol's months — both folds REPRO-gated only).
- REPRO: fold 2023-12 within ±0.01 tolerance (0.005); fold 2024-01 exact.

## Files
results/h4_stratified_DOGEUSDT_full4m.csv; logs/h4_doge.log
