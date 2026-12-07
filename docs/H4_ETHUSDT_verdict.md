# H4 — Book-state × Toxicity: ETHUSDT

**Registered criterion (capture):** thin-book capture@20 minus thick-book capture@20
>= +3pp per fold → PASS; verdict by fold median. Source: HYPOTHESIS_v2_addendum.md.

## Result: FAIL

- Grid: walk_forward_ETHUSDT_full4m.csv — REGENERATED uniformly (all 4 folds
  recomputed under the same capped procedure, #363–#364; original 2023-12 row
  lost by WF overwrite-on-compute semantics, restored).
- Verdict: median Δ(thin−thick) = −18.2pp → **FAIL 4/4 folds**.

| test | Δ capture@20 thin−thick | thin/mid/thick capture | thin adv vs thick adv | REPRO AUCe |
|---|---|---|---|---|
| 2023-12 | −18.5pp | 30.9/44.4/49.4 | +1.131 > +0.769 | 0.7416 exact |
| 2024-01 | −17.9pp | 24.3/38.6/42.2 | +1.135 > +0.739 | 0.7140 exact |
| 2024-02 | −22.7pp | 26.5/43.2/49.1 | +1.123 > +0.761 | 0.7357 exact |
| 2024-03 | −14.8pp | 29.9/38.7/44.7 | +1.390 > +1.044 | 0.6825 exact |

## Secondary finding (post-hoc, descriptive)
Level effect: 4/4 folds. gain@20 flat across strata (≤0.05 bps spread) while
oracle thin/thick ~2× — same denominator-artifact signature as BTC/DOGE/SOL.

## Notes
- SIGN GATE on 2024-02/03 vs SOL refs: soft-compare inactive; strict sign check
  (toxic > 0 > non-toxic) passed both folds.
- [WARN] depth missing: 1 (2023-12), 3 (2024-03) test trades, in-month median.
- Pipeline: v2 (pre-existing) → build_v2a (REF_COLS-validated, rolling-1D
  quantile, point-in-time shift(1)) → base WF --sample 4000000 --tag full4m
  → h4_stratified (grid auto-loaded from CSV). Provenance logs:
  logs/wf_eth_full4m.log (3-fold, superseded), logs/wf_eth_refold.log,
  logs/wf_eth_full4m_regen.log (definitive), logs/h4_eth.log.

## Files
results/h4_stratified_ETHUSDT_full4m.csv; logs/h4_eth.log; logs/wf_eth_full4m_regen.log
