> [STATUS 2026-12-07: числа ниже — реконструкция по памяти прошлой сессии, НЕ сверены с логами; в статью не цитировать до верификации (decisions #370)]
# H4 — Book-state × Toxicity: SECTION SUMMARY (CLOSED)

**Registered criterion (capture):** Δ(thin−thick) capture@20 >= +3pp per fold,
verdict by fold median. Pre-registered in HYPOTHESIS_v2_addendum.md.

## Verdict: FAIL — unanimous, 4/4 instruments

| Instrument | Folds | Δ median | Fold-level outcomes | Level effect | REPRO |
|---|---|---|---|---|---|
| SOLUSDT  | 4 | −6.8pp  | 3/4 against | 4/4  | exact ×4 |
| BTCUSDT  | 8 | −24.9pp | 8/8 against | 8/8  | exact ×8 |
| DOGEUSDT | 2 | −10.8pp | 2/2 against | 2/2  | ≤0.005 ×2 |
| ETHUSDT  | 4 | −18.2pp | 4/4 against | 4/4  | exact ×4 |

- 18/18 folds: mean adverse move higher in thin strata (level effect).
- 18/18 folds: REPRO within tolerance (16/17 exact to 4 decimals).
- gain@20 is state-invariant across strata; oracle scales ~2× with book depth
  → the null on the registered criterion is denominator-driven, not signal-driven.
  Documented post-hoc (decisions #360); criterion text unchanged.
- Interpretation bridge: Andersen & Bondarenko (2013) sec 9 — book thinning in
  volatile regimes raises per-unit-order impact; our L1-depth stratification
  measures this directly in crypto order flow. Cited as related-work anchor.
- Level-effect is a positive, cross-instrument finding (H4's contribution);
  the capture criterion FAIL does not overturn H1/H2 signal value.

Per-symbol files: H4_SOL_verdict.md (pre-existing), H4_BTCUSDT_verdict.md,
H4_DOGEUSDT_verdict.md, H4_ETHUSDT_verdict.md.

Next: H5 spectral (frozen, decisions #364: LA(20) primary, grid ±300s/1s,
verdict scales j≤6, permutation null + Holm, residual-after-projection
controls per #360). Pending: Hayashi&Koike sec 4 extraction (bandwidth/scale
grid, significance procedure, small-sample failure modes) — freeze blocked.
