# H6 (pre-registered 2026-12-08, BEFORE any tests outside the BTC sample)

## Hypothesis
The sign of the lead-lag statistic depends on the aggregation horizon of toxicity:
at 1m it is predominantly positive (toxicity leads price, continuation),
at 5m predominantly negative (reversal).

## Sample origin and status
Exploratory observation on the perm-999 run of BTCUSDT, FAIL months
(2023-06..2024-03 minus PASS): 1m positive-dominant, 5m negative-dominant
in the same months; 2023-07 mirrors it; 2023-10 and 2024-03 — all 6 scales
of 5m significantly negative. 69/72 verdict cells are significant after
Holm; zero calibration is clean (all |z| >= 3.3 with the correct effective
n = n_1s / 2^j).
THE ENTIRE BTCUSDT 2023-06..2024-03 window is declared in-sample for
discovery — including the PASS months (08 6|5, 12 3|3, 01 4|5, 02 6|5:
both horizons positive-dominant).

## Criterion (fixed before the test)
Out-of-sample symbols: ETHUSDT, DOGEUSDT (perm-199).
- Level "sign-consistent": >=4/8 of all scales of the level significant
  (q_holm < 0.05) and >=2/3 of the significant ones share the level's
  dominant sign.
- Month "supports H6": 1m agrees with the dominant '+' sign AND 5m with
  the dominant '-' sign.
- H6 confirmed: >=60% of out-of-sample months support it.
- Rejection without kill: <60%, but no symbol shows a stable inverted
  pattern — recorded as "not portable", the sign structure remains
  BTC-specific.

## Prohibited before the result
Changing the criterion, adding levels/variants/symbols after viewing the
results; selecting month subsets post hoc.
2023-06..09 logs (FATAL: missing v2a parquet) archived to
logs/fatal_missing_v2a_2023-06_09/ — evidence preserved, logs/ cleaned.
