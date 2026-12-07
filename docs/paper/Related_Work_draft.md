# Related Work — skeleton (drafted 2026-12-05, paper PARKED; numbers from canon, placeholders marked)

## 2.1 Flow toxicity and adverse selection
Kyle (1985) grounds adverse selection; Easley, Lopez de Prado & O'Hara (2012) operationalize flow
toxicity as VPIN; Hasbrouck (2007) provides the empirical impact framework. Position: we treat
toxicity as an out-of-sample PREDICTION target and an EXECUTION variable, not only an indicator.

## 2.2 Order flow imbalance and the limit order book
Cont, Kukanov & Stoikov (2014): OFI definition (our `ofi` feature), price-impact slope ~ 1/depth.
Xu & Gould (2019): MLOFI improves OOS fit with depth — we are L1-only (bookTicker), stated as
limitation. Gould & Bonart (2016): queue imbalance predicts next mid-move direction, strongest
for large-tick assets — the methodological template for H4.

## 2.3 ML detection of toxic flow: benchmarks
Cartea, Duran-Martin & Sanchez-Betancourt (2023): closest methodological analog (toxic-trade
classification, LogReg benchmarks, externalization strategy). Our LightGBM-vs-LogReg design maps
onto their framework; DeLong et al. (1988) supplies the formal AUC comparison.

## 2.4 The VPIN critique — and our decoupling
Andersen & Bondarenko (2013): under near-perfect classification, VPIN-like measures lose their
apparent forecast power; mechanical correlation with volume/volatility explains part of it.
Parallel in our data: AUC(is_toxic) and AUC(econ) are near-identical while the economic SIGN
diverges (the legacy label systematically REJECTS profitable trades). H4/H5 are the structural
test of what the legacy label actually measures.

## 2.5 Execution economics and fill realism
Avellaneda & Stoikov (2008): maker spread/risk trade-off (motivation only). Albers et al. (2025):
fill probability vs post-fill returns trade-off on Binance — the exact risk of fill=1 assumptions;
answered by our adverse-linked fill grid. Bailey & Lopez de Prado (2014): PSR/DSR on final Sharpe.

## 2.6 Sessions
Mercik & Bedowska-Sojka (2025): intraday periodicity of spreads/volatility despite 24/7 trading
(H3 motivation). Kitvanitphasu et al. (2026): time-zone/day-of-week effects in VPIN for BTC —
supports session_code as a feature.

## 2.7 Positioning (what is new)
(1) predictability-vs-value decoupling, replicated two assets x out-of-year; (2) maker PnL
simulator with explicit fills (vs Rajendran & Singaravelu 2026 who exclude fees/slippage/queue);
(3) session-localized toxicity (H3); (4) structural book-state test (H4) and scale-resolved
lead-lag (H5) of WHY the legacy label fails economically.
