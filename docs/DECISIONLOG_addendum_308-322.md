Decision Log — ADDENDUM entries 308-322 (2026-12-06, SOL day + H3 close, condensed from live session)

308. [H3 CONFIRMED + SOL RECOVERY: session breakdown BTC+ETH HETEROGENEOUS,
     CI-disjoint, replicated: Late_NY best (+.341/+.364), London worst
     (+.173/+.156), all sessions SIGNIFICANT(+); day-of-week Mon strongest
     — matches Kitvanitphasu; hourly peaks 02/17-19/22 UTC = paper figure.
     London-weakest contradicts naive liquidity reading -> Discussion point
     (Mercik & Bedowska-Sojka periodicity). THIRD decoupling instance: NY
     lowest AUCe yet high gain. SOL: chain killed per #307; book Feb/Mar
     resume, rebuild --only, v1+v2 features and WF after RAM frees -> 2
     folds today, Feb/Mar folds append on arrival.

309. [SOL RECOVERY STATE: aggTrades 7/10 after kill-truncation (CRC fails
     2023-10/11/2024-01 — all feature months, MANDATORY rerun); portal sha
     mismatch advisory 2023-10 = canon-note rule: CRC binding (#257),
     mismatch documented not deleted. rebuild_monthly --only SINGLE-VALUE
     (last flag wins) — per-month loop required. 2023-09 lacks book zip.

310. [POST-LOGOUT RECOVERY: all bg jobs dead (session crash) — process check
     mandatory before relaunch. aggTrades 9/10; 2023-10 CRC fails TWICE with
     DIFFERENT actual-sha per attempt vs fixed expected -> transport
     corruption; prime suspect resume onto truncated zip; fix: delete +
     clean redownload. Discovery queued: aggTrades zip -> trades parquet
     converter missing link. 2023-09 SKIPPED. Feature builder reads data/raw.

311. [CONVERSION LINK FOUND: convert_csv_duckdb.py = schema-aware CSV->parquet
     (8-col spot / 7-col futures, is_best_match dropped, tier fingerprint
     by actual NF). aggTrades 9/10, 2023-10 clean re-download in flight.

312. [POST-LOGOUT STATE + H3 CLOSED: processes clean. aggTrades 10/10 OK,
     2023-10 clean redownload 105s no advisory -> transport corruption via
     resume confirmed as root cause; canon: on CRC fail delete zip BEFORE
     rerun. unzip glob found NO zips in data/raw -> naming/extract unknown,
     full ls pending. H3 triplet: heterogeneity 3/3, Monday peak 3/3,
     ranking instrument-dependent (US best majors, Asian best DOGE: adv
     +1.12, base 43.6%); DOGE AUCe .65-.69 triangulates DSR #299 fragility.
     Canon block drafted; MAP H3 -> CLOSED.

313. [SOL INVENTORY: aggTrades ABSENT from data/raw listing despite 10/10 OK
     at 0s timings -> downloader stores in tier dir. Book parquets 2023-09..
     2024-01 in raw incl 2023-09 (unverified, non-blocking). Sequence fixed.

314. [SOL PIPELINE v3 SCRIPTED: discovery resolved — aggTrades in
     data/raw/aggTrades/SOLUSDT/; script: unzip -n -> 10x convert
     (idempotent) -> 2023-09 parked .nobook -> features v1 -> v2 ->
     WF full4m. All stages idempotent per logout incident.

315. [PIPELINE V3 RUNNING: conversion 10/10 OK (8-col spot canon), 2023-09
     parked, features v1/v2 -> WF in flight. WATCH: tier consistency check;
     builder behavior on 2024-02/03 trades w/o books.

316. [PIPELINE V3 COMPLETE: features v1/v2 built for available months;
     2024-02/03 gracefully skipped ("input not found") — builder iterates
     by available v1 inputs, no crash. Fingerprint RESOLVED: DOGE 8 cols ==
     SOL 8 cols -> unified spot canon. WF launch -> SIGN AUDIT gate.

317. [WF MONTH-DISCOVERY FAIL: walk_forward sees SOL v2 months = [] despite
     builder SUCCESS. Fingerprint resolved; diagnostics queued.

318. [WF ROOT CAUSE: walk_forward globs toxicity_features_v2a_* (line 62)
     but pipeline built only _v2_ -> missing build_v2a.py step. Canon
     lesson: v2 vs v2a stage distinction is a recurring trap; feature-build
     success != WF-readiness.

319. [V2A MONTH GAP: build_v2a produced ONLY 2024-01 from 4 v2 inputs.
     Diagnostics: interface check (months arg?).

320. [V2A INTERFACE RESOLVED: build_v2a takes SYMBOL + comma-joined months
     as argv[2]; bare call built only 2024-01. REF_COLS anchored to BTC v2a
     schema -> SOL bit-compatible with canonical instruments. Canon: new
     instrument chain = aggTrades -> convert -> book rebuild -> v1 -> v2 ->
     v2a(months!) -> WF; v2a months arg is stage 6 of 7.

321. [BOT QUESTION (user strategy digest): verdict = research-first. User's
     pipeline already exceeds digest methodology. ADD from digest: WF
     permutation test (shuffle labels, empirical null for AUC/gain) —
     queued after H5. Stack verdict: MQL5 inapplicable to Binance perp —
     Python ccxt/binance-futures-connector + DuckDB stands. Monetization
     constraint from own results: decoupling x3 means trade economics, not
     AUC; gain ~0.3 bps = fee level -> maker-only execution mandatory.
     Sequence: finish research -> minimal live maker experiment -> scale.

322. [SOL FOLDS LANDED: 2 folds, both econ-gain positive, CIs exclude zero
     (f1 +0.161 [+.149,+.172], f2 +0.224 [+.137,+.330]) -> filter sign "+"
     holds 4/4 instruments. AUCe 0.6485/0.6702 = DOGE band, NOT ETH band ->
     first empirical H4 hint: predictability falls with book thinness.
     Decoupling instance #4: fold2 AUC higher but oracle share 14%->7% while
     oracle ceiling 1.14->3.13 bps. Canon: H3 block insert, robustness table
     4 instruments ("filter positive everywhere; predictability ~ book
     thinness; econ value persists"; SOL partial, +2 folds pending books).
     Queue: H4 test plan, H5, WF permutation (#321), Tier-1 window active.
     v2a months-arg lesson embedded in Feb/Mar append procedure.
