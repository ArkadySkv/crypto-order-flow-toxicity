#!/usr/bin/env python3
"""h4_stratified.py - H4 book-state x toxicity stratified run (2026-12-06).

Pre-registered criterion (#247, UNCHANGED): PASS if
  capture@top-20%(thin tercile) - capture@top-20%(thick tercile) >= +3pp
evaluated per fold and aggregated across folds (median).
Depth measure: L1 (bid_qty + ask_qty) from the book parquet, rolling 60s
mean aligned to trade times. The CURRENT snapshot is observable at trade
time (unlike the label), so the rolling window may include it.
Terciles are computed WITHIN the test month (no cross-month scale leak).
Basis: Cont, Kukanov & Stoikov 2014 eqs (2)-(3): dP = beta*OFI + eps,
beta_i = c/AD_i^lambda, AD = interval mean of L1 queue sizes. Tercile
stratification is assumption-light wrt the free exponent lambda.

Usage:
  python3 src/h4_stratified.py SOLUSDT --probe      # print book schema first
  python3 src/h4_stratified.py SOLUSDT --tag full4m # the pre-registered run

Discipline: run ONCE, report whatever comes (#247 rule; p-value is not
squeezed by re-choosing tercile boundaries after seeing results).
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

PROC = Path("data/processed")

# Loud-failure policy (L4): unknown names are probed, not guessed.
BOOK_QTY_PAIRS = [("bid_qty", "ask_qty"), ("bid_size", "ask_size"),
                  ("quantity_bid", "quantity_ask"), ("bid_quantity", "ask_quantity")]
TIME_CANDIDATES = ["transact_time", "timestamp", "time"]
ECON_LABEL_CANDIDATES = ["adverse_bps", "econ_adverse_bps", "dir_move_bps"]
ADVERSE_THRESHOLD_BPS = 1.00          # [FILL: econ threshold per METHODOLOGY.md]
TOP_K = (0.10, 0.20, 0.30)
N_BOOT = 1000
CAPTURE_DELTA_PP = 3.0                # pre-registered PASS margin (#247)


def fail(msg):
    print(f"[FATAL] {msg}")
    sys.exit(1)


def v2a_months(symbol):
    files = sorted(PROC.glob(f"{symbol}_toxicity_features_v2a_*.parquet"))
    if not files:
        fail(f"no v2a months for {symbol} (glob *_toxicity_features_v2a_*)")
    return [f.stem.rsplit("_", 1)[-1] for f in files], files


def book_path(symbol, month):
    p = PROC / f"{symbol}_book_{month}.parquet"
    if not p.exists():
        fail(f"book parquet missing: {p}")
    return p


def probe_book(symbol, month):
    p = book_path(symbol, month)
    print(f"[PROBE] {p.name}: columns = {pq.read_schema(p).names}")
    sys.exit(0)


def detect_time_and_qty(schema_names):
    tcol = next((c for c in TIME_CANDIDATES if c in schema_names), None)
    pair = next(((b, a) for b, a in BOOK_QTY_PAIRS
                 if b in schema_names and a in schema_names), None)
    if tcol is None or pair is None:
        fail(f"book schema {schema_names}: run --probe and extend "
             f"TIME_CANDIDATES / BOOK_QTY_PAIRS mappings")
    return tcol, pair


def book_depth_series(symbol, month, window="60s"):
    """Point-in-time-safe L1 depth: rolling mean over PAST snapshots.

    The snapshot AT the trade timestamp is observable before/at execution,
    so including it is safe; only FUTURE data is forbidden.
    """
    p = book_path(symbol, month)
    schema = pq.read_schema(p).names
    tcol, (bcol, acol) = detect_time_and_qty(schema)
    df = pq.read_table(p, columns=[tcol, bcol, acol]).to_pandas()
    depth = pd.Series(
        df[bcol].astype("float64") + df[acol].astype("float64"),
        index=pd.to_datetime(df[tcol], unit="ms"),
    ).sort_index()
    return depth.rolling(window).mean()


def econ_label_column(names):
    lab = [n for n in ECON_LABEL_CANDIDATES if n in names]
    if len(lab) != 1:
        fail(f"econ label ambiguous/absent in {names}: {lab}; "
             f"set ECON_LABEL_CANDIDATES explicitly")
    return lab[0]


FEATURE_EXCLUDE = {
    "transact_time", "is_toxic", "future_mid", "is_buyer_maker",
    "session", "book_mid", "adverse_sev_p90_1d", "adverse_sev_p99_1d",
}


def train_and_predict(train_df, test_df, label_col):
    """[FILL] MUST mirror walk_forward.py exactly: same model, same params,
    same monthly row cap, same feature list. Stratified comparison is only
    meaningful against the SAME predictor as the base run. Verify the
    import/interface at first run; abort loudly if unavailable."""
    try:
        from walk_forward import fit_predict_canonical  # type: ignore
    except Exception as e:
        fail(f"cannot reuse walk_forward model ({e}); do NOT substitute a "
             f"different model for the stratified run - wire the canonical one")
    return fit_predict_canonical(train_df, test_df, label_col)


def metrics(pred, adverse, k):
    """Same definitions as the base WF: reject top-k% by score.

    gain   = mean(adverse | kept) - mean(adverse | all)
    oracle = mean(adverse | all) - mean(adverse | true-worst-k)
    capture = gain / oracle
    """
    n = len(pred)
    order = np.argsort(-pred)               # most toxic predicted first
    keep = order[int(np.ceil(k * n)):]
    worst = np.argsort(adverse)[:int(np.floor(k * n))]
    all_mean = adverse.mean()
    gain = adverse[keep].mean() - all_mean
    oracle = all_mean - adverse[worst].mean()
    boot = []
    rng = np.random.default_rng(7)
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(keep), len(keep))
        boot.append(adverse[keep[idx]].mean() - all_mean)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    capture = gain / oracle if oracle > 0 else np.nan
    return gain, lo, hi, oracle, capture


def run_fold(symbol, train_months, test_month, sample_cap, files_by_month):
    label_col = econ_label_column(
        pq.read_schema(files_by_month[test_month]).names)
    train = pd.concat([
        pq.read_table(files_by_month[m]).to_pandas().iloc[:sample_cap]
        for m in train_months], ignore_index=True)
    test = pq.read_table(files_by_month[test_month]).to_pandas()

    depth = book_depth_series(symbol, test_month)
    tt = pd.to_datetime(test["transact_time"], unit="ms")
    test = test.sort_values("transact_time")
    depth = depth.reindex(depth.index.union(tt).sort_values()).ffill()
    test["depth60"] = depth.reindex(tt.values).to_numpy()

    test = test.dropna(subset=["depth60"])
    test["stratum"] = pd.qcut(test["depth60"], 3,
                              labels=["thin", "mid", "thick"])
    pred = train_and_predict(train, test, label_col)
    adverse = test[label_col].to_numpy()
    econ_pos = (adverse > ADVERSE_THRESHOLD_BPS).astype(int)

    rows = []
    for s in ["thin", "mid", "thick"]:
        m = (test["stratum"] == s).to_numpy()
        if m.sum() < 1000:
            fail(f"stratum {s} too small ({m.sum()}) in {test_month}")
        auc = np.nan
        # AUC(econ) via rank statistic
        r = pd.Series(pred[m]).rank().to_numpy()
        n1, n0 = econ_pos[m].sum(), (1 - econ_pos[m]).sum()
        auc = (r[econ_pos[m] == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
        for k in TOP_K:
            g, lo, hi, o, c = metrics(pred[m], adverse[m], k)
            rows.append(dict(test_month=test_month, stratum=s, n=int(m.sum()),
                             auc_econ=round(auc, 4), k=k,
                             gain_bps=round(g, 4),
                             ci_lo=round(lo, 4), ci_hi=round(hi, 4),
                             oracle=round(o, 4), capture=round(c, 4)))
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("symbol")
    ap.add_argument("--tag", default="full4m")
    ap.add_argument("--sample", type=int, default=4_000_000)
    ap.add_argument("--probe", action="store_true")
    args = ap.parse_args()

    months, files = v2a_months(args.symbol)
    files_by_month = dict(zip(months, files))
    if args.probe:
        probe_book(args.symbol, months[0])

    from walk_forward import MIN_TRAIN_MONTHS  # [FILL] same constant as WF
    out = []
    for i in range(MIN_TRAIN_MONTHS - 1, len(months)):
        train_m, test_m = months[:i], months[i]
        print(f"fold -> {test_m}: train {train_m}")
        out.append(run_fold(args.symbol, train_m, test_m,
                            args.sample, files_by_month))
    res = pd.concat(out, ignore_index=True)
    csv = PROC / f"h4_stratified_{args.symbol}_{args.tag}.csv"
    res.to_csv(csv, index=False)
    print(f"[SUCCESS] {res.shape[0]} rows -> {csv.name}")

    # Pre-registered verdict (#247): median thin-thick capture delta @top-20%
    piv = (res[res.k == 0.20]
           .pivot_table(index="test_month", columns="stratum", values="capture"))
    piv["delta_pp"] = (piv["thin"] - piv["thick"]) * 100
    verdict = "PASS" if piv["delta_pp"].median() >= CAPTURE_DELTA_PP else "FAIL"
    print(piv.round(4).to_string())
    print(f"[H4 VERDICT] median capture delta thin-vs-thick @top-20%: "
          f"{piv['delta_pp'].median():+.1f}pp -> {verdict} "
          f"(criterion +>={CAPTURE_DELTA_PP}pp, #247)")


if __name__ == "__main__":
    main()
