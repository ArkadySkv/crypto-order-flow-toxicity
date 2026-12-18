#!/usr/bin/env python3
"""h4_stratified.py — H4 book-state x toxicity stratified run (final, 2026-12-07).

Pre-registered criterion (#247, UNCHANGED):
  PASS if capture@top-20%(thin) - capture@top-20%(thick) >= +3.0pp,
  per fold, aggregated by MEDIAN across folds.

Canonical engine: load_month, FEATURES, ADVERSE_BPS_THRESHOLD, MIN_TRAIN_MONTHS,
N_BOOT, SEED, AUC_SAMPLE, CEILING_FRAC, clustered_boot_ci are IMPORTED from
src/walk_forward.py. Model params and train sampler are byte-exact mirrors of
evaluate_fold (L150-218, sed-verified 2026-12-07). Gain/oracle/capture
definitions mirror base WF exactly (incl. sign).
Depth: L1 (best_bid_qty+best_ask_qty) from book parquet; per-second LAST
snapshots labeled with their own last-ms ts -> merge_asof(backward) is strictly
point-in-time. Terciles within the test month.
REPRO GATE: per-fold whole-month AUCe (same subsample procedure as base)
must match the base run within +-0.01 — abort before reporting.
FATALs raised before any stratified number are wiring aborts, not results —
they do not consume the single pre-registered run (#247).
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import lightgbm as lgb
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parent))

from walk_forward import (
    FEATURES,
    ADVERSE_BPS_THRESHOLD,
    MIN_TRAIN_MONTHS,
    N_BOOT as WF_N_BOOT,
    SEED as WF_SEED,
    AUC_SAMPLE,
    CEILING_FRAC,
    load_month,
    clustered_boot_ci,
)

PROC = Path("data/processed")
RAW = Path("data/raw")
OUT_DIR = Path("results")

BOOK_DIRS = [RAW, PROC]                                  # books flat in data/raw/ (#337)
BOOK_QTY_PAIRS = [("best_bid_qty", "best_ask_qty"),       # actual schema (#338)
                  ("bid_qty", "ask_qty"),
                  ("bid_size", "ask_size"),
                  ("quantity_bid", "quantity_ask"),
                  ("bid_quantity", "ask_quantity")]
TIME_CANDIDATES = ["transact_time", "timestamp", "time"]

SAMPLE_N = 4_000_000          # mirror base WF --sample mode
NUM_BOOST_ROUND = 300         # mirror evaluate_fold
DEPTH_WINDOW = "60s"
TOP20_FRAC = 0.20             # = CEILING_FRAC (asserted below)
CAPTURE_DELTA_PP = 3.0        # pre-registered PASS margin (#247)

# REPRO GATE — SOL base run (walk_forward_SOLUSDT_full4m.csv / Table 1).
# Majors: update from their own walk_forward CSVs BEFORE their runs.
REPRO_GATE_AUC = {"2023-12": 0.6485, "2024-01": 0.6702,
                  "2024-02": 0.7008, "2024-03": 0.6555}

AUC_TOL = 0.01
# SIGN GATE reference (v1 audits; soft-compare — dropna may shift slightly):
SIGN_GATE_REF = {"2024-02": (5.5952, -3.8126), "2024-03": (3.0922, -2.3034)}


def fail(msg):
    print(f"[FATAL] {msg}")
    sys.exit(1)


def v2a_months(symbol):
    files = sorted(PROC.glob(f"{symbol}_toxicity_features_v2a_*.parquet"))
    if not files:
        fail(f"no v2a months for {symbol} (glob *_toxicity_features_v2a_*)")
    return [f.stem.rsplit("_", 1)[-1] for f in files]


def book_path(symbol, month):
    name = f"{symbol}_book_{month}.parquet"
    for d in BOOK_DIRS:
        if (d / name).exists():
            return d / name
    fail(f"book parquet not found in {BOOK_DIRS}: {name}")


def probe_book(symbol, month):
    p = book_path(symbol, month)
    print(f"[PROBE] {p}: columns = {pq.read_schema(p).names}")
    sys.exit(0)


def detect_time_and_qty(schema_names):
    tcol = next((c for c in TIME_CANDIDATES if c in schema_names), None)
    pair = next(((b, a) for b, a in BOOK_QTY_PAIRS
                 if b in schema_names and a in schema_names), None)
    if tcol is None or pair is None:
        fail(f"book schema {schema_names}: extend TIME_CANDIDATES / BOOK_QTY_PAIRS")
    return tcol, pair

def load_base_grid(symbol, tag):
    """Fold grid + train pools + REPRO refs from the base WF CSV (authoritative).
    No manual gate copying — base file is the single source of truth."""
    candidates = [PROC / f"walk_forward_{symbol}_{tag}.csv",
                  PROC / f"walk_forward_{symbol}.csv"]
    p = next((c for c in candidates if c.exists()), None)
    if p is None:
        fail(f"base WF CSV not found: {[str(c) for c in candidates]}")
    df = pd.read_csv(p)
    need = {"test_month", "train", "auc_econ"}
    if not need.issubset(df.columns):
        fail(f"{p}: missing columns {need - set(df.columns)}")
    g = df.groupby("test_month").agg(train=("train", "first"),
                                     auc=("auc_econ", "first"))
    grid = {str(m): (str(r["train"]).split("|"), round(float(r["auc"]), 4))
            for m, r in g.iterrows()}
    print(f"[BASE] {p}: {len(grid)} folds {sorted(grid)}")
    return grid


def book_depth_series(symbol, month, window=DEPTH_WINDOW):
    """L1 depth per second: LAST snapshot of each second (labeled with its own
    last-ms ts), then rolling time-window mean. Incremental reduction — a full
    read of a ~400M-row month is memory-prohibitive. Point-in-time: value at ts
    only uses snapshots with ts' <= ts (merge_asof backward)."""
    p = book_path(symbol, month)
    tcol, (bcol, acol) = detect_time_and_qty(pq.read_schema(p).names)
    pf = pq.ParquetFile(p)
    last_d, last_t = {}, {}
    for batch in pf.iter_batches(batch_size=2_000_000, columns=[tcol, bcol, acol]):
        t = batch.column(tcol).to_numpy().astype("int64")
        d = (batch.column(bcol).to_numpy().astype("float64")
             + batch.column(acol).to_numpy().astype("float64"))
        g = (pd.DataFrame({"sec": t // 1000, "d": d, "t": t})
             .groupby("sec", sort=True).agg(d=("d", "last"), t=("t", "max")))
        last_d.update(g["d"].to_dict())
        last_t.update(g["t"].to_dict())
    if not last_d:
        fail(f"empty book: {p}")
    s = pd.Series(last_d).sort_index()
    s.index = pd.to_datetime(pd.Series(last_t).reindex(s.index).values, unit="ms")
    return s.sort_index().rolling(window).mean()

def attach_depth(test_df, depth):
    """merge_asof backward: last observable depth at (or before) each trade.
    Order-safe: alignment via stable argsort, values returned in the ORIGINAL
    row order of test_df (silent misalignment otherwise)."""
    tt = pd.to_datetime(test_df["transact_time"].values, unit="ms")
    order = np.argsort(tt.values, kind="stable")
    left = pd.DataFrame({"t": tt.values[order]})
    right = depth.dropna().rename("depth_60s")
    right.index.name = "t"
    merged = pd.merge_asof(left, right.reset_index(), on="t", direction="backward")
    d_sorted = merged["depth_60s"].to_numpy()
    out = np.empty_like(d_sorted)
    out[order] = d_sorted 
    n_missing = int(pd.isna(out).sum())
    if n_missing:
        print(f"  [WARN] depth missing for {n_missing:,} test trades "
              f"({n_missing/len(out):.2%}) — filled with in-month median")
        out = np.where(pd.isna(out), np.nanmedian(d_sorted), out)
    return out


def train_and_predict(train_months, symbol, Xte):
    """Byte-exact mirror of evaluate_fold training block (L154-176):
    per-month cap f.sample(n=sample_n, random_state=SEED); lgb.train params
    identical; prediction on full test month."""
    frames = []
    for m in train_months:
        f = load_month(symbol, m)
        if f is None:
            continue
        if SAMPLE_N and len(f) > SAMPLE_N:
            f = f.sample(n=SAMPLE_N, random_state=WF_SEED)
        frames.append(f)
    if not frames:
        fail("no train frames loaded")
    tr = pd.concat(frames, ignore_index=True)
    print(f"    train: {len(tr):,} rows, {len(train_months)} months; "
          f"econ-positive "
          f"{(tr['adverse_bps'].values > ADVERSE_BPS_THRESHOLD).mean()*100:.1f}%")
    Xtr = tr[FEATURES]
    ytr = (tr["adverse_bps"].values > ADVERSE_BPS_THRESHOLD).astype("int8")
    params = dict(objective="binary", learning_rate=0.05, num_leaves=63,
                  feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1,
                  min_data_in_leaf=1000, seed=WF_SEED, verbose=-1)
    model = lgb.train(params, lgb.Dataset(Xtr, label=ytr),
                      num_boost_round=NUM_BOOST_ROUND)
    return model.predict(Xte)


def stratum_metrics(adv_s, pred_s, minutes_s, frac):
    """Byte-exact mirror of base WF grid logic, applied WITHIN a stratum:
    thr = quantile(pred, 1-frac); kept = pred < thr;
    gain   = all_mean - mean(adverse|kept)          (base sign!)
    oracle = all_mean - mean(adverse|kept_o), kept_o = adverse < quantile
    capture = gain / oracle; CI via canonical clustered_boot_ci."""
    thr = np.quantile(pred_s, 1.0 - frac)
    kept = pred_s < thr
    thr_o = np.quantile(adv_s, 1.0 - frac)
    kept_o = adv_s < thr_o
    all_mean = float(adv_s.mean())
    gain = all_mean - float(adv_s[kept].mean())
    gain_o = all_mean - float(adv_s[kept_o].mean())
    lo, hi = clustered_boot_ci(adv_s, kept, minutes_s,
                               n_boot=WF_N_BOOT, point_gain=gain)
    capture = gain / gain_o if gain_o > 0 else float("nan")
    return gain, lo, hi, gain_o, capture


def run_fold(symbol, train_months, test_month, depth, ref_auc):
    print(f"\nfold: train {train_months} -> test {test_month}")
    test_df = load_month(symbol, test_month)
    if test_df is None:
        fail(f"load_month returned None for {test_month}")

    # SIGN GATE (soft-compare to canon audits, hard-fail on inverted sign)
    if "is_toxic" in test_df.columns and test_month in SIGN_GATE_REF:
        m1 = test_df.loc[test_df["is_toxic"] == 1, "adverse_bps"].mean()
        m0 = test_df.loc[test_df["is_toxic"] == 0, "adverse_bps"].mean()
        r1, r0 = SIGN_GATE_REF[test_month]
        print(f"  [SIGN GATE] toxic {m1:+.4f} (ref {r1:+.4f}) | "
              f"non-toxic {m0:+.4f} (ref {r0:+.4f})")
        if m1 <= 0:
            fail("sign convention inverted — STOP, do not proceed")

    pred = train_and_predict(train_months, symbol, test_df[FEATURES])

    # [PERM-SAVE 2026-12-18, dec {N+18}: per-trade preds for wf_perm_test]
    _adv = test_df["adverse_bps"].values.astype("float64")
    _ye  = (_adv > ADVERSE_BPS_THRESHOLD).astype("int8")
    _tt  = test_df["transact_time"].to_numpy()
    if _tt.dtype.kind == "M":
        _tt = (_tt.astype("int64") // 10**6)
    else:
        _tt = _tt.astype("int64")
    _npz = Path("data/processed") / f"h4_preds_{symbol}_{test_month}.npz"
    np.savez_compressed(_npz,
                        pred=pred.astype("float32"),
                        adverse=_adv.astype("float32"),
                        y=_ye, tt=_tt,
                        minutes=(_tt // 60000).astype("int32"))

    # REPRO GATE: same AUC procedure as base WF (subsample AUC_SAMPLE, rng(SEED))
    adverse = test_df["adverse_bps"].values.astype("float64")
    y_econ = (adverse > ADVERSE_BPS_THRESHOLD).astype("int8")
    if len(pred) > AUC_SAMPLE:
        idx = np.random.default_rng(WF_SEED).choice(len(pred), AUC_SAMPLE,
                                                    replace=False)
        auc = roc_auc_score(y_econ[idx], pred[idx])
    else:
        auc = roc_auc_score(y_econ, pred)
     
    print(f"  [REPRO GATE] AUCe {auc:.4f} vs base {ref_auc}")
    if ref_auc is not None and abs(auc - ref_auc) > AUC_TOL:
        fail(f"AUCe diverges from base run by {auc - ref_auc:+.4f} "
             f"(tol ±{AUC_TOL}) — wiring mismatch; fix, do not report stratified results")

    d_at = attach_depth(test_df, depth)
    q1, q2 = np.quantile(d_at, [1 / 3, 2 / 3])
    strata = np.select([d_at <= q1, d_at >= q2], ["thin", "thick"], default="mid")
    minutes = test_df["transact_time"].values // 60_000

    rows, caps = [], {}
    for name in ("thin", "mid", "thick"):
        sel = strata == name
        if sel.sum() < 1_000:
            print(f"  [WARN] stratum {name}: only {sel.sum()} rows — skipped")
            caps[name] = float("nan")
            continue
        g, lo, hi, o, c = stratum_metrics(adverse[sel], pred[sel],
                                          minutes[sel], TOP20_FRAC)
        caps[name] = c
        rows.append((test_month, name, int(sel.sum()), round(g, 4),
                     round(lo, 4), round(hi, 4), round(o, 4),
                     round(c, 4) if np.isfinite(c) else np.nan,
                     round(float(adverse[sel].mean()), 4)))
        print(f"  [{name:5s}] n={sel.sum():>9,}  adv {adverse[sel].mean():+7.3f} bps | "
              f"gain@20 {g:+.4f} [{lo:+.4f},{hi:+.4f}]  oracle {o:+.3f}  "
              f"capture {c:6.1%}")
    delta = (caps["thin"] - caps["thick"]) * 100
    print(f"  [DELTA thin-thick] capture@20: {delta:+.1f}pp")
    return rows, delta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("symbol")
    ap.add_argument("--tag", default="full4m")
    ap.add_argument("--probe", action="store_true")
    args = ap.parse_args()

    if abs(TOP20_FRAC - CEILING_FRAC) > 1e-9:
        fail(f"TOP20_FRAC {TOP20_FRAC} != walk_forward.CEILING_FRAC {CEILING_FRAC}")

    months = v2a_months(args.symbol)
     
    if args.probe:
        probe_book(args.symbol, months[0])

    print(f"=== H4 stratified: {args.symbol}; v2a months {months} ===")
    
    grid = load_base_grid(args.symbol, args.tag)
    pool = v2a_months(args.symbol)          # train availability check only
    all_rows, deltas = [], []
    for test_month in sorted(grid):
        train_months, ref_auc = grid[test_month]
        missing = [m for m in train_months if m not in pool]
        if missing:
            print(f"fold -> {test_month}: SKIP (v2a missing: {missing})")
            continue
        depth = book_depth_series(args.symbol, test_month)
        rows, delta = run_fold(args.symbol, train_months, test_month,
                               depth, ref_auc)
        all_rows.extend(rows)
        deltas.append(delta)
      
    if deltas:
        med = float(np.median(deltas))
        verdict = "PASS" if med >= CAPTURE_DELTA_PP else "FAIL"
        print(f"\n[H4 VERDICT] median capture delta thin-thick = {med:+.1f}pp "
              f"(criterion >= +{CAPTURE_DELTA_PP:.0f}pp) -> {verdict}")

    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"h4_stratified_{args.symbol}_{args.tag}.csv"
    pd.DataFrame(all_rows, columns=["test_month", "stratum", "n", "gain_top20",
                                    "ci_lo", "ci_hi", "oracle", "capture",
                                    "mean_adverse_bps"]).to_csv(out, index=False)
    print(f"[SUCCESS] {out}")


if __name__ == "__main__":
    main()
