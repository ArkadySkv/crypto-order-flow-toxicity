# Scientific Papers & References

Status: v4.0 (2026-12-05) — full rewrite consolidating v2.0 + v3.0 anchors.
New in v4.0: per-paper READING GUIDE (which sections to read, per hypothesis),
corrected attribution (Gould & Bonart, not Gould & Mason), reading-priority tiers.
All entries carry a Citation status; anything unverified is flagged for
verification BEFORE References assembly.

Reading rule (#247): anchors inform design and Related Work only; PASS/FAIL
criteria of H4/H5 are pre-registered and literature CANNOT modify them.

Ryabov (2025) removed per project decision (inaccessible as a source).

---

## H1: Microstructural signal (does order-flow toxicity exist as a measurable signal?)

* **Easley, D., Lopez de Prado, M. M., & O'Hara, M. (2012).** *Flow Toxicity and Liquidity in a High-Frequency World.* The Review of Financial Studies, 25(5), 1457-1493.
    * **Role:** Foundational VPIN paper. Our `vpin_approx` is a tick-based adaptation to aggTrade flow — cite as an *adaptation*, never a "simplified version".
    * **READ:** Introduction; Section 2 (VPIN mechanics incl. bulk volume classification). SKIP technical appendices and the 2010 flash-crash replication.
    * **Citation status:** published, verified.

* **Cont, R., Kukanov, A., & Stoikov, S. (2014).** *The Price Impact of Order Book Events.* Journal of Financial Econometrics, 12(3), 47-88.
    * **Role:** Canonical OFI definition used in `toxicity_features.py` (cite in the "Formulas & Definitions" block). ALSO serves H4: depth-dependence of impact (slope ~ 1/depth) is the theoretical basis of the H4 expected sign.
    * **READ:** Sections 2-3 (OFI definition, price-impact regression), Table 1. SKIP asymptotic derivations.
    * **Citation status:** published, verified.

* **Kyle, A. S. (1985).** *Continuous Auctions and Insider Trading.* Econometrica, 53(6), 1315-1335.
    * **Role:** Theoretical foundation of adverse selection and Kyle's lambda.
    * **READ:** Model intuition and the lambda definition (Section 2). No need for the full equilibrium algebra.
    * **Citation status:** published, verified.

* **Hasbrouck, J. (2007).** *Empirical Market Microstructure.* Oxford University Press.
    * **Role:** Empirical framework for price impact / lambda estimation from trade data.
    * **READ:** Part III chapters on trade impact and information (VAR / impulse-response); return when writing the impact-benchmark subsection.
    * **Citation status:** published, verified.

* **DeLong, E. R., DeLong, D. M., & Clarke-Pearson, D. L. (1988).** *Comparing the Areas under Two or More Correlated ROC Curves: A Nonparametric Approach.* Biometrics, 44(3), 837-845.
    * **Role:** Formal AUC comparison test (LightGBM vs LogReg on the same test rows). Already implemented; cite in Results.
    * **READ:** Section 2 (test statistic for correlated curves) + critical values. SKIP the simulation study.
    * **Citation status:** published, verified.

## H2: Execution economics (can toxicity filtering be turned into measurable PnL?)

* **Rajendran, S., & Singaravelu, D. (2026).** *Order-flow toxicity in cryptocurrency perpetual futures: Order flow signals, price-impact persistence, and the limits of volatility-based metrics.* International Review of Economics & Finance (accepted).
    * **Role:** Direct benchmark (Bybit BTC/ETH perps, GB with 19 microstructure features, 360 OOS days). CRITICAL caveat for Related Work: no distinguishable persistence advantage; fees/slippage/queue/funding EXCLUDED — strengthens our contribution (maker simulator with fees; session feature H3).
    * **READ:** Methodology (feature set — compare against ours), results tables, limitations paragraph on excluded costs. SKIP derivations.
    * **Citation status:** accepted journal article; verify volume/pages when the issue ships.

* **Bailey, D. H., & Lopez de Prado, M. M. (2014).** *The Deflated Sharpe Ratio.* The Journal of Portfolio Management, 40(5), 94-107.
    * **Role:** Statistical validation of the FINAL maker-sim Sharpe (not AUC). Implementation: `src/psr_dsr.py`.
    * **READ:** PSR and DSR formulas + the section on when DSR is required (effective sample size, autocorrelation, skew-kurtosis). SKIP the probability proofs.
    * **Citation status:** published, verified.

* **Avellaneda, M., & Stoikov, S. (2008).** *High-frequency trading in a limit order book.* Quantitative Finance, 8(3), 217-224.
    * **Role:** Motivation only: spread-vs-inventory-risk trade-off behind our maker simulation. We cite the trade-off, not transplant the model.
    * **READ:** Model setup + reservation-price intuition (Sections 1-2, one page). SKIP asymptotics and closed-form sections.
    * **Citation status:** published, verified.

* **Albers, J., Cucuringu, M., Howison, S., & Shestopaloff, A. Y. (2025).** *The market maker's dilemma: Navigating the fill probability vs. post-fill returns trade-off.* arXiv:2502.18625.
    * **Role:** Central empirical anchor for H2 limitations: negative correlation between maker fill probability and post-fill returns on Binance BTC-perps (mean expected maker return ~ -0.8 bp) — exactly the risk our fill=1 assumption creates. Answered by `src/sensitivity_analysis.py` (adverse-linked fill grid).
    * **READ:** Abstract; the empirical section documenting the fill/post-fill trade-off; implications-for-market-makers section. SKIP the theoretical model.
    * **Citation status:** arXiv preprint (also SSRN); verify venue before final submission.

* **Cartea, R., Duran-Martin, G., & Sanchez-Betancourt, L. (2023).** *Detecting Toxic Flow.* arXiv:2312.05827.
    * **Role:** Closest methodological analog: ML toxic-trade prediction with LogReg benchmarks and an externalization strategy. Our LightGBM-vs-LogReg design maps onto their framework.
    * **READ:** Problem setup; logistic-regression benchmark section; externalization strategy section. SKIP appendix proofs and dealer-theory derivations.
    * **Citation status:** arXiv verified; verify journal-of-record before submission.

## H3: Session heterogeneity (when does the signal work?)

* **Mercik, A., & Bedowska-Sojka, B. (2025).** *When Markets Never Sleep: Intraday Liquidity Patterns and Volatility Effects in Cryptocurrency Trading.* SSRN Working Paper No. 6401099; also presented at MFC 2025, Warsaw. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6401099
    * **Role:** H3 motivation: despite 24/7 trading, significant daily and intraday periodicities in spreads/volatility (15-min data, Binance + Coinbase); supports session_local/`session_code` features.
    * **READ:** Empirical section on intraday patterns; conclusions. SKIP estimator methodology details.
    * **Citation status:** cite as "SSRN Working Paper", not journal publication. Do not confuse with the separate Mercik, Karim & Zaremba cross-sectional anomalies paper.

* **Kitvanitphasu, A., Kyaw, K., Likitapiwat, T., & Treepongkaruna, S. (2026).** *Bitcoin wild moves: Evidence from order flow toxicity and price jumps.* Research in International Business and Finance.
    * **Role:** Directly supports `session_code` as a feature (H3 motivation, Results): time-zone/day-of-week effects in VPIN for BTC.
    * **READ:** The time-zone/day-of-week results section. SKIP the VPIN-construction recap (we have our own adaptation).
    * **Citation status:** verify volume/pages before References assembly.

## H4: Book-state x toxicity (REGISTERED, parked — anchors only)

* **Gould, M. D., & Bonart, J. (2016).** *Queue Imbalance as a One-Tick-Ahead Price Predictor in a Limit Order Book.* arXiv:1512.03492; journal version: Market Microstructure and Liquidity. [ATTRIBUTION CORRECTED in v4.0 — earlier draft said "Gould & Mason"; Bonart is the co-author of record]
    * **Role:** Methodological anchor: logistic regression between queue imbalance and next mid-move; effect strongest for large-tick instruments. Their classifier-vs-null comparison format maps onto our +>=3pp capture criterion.
    * **READ:** Sections 3-4 (predictor construction, logistic results) + AUC tables. SKIP the market-microstructure survey parts.
    * **Citation status:** arXiv verified; verify journal issue/pages before submission.

* **Xu, K., & Gould, M. (2019).** *Multi-Level Order-Flow Imbalance in a Limit Order Book.* arXiv:1907.06230.
    * **Role:** Benchmark for the book-state vector; OOS fit improves with each added level (Nasdaq, 6 stocks). Honest caveat: bookTicker = L1 only — we test the single-level variant and say so in Methods/Limitations.
    * **READ:** Sections 3-4 (MLOFI construction; OOS fit by number of levels). SKIP the cross-asset robustness appendix.
    * **Citation status:** arXiv verified; check journal-of-record before submission.

* **Cont, R., Kukanov, A., & Stoikov, S. (2014).** (dual role — see H1)
    * **H4 role:** impact slope ~ 1/depth and OFI-as-adverse-selection reading = theoretical basis for the expected sign: filter value larger on thin books.
    * **READ:** Re-read the depth-dependence part of Section 3 only.

## H5: Spectral / coherence (REGISTERED, parked — anchors only)

* **Hayashi, T., & Koike, Y. (2018).** *Wavelet-Based Methods for High-Frequency Lead-Lag Analysis.* SIAM Journal on Financial Mathematics, 9(4), 1208-1248. DOI: 10.1137/18M1166079.
    * **Role:** Method anchor: scale-by-scale lead-lag with asymptotics under stochastic volatility AND irregular sampling — closest match to non-uniform Binance event timestamps; scale-localized coherence between minute-level toxicity and second-level price.
    * **READ:** Section 2 (method overview) and Section 4 (empirical procedure). SKIM theory Section 3; read the simulation subsection to know what breaks at our sample sizes.
    * **Citation status:** published, verified (SIAM, 2018).

## Cross-cutting (Related Work / Discussion)

* **Andersen, T. G., & Bondarenko, O. (2013).** *Assessing Measures of Order Flow Toxicity via Perfect Trade Classification.* CREATES Research Paper 2013-43.
    * **Role:** Their mechanical-correlation critique of VPIN mirrors our predictability-vs-value decoupling (near-identical AUC of is_toxic and econ labels with OPPOSITE economic sign, replicated two assets x out-of-year). H4/H5 = the structural test of WHAT the legacy label actually measures.
    * **READ:** Perfect-trade-classification construction + results section on loss of forecast power under near-perfect classification. SKIP the flash-crash debate section.
    * **Citation status:** working paper verified; the published family (incl. "VPIN and the Flash Crash", JF 2014) — verify journal-of-record for THIS title before submission.

---

## Reading priority (do NOT read everything)

| Tier | Papers | Why |
|---|---|---|
| 1 (before any H4/H5 run) | Cont et al. Sec 3 depth part; Gould & Bonart Sec 3-4; Hayashi & Koike Sec 2+4 | expected signs + method templates |
| 2 (before Methods writing) | Easley et al. Sec 2; Cartea et al. setup+LogReg; Albers et al. empirical | adaptation justification, analog, fill realism |
| 3 (before submission) | rest (Kyle, Hasbrouck, DeLong, B&LdP, Avellaneda-Stoikov, A&B 2013, sessions) | citation completeness, not design |

## Where each source maps to the codebase

| Source | Feature / method | Paper section |
|---|---|---|
| Easley et al. (2012) | `vpin_approx` (tick adaptation) | Methods, Related Work |
| Cont et al. (2014) | `ofi`; H4 depth hypothesis | Formulas & Definitions; H4 design |
| Cartea et al. (2023) | LogReg benchmark, externalization | Methods, Strategy comparison |
| Kitvanitphasu et al. (2026) | `session_code` | H3 motivation, Results |
| Gould & Bonart (2016) | book-state feature (H4) | H4 design, Related Work |
| Xu & Gould (2019) | MLOFI single-level caveat (L1-only) | H4 Methods, Limitations |
| Hayashi & Koike (2018) | scale-by-scale lead-lag (H5) | H5 Methods |
| Andersen & Bondarenko (2013) | VPIN critique framing | Related Work, Discussion |

## Reading log update (2026-12-07)
- Andersen & Bondarenko (2013): READ + claims audit PASSED from full file.
  Verified: 99.95% classification (auctions 0.024% vol, strictly-inside 0.048%,
  residual split 50/50), CME platform homogeneity, eq(5) BBBSSSSB example
  (50%→25%→0%), imbalance-return corr 0.53, Table 4 (RA-RB 0.96; RA-VIX −0.72;
  RA-RV −0.62), Table 8 (VPIN^P t=29.38; VPIN^R t=−1.33; R̄² 81.97; P99 dummy
  null; R̄² 82.00), BVC γ-corr 0.86/0.84 vs RA 0.53, ATS-VIX −0.84 (Panel B;
  Panel A −0.79). PENDING VERIFICATION: exact location of the conclusion
  sentence on diminishing depth + increasing spreads (sec 10) — locate before
  quoting verbatim in paper.
- Hayashi & Koike (2018): READ (secs 2, 4; sec 3 skimmed). Verified from file:
  LA(20) primary (j ≤ 6 robust incl. missing obs), LA(8) robustness, Haar
  inferior (j ≥ 3), MAD 10–15s at j = 7–8 (π = 0.5), empirical grid ±300s/1s,
  sim grid {l·τ_J: |l| ≤ 60}, HRY degrades to single lag −1s (their footnote 4),
  empirical signature: negative lags, |θ̂_j| grows with scale, day-stable j ≤ 6.
  NOT from their paper (ours): permutation null, Holm correction.
