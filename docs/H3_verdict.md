# H3 — Session heterogeneity: when does the signal work?

**Registered criterion (per addendum FINAL ADDENDUM 2026-12-06):** H3 CLOSED —
HETEROGENEOUS on BTC+ETH (CI-disjoint max/min gains), PARTIAL on DOGE
(CIs overlap, smaller AUC spread).

## Result: CLOSED

### Per-session tables (test 2023-12; train 2023-06..11 for BTC, 10..11 for ETH/DOGE;
econ filter top-20%, spread=0.5, gamma=0.1, matched baseline)

**BTCUSDT** (n=33.0M, base 26.4%, mean adv +0.80 bps; OOS AUC econ 0.7614 / is_toxic 0.7829)
| session | n | share | adv | base% | AUCe | gain [95% CI] | oracle | verdict |
|---|---|---|---|---|---|---|---|---|
| Asian | 8,899,865 | 27.0% | +0.777 | 29.0% | 0.7865 | +0.278 [+0.201,+0.379] | +0.435 | SIGNIFICANT (+) |
| London | 6,119,767 | 18.6% | +0.667 | 26.5% | 0.7803 | +0.173 [+0.136,+0.222] | +0.341 | SIGNIFICANT (+) |
| NY | 14,022,221 | 42.5% | +0.852 | 33.7% | 0.7298 | +0.282 [+0.232,+0.342] | +0.471 | SIGNIFICANT (+) |
| Late_NY | 3,917,395 | 11.9% | +0.899 | 32.8% | 0.7694 | +0.341 [+0.259,+0.436] | +0.507 | SIGNIFICANT (+) |

**ETHUSDT** (base 32.4%, mean adv +0.92 bps; OOS AUC econ 0.7283 / is_toxic 0.7090)
| session | n | share | adv | base% | AUCe | gain [95% CI] | oracle | verdict |
|---|---|---|---|---|---|---|---|---|
| Asian | 7,096,399 | 28.2% | +0.903 | 32.7% | 0.7480 | +0.316 [+0.196,+0.471] | +0.509 | SIGNIFICANT (+) |
| London | 4,823,112 | 19.2% | +0.788 | 31.4% | 0.7404 | +0.156 [+0.128,+0.184] | +0.358 | SIGNIFICANT (+) |
| NY | 10,445,998 | 41.5% | +0.963 | 37.4% | 0.7021 | +0.268 [+0.228,+0.311] | +0.487 | SIGNIFICANT (+) |
| Late_NY | 2,793,585 | 11.1% | +1.004 | 35.7% | 0.7386 | +0.364 [+0.263,+0.487] | +0.556 | SIGNIFICANT (+) |

**DOGEUSDT** (base 38.2%, mean adv +0.97 bps; OOS AUC econ 0.6585 / is_toxic 0.6695)
| session | n | share | adv | base% | AUCe | gain [95% CI] | oracle | verdict |
|---|---|---|---|---|---|---|---|---|
| Asian | 2,079,895 | 33.0% | +1.116 | 43.6% | 0.6542 | +0.380 [+0.213,+0.596] | +0.994 | SIGNIFICANT (+) |
| London | 1,301,667 | 20.6% | +0.914 | 41.0% | 0.6532 | +0.219 [+0.136,+0.335] | +0.702 | SIGNIFICANT (+) |
| NY | 2,210,154 | 35.0% | +0.889 | 42.3% | 0.6536 | +0.201 [+0.144,+0.273] | +0.616 | SIGNIFICANT (+) |
| Late_NY | 715,052 | 11.3% | +0.883 | 38.0% | 0.6881 | +0.181 [+0.118,+0.255] | +0.687 | SIGNIFICANT (+) |

### Cross-session verdicts
- BTC: HETEROGENEOUS — best Late_NY +0.341 [+0.259,+0.436], worst London +0.173
  [+0.136,+0.222]; CIs DISJOINT; AUCe spread 0.0567.
- ETH: HETEROGENEOUS — best Late_NY +0.364 [+0.263,+0.487], worst London +0.156
  [+0.128,+0.184]; CIs DISJOINT; AUCe spread 0.0459.
- DOGE: PARTIAL — best Asian +0.380 [+0.213,+0.596], worst Late_NY +0.181
  [+0.118,+0.255]; CIs OVERLAP; AUCe spread 0.0349.

### Replicated 3/3
(i) every session SIGNIFICANT (+) on every instrument — no session with a
non-significant filter; (ii) Monday peak: +0.346 / +0.401 / +0.587 bps
(BTC/ETH/DOGE) — matches Kitvanitphasu et al. (2026) day-of-week toxicity.

### NOT replicated: session RANKING
Majors: Late_NY best, London worst. DOGE: Asian best (+0.380; mean adv +1.12 bps,
base 43.6% — highest session toxicity in the study), Late_NY worst.

### Interpretation anchors
London-weakest-on-majors contradicts the naive liquidity reading —
Mercik & Bedowska-Sojka (2025) periodicity of spreads/volatility, not a
liquidity proxy; retail-dominated thin coins peak in Asian hours.
Hourly adverse peaks (paper figures): BTC 02/22/17 UTC (+1.02/+1.00/+0.97);
ETH 02/19/22 (+1.31/+1.10/+1.09); DOGE 02/17 (+2.04/+1.11).

### Decoupling thread, instance #3 (session level)
NY has the LOWEST AUCe on both majors (0.7298 BTC, 0.7021 ETH) yet high econ
gains — joins the 2024-03 anomaly and the is_toxic wide-spread failure.
Methods additions: per-session tables + hourly adverse profile as paper figures.
Triangulation: DOGE weakness (AUCe 0.65–0.69) is independent of DSR fragility —
coherent bottleneck story for Discussion.

## Files
logs/session_{btc,doge,eth}.log (full); docs/HYPOTHESIS_v2_addendum.md (verdict).

## Links
- Mercik & Bedowska-Sojka (2025), SSRN 6401099 (working paper; MFC 2025) —
  https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6401099
- Kitvanitphasu, Kyaw, Likitapiwat, Treepongkaruna (2026), RIBAF — day-of-week.
