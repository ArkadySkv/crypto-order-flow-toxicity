# H4 — Book-state × Toxicity: BTCUSDT

**Registered criterion (capture):** thin-book capture@20 minus thick-book capture@20
>= +3pp per fold → PASS; verdict by fold median. Source: HYPOTHESIS_v2_addendum.md.

## Result: FAIL

- Grid: walk_forward_BTCUSDT_full4m.csv, 8 folds, expanding train window
  (2023-06..2024-03, capped 4M rows/month), 24M→36M train rows.
- Verdict: median Δ(thin−thick) = −24.9pp (criterion +3pp) → **FAIL 8/8 folds**.

| test | Δ capture@20 thin−thick | thin/mid/thick capture | thin adv vs thick adv | REPRO AUCe |
|---|---|---|---|---|
| 2023-08 | −35.3pp | 27.2/44.8/62.5 | +0.924 > +0.364 | 0.8420 exact |
| 2023-09 | −30.8pp | 28.7/31.9/59.5 | +0.839 > +0.443 | 0.8154 exact |
| 2023-10 | −28.3pp | 21.2/38.2/49.5 | +1.100 > +0.493 | 0.7791 exact |
| 2023-11 | −23.0pp | 30.7/44.0/53.7 | +1.075 > +0.598 | 0.7725 exact |
| 2023-12 | −23.2pp | 31.3/45.8/54.4 | +1.009 > +0.646 | 0.7763 exact |
| 2024-01 | −1.1pp  | 26.2/42.2/27.3 | +1.361 > +0.820 | 0.7403 exact |
| 2024-02 | −26.6pp | 21.4/44.0/48.1 | +0.968 > +0.667 | 0.7691 exact |
| 2024-03 | −17.9pp | 26.6/40.1/44.5 | +1.293 > +0.975 | 0.7037 exact |

## Secondary finding (post-hoc, descriptive — NOT pre-registered)
Level effect: mean adverse move in thin strata > thick in **8/8 folds**,
consistent with impact-slope ∝ 1/depth (Cont, Kukanov, Stoikov 2014).
gain@20 is near-flat across strata while oracle thin/thick differs ~2×:
the capture criterion is denominator-sensitive; the pre-registered
criterion flagged as such post-hoc (decisions #360), criterion text unchanged.

## Notes
- [WARN] depth missing: 1 (2023-09), 1 (2024-01), 2 (2024-02), 15 (2024-03)
  test trades, filled with in-month median — ≤0.00% in all cases.
- SIGN GATE on 2024-02/03 compared against SOL refs (soft-compare inactive);
  strict sign check (toxic > 0 > non-toxic) passed both folds.
- REPRO: exact ×8 (±0.01 tolerance, all deltas 0.0000–0.0005).
- Provenance: partial 4-fold run (pre-fix, #351 seam bug) preserved as
  logs/h4_btc_partial_4folds.log; definitive full log logs/h4_btc.log.

## Files
results/h4_stratified_BTCUSDT_full4m.csv; logs/h4_btc.log; logs/h4_btc_partial_4folds.log
