# H5 verdict — scale-localized lead-lag (final, 2026-12-07)

Design: frozen #364/#367. Data: BTCUSDT, 10 months 2023-06..2024-03,
coverage 99.0-100.0%, zero NaN at all stages. Determinism verified:
batch 2024-01 reproduced smoke counts exactly (4/6 + 5/6).

Statistical path (honest record): batch ran with inverted Holm (#381 bug,
anti-conservative for non-floor p). Recomputed per-level Holm (m=6,
family = month x level) from raw p via src/h5_qfix.py. Result: advisory
and corrected counts IDENTICAL — all surviving rows sat at perm floor
p=0.005 (q=0.03); borderline rows (p=0.010-0.015) dropped as predicted.
Intermediate qfix run with m=60 family was an artifact (#388), discarded.

REGISTERED VERDICT: 4/10 months PASS (>=3/6 scales on BOTH levels):
PASS 2023-08, 2023-12, 2024-01, 2024-02 (consecutive Dec-Feb).
=> H5 = PARTIAL PASS.

Post-hoc structure (NOT part of verdict):
- Per-scale across-month consistency: 1m j1 7/10, j3 8/10, j5 8/10;
  short end of spectrum (2-32 s) is the stable carrier of lead-lag;
  5m consistently weaker at same bands — aggregation attenuates
  sub-5-min variation (design-power caveat, not necessarily economic).
- Mode structure: 06 and 07 are MIRRORS (1m-strong vs 5m-strong);
  10 and 03 are 1m-only (5m 0/6); Sep (coverage 99.0%, 27k gap-s)
  is the weakest month — consistent with gap-ffill smearing (#385).
- Exploratory peek: 2023-08 j8 rho up to 0.33 both levels — oldest
  bands possibly under-explored by verdict grid.

Next: perm-999 sensitivity on headline months (floor 0.006 vs 0.03)
to separate "weak signal" from "underpowered at 199 perms"; ETH/DOGE
for cross-instrument; DeLong queued (never run, confirmed #383).

### Sensitivity: perm-999 on FAIL months (2026-12-07/08)
Six FAIL months rerun at 999 perms (sharded, floor 0.001, Holm m=6).
1. VERDICT unchanged: 6/6 FAIL. Sig-positive counters IDENTICAL to
   perm-199 (06 4|1, 07 1|4, 09 2|2, 10 3|0, 11 5|2, 03 5|0) —
   199 column re-validated CLEAN via Holm-q fingerprint after
   116/96-join anomaly (dup keys 2023-06: batch + seq blocks).
   Underpowering ruled out.
2. Exploratory (no criterion change): 69/72 verdict cells significant
   after Holm; z-calibration of null VERIFIED (|z| >= 3.3 for all sig
   cells, median ~7, n_eff = n_1s/2^j) — null healthy. Failure mode
   is SIGN: 1m positive-dominant, 5m negative-dominant in same
   months; 07 mirror-inverted. -> H6 candidate, pre-registered
   2026-12-08 (docs/H6_registration.md), OOS = ETH/DOGE.
Files: results/h5_perm999_BTCUSDT.csv (position-extracted,
log-validated, 6/6 MATCH vs log truth).
