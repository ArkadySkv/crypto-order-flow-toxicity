# Methodology — draft v0.1 (2026-12-06)

Skeleton. `[FILL: ...]` = verify against repo before submission. Anchored
canon: decisions #115, #156, #247, #257, #299; EXPERIMENTS.md; LESSONS.md.

## 1. Data

- Source: Binance public data archive (data.binance.vision). Streams: monthly
  aggTrades (execution tape) and monthly bookTicker (top-of-book snapshots),
  per instrument. `[FILL: exact futures/um vs spot paths per stream/instrument;
  bookTicker daily-availability cutoffs — BTC daily exists only from
  2023-05-16 (EXPERIMENTS.md).]`
- Instruments: BTCUSDT, ETHUSDT (majors), DOGEUSDT (thin, retail-heavy),
  SOLUSDT (added 2026-12-06; partial coverage). AggTrades tier fingerprint is
  unified: all instruments convert an 8-column spot CSV to a 7-column canon
  (`is_best_match` dropped, schema-aware conversion by actual field count).
- Integrity protocol: archive CRC inside the zip is the HARD gate; the
  portal-side SHA-256 CHECKSUM is advisory only — portal revisions were
  observed (#257). A mismatch with a stable expected sha but a varying
  actual sha across attempts indicates transport corruption (resume onto a
  truncated file), not a source revision. Coverage gate: a month passes only
  with a span close to a calendar month. `[FILL: per-symbol month x stream
  coverage table.]`

## 2. Label construction

- Econ label (`adverse_bps`): signed adverse move of a maker at the moment of
  a trade, computed from the book mid vs future mid with the aggressor sign
  (`is_buyer_maker`). Binary econ event = adverse move exceeding
  1.00 bps (canonical; byte-equal to ADVERSE_BPS_THRESHOLD in walk_forward.py). A SIGN AUDIT (mean adverse materially positive for a
  maker) runs in-pipeline before any model training — economic sanity is a
  gate, not a one-off check (L9).
- Legacy contrast label (`is_toxic`): pure direction — the mid moves in the
  aggressor direction within 500 ms; no threshold by construction. Its
  history (three label regimes across build batches, forensics via the Oct
  arbiter) is documented in EXPERIMENTS.md and motivates the econ-primary /
  is_toxic-contrast dual-model design (L2).
- `[FILL: exact adverse_bps equation; fill model — gamma (adverse-linked
  fills), lambda (uniform), spread grid; matched-baseline definition.]`

## 3. Features

- v1 (per-trade microstructure): `transact_time`, `is_toxic`, `ofi`,
  `vpin_approx`, `book_mid`, `dir_move`, `[FILL: full column list]`.
- v2: 15 rolling-window features (vpin_smooth, ofi_300s, volume_60s,
  trade_rate_60s, toxic_lag1/lag10, vol_100, ret_5s, `[FILL: remainder]`).
- v2a: severity quantiles `adverse_sev_p90_1d` / `adverse_sev_p99_1d` —
  1-day rolling quantiles of the aggressor-signed adverse move, `shift(1)`
  point-in-time safe. Validated approximation against BTC 2023-12 ground
  truth: p90 corr .986 / medabs .91; p99 corr .993 / medabs 2.76 (#156).
- Stage contracts: walk-forward consumes ONLY v2a files; build_v2a takes an
  explicit comma-joined month list; v2a columns are anchored to the BTC
  reference schema (bit-compatible across instruments, preflight-verified).
- Provenance: no silent edits — every cleaning is a named, rerunnable script
  (L15); `[FILL: git init status — L3 risk must be closed before submission.]`

## 4. Experimental design

- Expanding-window walk-forward: train = all available v2a months strictly
  before the test month; per-month row cap (`--sample 4,000,000`) with
  monthly stratified sampling `[FILL: exact sampler]`.
- Filter evaluation: reject top-k% by model score, k in {10, 20, 30};
  paired gain vs matched baseline (same fill model); oracle ceiling per
  fold; share of oracle captured at top-20%.
- H2 fill-model grid: gamma {0.05, 0.10, 0.20} x lambda {0.3, 0.5, 0.7,
  1.0} x spread {0.25, 0.50, 1.00}; PASS = Total >= matched baseline on all
  grid points (like-for-like per fill model).
- H3 session design: Asian / London / NY / Late_NY in UTC; day-of-week;
  hourly adverse profile; heterogeneity judged by 95% CI overlap of paired
  gains across sessions.
- H4 (pre-registered): filter value at top-20% larger in thin-book states;
  thinness defined L1 depth = best_bid_qty + best_ask_qty from monthly book parquet; per-second LAST snapshot (own last-ms ts); rolling 60s mean; merged to trades by merge_asof(backward) — strictly point-in-time; terciles computed WITHIN the test month; PASS criterion: median over folds of capture@top-20(thin) - capture@top-20(thick) >= +3.0pp (#247, #342).
  H5 (pre-registered): coherence/lead-lag concentrated at seconds-to-minutes
  scales (Hayashi & Koike 2018). Criteria unchanged by literature anchors
  (#247).

## 5. Statistical inference

- Bootstrap 95% CIs on paired gains; PSR/DSR on final Sharpe (#299) with
  explicit DSR-count accounting `[FILL: current count]`.
- Planned: walk-forward permutation test — label shuffling within the test
  month to build the empirical null for AUC and gain (#321); p-value mining
  prohibition from the permutation literature applies.
- Multiple-comparisons register: hypotheses pre-registered with criteria;
  expected signs pre-stated from literature so FAILs remain interpretable.

## 6. Coverage & limitations (living section)

- SOL partial: 2 folds (tests 2023-12, 2024-01); 2023-09 excluded (no
  bookTicker archive at source); folds 2024-02/03 pending archives.
- DOGE: boundary of applicability — AUCe band 0.65-0.69, DSR fragility
  (#299), session CIs overlap.
- Single venue (Binance), single window (2023-06..2024-03), no queue-position
  simulation, maker-only economics assumed `[FILL: fee schedule numbers]`.
- Reproducibility: raw tier immutable with checksums; derive tier rebuilds
  from raw alone (L13); `[FILL: git history — pending]`.
