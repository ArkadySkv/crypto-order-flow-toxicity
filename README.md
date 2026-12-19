# Detecting Order Flow Toxicity in Cryptocurrency Perpetual Futures

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![LightGBM](https://img.shields.io/badge/LightGBM-4.x-green.svg)](https://lightgbm.readthedocs.io/)
[![DuckDB](https://img.shields.io/badge/DuckDB-1.x-yellow.svg)](https://duckdb.org/)
[![SSRN](https://img.shields.io/badge/SSRN-Working%20Paper%207704859-blueviolet.svg)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7704859)

End-to-end research pipeline for detecting **order flow toxicity** (adverse selection) in
cryptocurrency perpetual futures markets: ingestion of Binance aggTrades + L2 book data,
microstructure feature engineering, walk-forward model evaluation with permutation testing,
and pre-registered hypothesis verification (H1-H7) across four instruments
(BTCUSDT, ETHUSDT, SOLUSDT, DOGEUSDT), 2023-10 .. 2024-03.

**Status:** SSRN Working Paper (No. 7704859). Companion paper #2 (walk-forward + permutation
methodology, strategy layer) in preparation.

## Key results (H1-H7, pre-registered)

| Hypothesis | Verdict | Headline evidence |
|---|---|---|
| H1 - toxicity is predictable OOS | **PASS** | AUC(econ) 0.7537 BTC / 0.7283 ETH; walk-forward median AUCe 0.7744 (BTC), 0.7249 (ETH); permutation p ~ 0.001 across folds |
| H2 - statistical significance (DSR) | **PASS** | Deflated Sharpe Ratio 1.000 on majors; DOGE marginal (0.87-0.99) |
| H3 - session heterogeneity | **CLOSED (HETEROGENEOUS)** | All sessions significant on all instruments; majors: best Late_NY, worst London; DOGE: best Asian session (base toxicity 43.6%) |
| H4 - label validity | **FAIL (label) / verified** | Registered criterion not met for the binary label; level effect 18/18; DOGE mismatch traced to a parser artifact, 17/18 exact after verification |
| H5 - spectral structure | **PARTIAL PASS (4/10)** | Spectral/permutation evidence present but not uniform across cells |
| H6 - signal portability | **NOT PORTABLE (50%)** | 8/16 instrument-months support cross-horizon consistency |
| H7 - frozen-theta strategy layer | **NOT SUPPORTED** | mean_R = -0.1469, sharpe_m = -0.211, winrate = 0.382, p* = 0.565 (281 trades) |

A recurring finding: the binary `is_toxic` label is predictable (AUC 0.74) but ranks the wrong
cost - the economic target (adverse selection > 1 bps) dominates. See `docs/H1_verdict.md`.

## Pipeline

1. **Ingestion** - Binance Vision monthly dumps (`scripts/btc_futures_download.py`,
   `scripts/ingest_job.sh`, `scripts/ingest_wave.sh`, `src/ingest_months.py`).
2. **Bars** - 1-minute bars from aggTrades (`scripts/build_bars1m.py`).
3. **Features** - v2t microstructure features (`scripts/build_v2t_month.py`,
   `src/toxicity_features_v2t.py`); DuckDB-backed loading (`src/convert_csv_duckdb.py`,
   `src/fast_loader.py`).
4. **Walk-forward evaluation** - expanding grid, minute-clustered labels
   (`src/wf_perm_test.py`, `src/phase_h_select.py`, `src/phase_h_stage2.py`).
5. **Significance** - permutation tests for AUC and economic gain
   (`src/phase_perm_test.py`), saved to `results/wf_perm_*.json`.
6. **Session / OOS analysis** - stratified and out-of-sample evaluation
   (`src/phase_h_stage2b.py`, `src/phase_oos_eval.py`).
7. **Strategy layer (frozen)** - pre-registered spec frozen before the test
   (`scripts/freeze_h7.py`, `src/h7_signal.py`, `src/h7_backtest.py`), verdict in
   `results/h7_verdict_20261218.txt`.

## Repository layout

```
crypto-order-flow-toxicity/
├── docs/                  # H1-H7 verdicts and pre-registrations
├── src/                   # feature engineering, walk-forward, perm tests, H7 layer
├── scripts/               # ingestion, bar/feature builders, job runners
├── notebooks/             # EDA and results figures
├── results/               # perm-test JSONs, verdict txt/csv artifacts
├── paper2/figures/        # manuscript figures (fig1_auc_perm, fig2_horizon_probe,
│                          # fig3_breakeven, fig4_strata_gain)
├── requirements.txt
└── README.md
```

## Data

Raw data (terabyte-scale aggTrades and L2 parquet files) is **not included** in this repo -
download it with the ingestion scripts above. Only derived artifacts (permutation-test results,
verdicts, per-month strategy CSVs) are committed.

## Running

```bash
pip install -r requirements.txt

# ingest a month, build bars and v2t features
bash scripts/ingest_job.sh
python3 scripts/build_bars1m.py
python3 scripts/build_v2t_month.py

# walk-forward + permutation significance
python3 src/wf_perm_test.py
python3 src/phase_perm_test.py

# frozen H7 strategy layer
bash scripts/h7_job.sh
```

## Citation

```bibtex
@misc{skvorcov2026toxicity,
  title={Detecting Order Flow Toxicity in Cryptocurrency Perpetual Futures:
         A LightGBM Approach Using L2 Microstructure Features},
  author={Skvorcov, Arkadii O.},
  year={2026},
  howpublished={SSRN Working Paper No. 7704859},
  url={https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7704859},
  primaryClass={q-fin.TR}
}
```

## License

See `LICENSE`.
