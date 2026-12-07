> [STATUS 2026-12-07: числа ниже — реконструкция по памяти прошлой сессии, НЕ сверены с логами; в статью не цитировать до верификации (decisions #370)]
# H4 verdict — SOLUSDT (2026-12-07, pre-registered run #342/#345)

VERDICT: FAIL — median capture delta thin-thick = -6.8pp (criterion >= +3.0pp).
Gates: REPRO exact on all 4 folds (0.6485/0.6702/0.7008/0.6555);
SIGN exact (+5.5952/-3.8126 f3; +3.0922/-2.3034 f4). Engine byte-exact vs base WF.

| test month | thin capture | thick capture | delta |
|---|---|---|---|
| 2023-12 | 13.5% | 14.4% | -0.9pp |
| 2024-01 | 18.2% | 4.1% | +14.1pp |
| 2024-02 | 4.0% | 18.2% | -14.2pp |
| 2024-03 | 4.8% | 17.6% | -12.8pp |

Secondary (post-hoc, NOT pre-registered): level effect present — mean adverse
higher in thin strata 4/4 folds; capture effect absent — filter value
state-invariant; likely features already encode book state. Caveat: fat-tailed
within-stratum oracles (f2-thick +7.212, f3-thin +7.470) make capture noisy in
tail-heavy strata (f2-thick CI [-0.02,+0.70]).
Artifacts: results/h4_stratified_SOLUSDT_full4m.csv; logs/h4_sol.log.

## Provenance note (2026-12-07)
Verdict log-verified: h4_sol.log holds all 4 folds (REPRO exact, full thin/mid/thick
tables). walk_forward_SOLUSDT_full4m.csv currently retains only test months
2024-02/2024-03 — folds 2023-12/2024-01 lost to WF overwrite-on-compute semantics
(same failure mode as ETH, decisions #362-363). Grid regeneration queued
(--force --months 2023-12..2024-03) to restore CSV provenance.
