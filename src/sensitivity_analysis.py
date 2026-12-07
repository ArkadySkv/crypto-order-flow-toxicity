"""
Sensitivity analysis of the toxicity filter (DuckDB -> numpy, no pandas).

Training: econ classifier (adverse > 1.0 bps) = primary filter,
          is_toxic classifier = contrast, oracle top-20% = ceiling.
Fills:    uniform lambda grid + adverse-linked fills
          lam = clip(LAMBDA_BASE + gamma * z(adverse), 0.02, 1.0)
          (Albers et al. 2025: toxic trades fill more often).

Every filter point is compared against the baseline with the SAME fill
model (like-for-like), so PASS/FAIL reflects the filter, not the fill.

Dropna invariant: the WHERE condition is built in exactly one place
(dropna_condition), over columns that PHYSICALLY exist in the parquet.
session_code is computed via CASE (never NULL) and is excluded - the
row set is identical to the load path by construction, and the per-file
assert len(labels) == expected_count catches any drift early.

Usage:
    python3 src/sensitivity_analysis.py
    python3 src/sensitivity_analysis.py --symbol ETHUSDT
    python3 src/sensitivity_analysis.py --save-pnl results/pnl_btc.npz
    python3 src/sensitivity_analysis.py --symbol ETHUSDT --save-pnl results/pnl_eth.npz
    (--save-pnl accepts any name; the extension is normalized to .npz)
"""
import argparse
import gc
import glob
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import duckdb
import lightgbm as lgb
from scipy.stats import rankdata

warnings.filterwarnings("ignore")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

FEATURES_V2 = ['queue_imbalance', 'ofi', 'microprice_dev', 'vpin_approx', 'session_code',
               'ofi_10s', 'ofi_60s', 'ofi_300s', 'vol_100', 'ret_5s',
               'trade_rate_60s', 'volume_60s', 'toxic_lag1', 'toxic_lag10', 'vpin_smooth']
FEATURES_BASE = ['queue_imbalance', 'ofi', 'microprice_dev', 'vpin_approx', 'session_code']

MAKER_FEE_BPS = 0.0
SPREAD_GRID = (0.25, 0.50, 1.00)
LAMBDA_UNIFORM = (0.3, 0.5, 0.7, 1.0)
LAMBDA_BASE = 0.5
GAMMA_GRID = (0.05, 0.10, 0.20)
ECON_THRESHOLD_BPS = 1.0
ORACLE_PCT = 20
N_BOOT = 1000
SEED = 42
ANNUALIZATION = np.sqrt(525600 * 2)
PNL_MINUTE_MS = 60000

COMPUTED_ALIASES = {"session_code"}  # aliases computed in SELECT, absent in parquet

SESSION_CASE = ("CASE WHEN session = 'Asian' THEN 0 WHEN session = 'London' THEN 1 "
                "WHEN session = 'NY' THEN 2 WHEN session = 'Late_NY' THEN 3 ELSE 0 END")

ADVERSE_EXPR = ("((future_mid - book_mid) / book_mid) * "
                "(CASE WHEN is_buyer_maker THEN -1.0 ELSE 1.0 END) * 10000.0")


def rss_gb():
    try:
        import psutil
        return psutil.Process().memory_info().rss / 2**30
    except Exception:
        try:
            import resource
            return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024 / 2**30
        except Exception:
            return float("nan")


def _cols_from_arrow_table(tbl):
    names = list(tbl.column_names)
    return {n: tbl.column(n).to_numpy(zero_copy_only=False) for n in names}


def fetch_columns(con, sql):
    """Fetch cascade: arrow -> __arrow_c_stream__ -> record_batch -> fetchnumpy -> fetchall."""
    res = con.execute(sql)
    for name in ("fetch_arrow_table", "arrow"):
        fn = getattr(res, name, None)
        if callable(fn):
            try:
                tbl = fn()
                return _cols_from_arrow_table(tbl), "fetch_arrow_table"
            except Exception:
                pass
    if hasattr(res, "__arrow_c_stream__"):
        try:
            import pyarrow as pa
            tbl = pa.table(res.__arrow_c_stream__())
            return _cols_from_arrow_table(tbl), "__arrow_c_stream__"
        except Exception:
            pass
    fn = getattr(res, "fetch_record_batch", None)
    if callable(fn):
        try:
            import pyarrow as pa
            reader = fn()
            batches = []
            while True:
                try:
                    batches.append(reader.read_next_batch())
                except StopIteration:
                    break
            if batches:
                tbl = pa.Table.from_batches(batches)
                return _cols_from_arrow_table(tbl), "fetch_record_batch"
        except Exception:
            pass
    fn = getattr(res, "fetchnumpy", None)
    if callable(fn):
        d = fn()
        return {k: np.asarray(v) for k, v in d.items()}, "fetchnumpy"
    rows = res.fetchall()
    if not rows:
        raise RuntimeError("duckdb returned an empty result set")
    names = [d[0] for d in res.description]
    cols = list(zip(*rows))
    return {n: np.asarray(c) for n, c in zip(names, cols)}, "fetchall"


def detect_dataset(symbol):
    v2 = sorted(glob.glob(str(PROCESSED_DIR / f"{symbol}_toxicity_features_v2_20*.parquet")))
    if v2:
        return v2, FEATURES_V2, True
    base = sorted(glob.glob(str(PROCESSED_DIR / f"{symbol}_toxicity_features_20*.parquet")))
    return base, FEATURES_BASE, False


def parquet_columns(con, path):
    rows = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()
    return [r[0] for r in rows]


def dropna_condition(cols, features):
    """Single source of the dropna WHERE.

    Only columns that physically exist in the parquet. session_code is a
    CASE-computed alias: it is never NULL and is NOT a physical column -
    referencing it here caused the DuckDB Binder error. Excluding it does
    not change the row set.
    """
    parts = []
    for c in list(features) + ["future_mid", "book_mid"]:
        if c in COMPUTED_ALIASES:  # computed alias, not physical - never in WHERE
            continue
        parts.append(f'"{c}" IS NOT NULL')
    return " AND ".join(parts)


def build_load_sql(path, features, cols):
    parts = []
    for c in features:
        if c == "session_code":
            parts.append(SESSION_CASE + " AS session_code")
        elif c in cols:
            parts.append(f'"{c}"')
        else:
            raise RuntimeError(f"missing feature column '{c}' in {Path(path).name}")
    parts.append("transact_time")
    parts.append("is_buyer_maker")
    parts.append(ADVERSE_EXPR + " AS adverse_bps")
    where = dropna_condition(cols, features)
    return f"SELECT {', '.join(parts)} FROM read_parquet('{path}') WHERE {where}"


def count_rows(con, sql):
    return con.execute(f"SELECT COUNT(*) FROM ({sql}) q").fetchone()[0]


def fill_from_sql(con, sql, features, X, adv, offset):
    cols, path_used = fetch_columns(con, sql)
    n = len(cols["transact_time"])
    end = offset + n
    for j, c in enumerate(features):
        X[offset:end, j] = np.asarray(cols[c], dtype=np.float32)
    adv[offset:end] = np.asarray(cols["adverse_bps"], dtype=np.float32)
    del cols
    gc.collect()
    print(f"  fetch path: {path_used}")
    return n


def prepare_matrix(con, files, features):
    prepared, total = [], 0
    for p in files:
        cols = parquet_columns(con, p)
        sql = build_load_sql(p, features, cols)
        c = count_rows(con, sql)
        print(f"    {Path(p).name}: {c:,} rows after dropna")
        prepared.append((p, sql, c))
        total += c
    if total == 0:
        raise RuntimeError("matrix is empty after dropna")
    X = np.empty((total, len(features)), dtype=np.float32)
    adv = np.empty(total, dtype=np.float32)
    off = 0
    for p, sql, c in prepared:
        got = fill_from_sql(con, sql, features, X, adv, off)
        if got != c:
            raise RuntimeError(f"{Path(p).name}: filled {got}, expected {c}")
        off += got
        print(f"    filled {Path(p).name} ({off:,}/{total:,}); RSS {rss_gb():.2f} GB")
    return X, adv, prepared


def train_lgb_clf(X, y):
    w = float((y == 0).sum()) / max(float((y == 1).sum()), 1.0)
    model = lgb.LGBMClassifier(n_estimators=100, max_depth=3, scale_pos_weight=w,
                               random_state=SEED, n_jobs=-1, verbose=-1)
    model.fit(X, y)
    return model


def predict_chunked(model, X, chunk=4_000_000):
    out = np.empty(X.shape[0], dtype=np.float64)
    for s in range(0, X.shape[0], chunk):
        e = min(s + chunk, X.shape[0])
        out[s:e] = model.predict_proba(X[s:e])[:, 1]
    return out


def auc_mw(scores, labels):
    scores = np.asarray(scores, dtype=np.float64)
    labels = np.asarray(labels)
    pos = labels == 1
    n1 = int(pos.sum())
    n0 = int(len(labels) - n1)
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = rankdata(scores)
    return float((r[pos].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def sign_audit(adv):
    """Abort (exit 2) if the label convention is reversed."""
    m = float(adv.mean())
    print("\n--- SIGN AUDIT (label convention) ---")
    print(f"  mean adverse_bps: {m:+.4f} (must be materially positive for a maker)")
    if m <= 0:
        print("  -> ALERT REVERSED: mean adverse is not positive. Labels are inverted"
              " vs adverse selection. Fix labels first. Aborting.")
        sys.exit(2)
    print("  -> OK CANONICAL. Continuing.")


def lam_uniform(n, lam):
    return np.full(n, lam, dtype=np.float64)


def lam_adverse(z, gamma):
    return np.clip(LAMBDA_BASE + gamma * z, 0.02, 1.0)


def minute_axis(times):
    """Sorted unique minute keys (epoch ms // 60000): one shared axis for all series."""
    return np.unique(np.asarray(times, dtype=np.int64) // PNL_MINUTE_MS)


def minute_series(times_kept, er_kept, axis):
    """Aggregate per-fill expected PnL into a per-minute series on the shared axis.
    A minute with no fills contributes zero - a legitimate strategy observation.
    Shared axis means filter and baseline series are aligned minute-to-minute,
    so the paired gain series (filter - baseline) is well defined."""
    m = np.asarray(times_kept, dtype=np.int64) // PNL_MINUTE_MS
    idx = np.searchsorted(axis, m)
    out = np.zeros(len(axis), dtype=np.float64)
    np.add.at(out, idx, np.asarray(er_kept, dtype=np.float64))
    return out


baseline_n = [0]


def eval_point(name, lam, net, baseline_total):
    """PnL of quotes that fill: E = lam * net. Compared vs matched baseline."""
    er = lam * net
    total = float(er.sum())
    mean_q = float(er.mean())
    std_q = float(er.std())
    sharpe = (mean_q / std_q) * ANNUALIZATION if std_q > 0 else 0.0
    verdict = "PASS" if total >= baseline_total else "FAIL"
    print(f"  [{name:<36}] E[PnL/quote]: {mean_q:+.3f} bps | Total: {total:+12.0f} | "
          f"Sharpe: {sharpe:8.2f} | kept: {len(net) / baseline_n[0] * 100:5.1f}% | {verdict}")
    return total, verdict


def bootstrap_gain(tt, mask, er_all, n_boot=N_BOOT, seed=SEED):
    """Clustered (minute) bootstrap of the PnL gain vs the full sample.
    Clusters are built from the FULL tt, so bincount weights never diverge."""
    rng = np.random.default_rng(seed)
    minute_ids = np.asarray(tt) // 60000
    uniq, inv = np.unique(minute_ids, return_inverse=True)
    n_clusters = len(uniq)
    kept = np.asarray(mask, dtype=bool)
    total_sum = np.bincount(inv, weights=er_all, minlength=n_clusters)
    total_cnt = np.bincount(inv, minlength=n_clusters).astype(float)
    kept_sum = np.bincount(inv[kept], weights=er_all[kept], minlength=n_clusters)
    kept_cnt = np.bincount(inv[kept], minlength=n_clusters).astype(float)
    gains = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n_clusters, n_clusters)
        gains[b] = (kept_sum[idx].sum() / kept_cnt[idx].sum()
                    - total_sum[idx].sum() / total_cnt[idx].sum())
    point = float(np.asarray(er_all)[kept].mean() - np.asarray(er_all).mean())
    lo, hi = np.percentile(gains, [2.5, 97.5])
    if lo > 0:
        verdict = "SIGNIFICANT (+)"
    elif hi < 0:
        verdict = "SIGNIFICANT (-)"
    else:
        verdict = "not significant"
    return point, lo, hi, verdict


def stream_labels(con, prepared, features, column="is_toxic"):
    """Stream one label column per training file, in dropna row order.
    The WHERE is built by the same dropna_condition as the load path, so
    row counts must match - asserted per file."""
    chunks = []
    for p, sql, c in prepared:
        cols = parquet_columns(con, p)
        w = dropna_condition(cols, features)
        got, _ = fetch_columns(con, f"SELECT {column} FROM read_parquet('{p}') WHERE {w}")
        if len(got[column]) != c:
            raise RuntimeError(f"{Path(p).name}: streamed {len(got[column])} rows, "
                               f"expected {c} (row order mismatch)")
        chunks.append(np.asarray(got[column], dtype=np.int8))
        del got
        gc.collect()
    return np.concatenate(chunks)


def run_sensitivity(symbol, save_pnl=None):
    print("Loading data...")
    files, features, is_v2 = detect_dataset(symbol)
    if not files:
        raise FileNotFoundError(f"No parquet files found for {symbol} in {PROCESSED_DIR}.")
    print(f"Dataset: {len(files)} file(s), {len(features)} features "
          f"({'v2 rolling-window' if is_v2 else 'base'}) for {symbol}")

    con = duckdb.connect()
    import re
    month_of = lambda p: __import__("re").search(r"(\d{4})-(\d{2})", Path(p).stem).group(2)
    train_files = [f for f in files if month_of(f) != month_of(files[-1])]
    test_file = files[-1]

    print("\nPreparing train matrix (DuckDB/numpy, float32)...")
    X_train, adv_train, prepared = prepare_matrix(con, train_files, features)

    y_econ = (adv_train > ECON_THRESHOLD_BPS).astype(np.int8)
    rng = np.random.default_rng(SEED)
    keep = rng.random(X_train.shape[0]) < 0.30
    X_train = X_train[keep]
    y_econ = y_econ[keep]
    del adv_train
    gc.collect()
    print(f"  train subsampled: {X_train.shape[0]:,} of {keep.size:,} rows (30%)")
    print("\nTraining LightGBM classifiers (econ = primary, is_toxic = contrast)...")
    t0 = time.time()
    econ_model = train_lgb_clf(X_train, y_econ)
    print(f"  econ clf trained in {time.time() - t0:.1f}s; RSS {rss_gb():.2f} GB")

    y_toxic = stream_labels(con, prepared, features, "is_toxic")
    y_toxic = y_toxic[keep]
    del y_econ
    gc.collect()
    t0 = time.time()
    tox_model = train_lgb_clf(X_train, y_toxic)
    print(f"  is_toxic clf trained in {time.time() - t0:.1f}s; RSS {rss_gb():.2f} GB")
    del X_train, y_toxic
    gc.collect()

    print("\nPreparing test month...")
    X_test, adv, _ = prepare_matrix(con, [test_file], features)
    tcols = parquet_columns(con, test_file)
    w = dropna_condition(tcols, features)
    cols, _ = fetch_columns(con, f"SELECT transact_time, is_toxic FROM read_parquet('{test_file}') WHERE {w}")
    tt = np.asarray(cols["transact_time"], dtype=np.int64)
    y_tox = np.asarray(cols["is_toxic"], dtype=np.int8)
    del cols
    gc.collect()
    n_test = X_test.shape[0]
    baseline_n[0] = n_test
    print(f"  test rows: {n_test:,}; RSS {rss_gb():.2f} GB")

    sign_audit(adv)

    print("\nPredicting...")
    prob_econ = predict_chunked(econ_model, X_test)
    prob_tox = predict_chunked(tox_model, X_test)
    del X_test
    gc.collect()
    print(f"  OOS AUC: econ {auc_mw(prob_econ, (adv > ECON_THRESHOLD_BPS).astype(np.int8)):.4f} | "
          f"is_toxic {auc_mw(prob_tox, y_tox):.4f}")

    z = (adv - adv.mean()) / adv.std()

    def q_mask(probs, pct):
        cutoff = np.quantile(probs, 1 - pct / 100.0)
        return probs <= cutoff

    masks = {
        "econ reject top20%": q_mask(prob_econ, 20),
        "econ reject top30%": q_mask(prob_econ, 30),
        "is_toxic reject top20%": q_mask(prob_tox, 20),
        f"ORACLE reject top{ORACLE_PCT}%": adv <= np.quantile(adv, 1 - ORACLE_PCT / 100.0),
    }

    pax = minute_axis(tt)
    pnl_series = {}
    summary = {}
    boot_stored = {}

    for spread in SPREAD_GRID:
        net = spread - adv - MAKER_FEE_BPS
        print(f"\n=== Half-spread = {spread:.2f} bps ===")
        for lam in LAMBDA_UNIFORM:
            lam_all = lam_uniform(n_test, lam)
            er_base = lam_all * net
            bt = float(er_base.sum())
            name = "Baseline (no filter)" if lam == 1.0 else f"Baseline | uni lam={lam:.1f}"
            eval_point(name, lam_all, net, bt)
            for fname, mask in masks.items():
                eval_point(f"{fname} | uni lam={lam:.1f}", lam_uniform(int(mask.sum()), lam),
                           net[mask], bt)
        for gamma in GAMMA_GRID:
            lam_all = lam_adverse(z, gamma)
            er_base = lam_all * net
            bt = float(er_base.sum())
            eval_point(f"Baseline | adv gamma={gamma:.2f}", lam_all, net, bt)
            if save_pnl is not None:
                pnl_series[f"gamma{gamma:.2f}|spr{spread:.2f}|BASELINE"] = \
                    minute_series(tt, er_base, pax)
            for fname, mask in masks.items():
                lam_f = lam_adverse(z[mask], gamma)
                tot, verdict = eval_point(f"{fname} | adv gamma={gamma:.2f}", lam_f,
                                          net[mask], bt)
                if save_pnl is not None:
                    pnl_series[f"gamma{gamma:.2f}|spr{spread:.2f}|{fname}"] = \
                        minute_series(tt[mask], lam_f * net[mask], pax)
                rec = summary.setdefault(
                    fname, {"p": 0, "t": 0, "per": {s: 0 for s in SPREAD_GRID}})
                rec["t"] += 1
                if verdict == "PASS":
                    rec["p"] += 1
                    rec["per"][spread] += 1
                if abs(spread - 0.50) < 1e-12 and abs(gamma - 0.10) < 1e-12:
                    boot_stored[fname] = mask

    net = 0.50 - adv - MAKER_FEE_BPS
    lam_all = lam_adverse(z, 0.10)
    er_all = lam_all * net
    print("\n--- BOOTSTRAP SIGNIFICANCE (clustered by minute, 95% CI of PnL gain;"
          " spread 0.50, gamma 0.10, matched baseline) ---")
    print(f"  Clusters (minutes): {len(np.unique(tt // 60000)):,}")
    for fname in ("econ reject top20%", "econ reject top30%", "is_toxic reject top20%",
                  f"ORACLE reject top{ORACLE_PCT}%"):
        point, lo, hi, verdict = bootstrap_gain(tt, boot_stored[fname], er_all)
        print(f"  [{fname}] PnL gain: {point:+.3f} bps | 95% CI: [{lo:+.3f}, {hi:+.3f}] bps | {verdict}")

    print("\n--- ROBUSTNESS SUMMARY (adverse-linked points vs matched baselines) ---")
    for fname in ("econ reject top20%", "econ reject top30%", "is_toxic reject top20%",
                  f"ORACLE reject top{ORACLE_PCT}%"):
        rec = summary.get(fname)
        if rec is None:
            continue
        per = ", ".join(f"spr {s:.2f}: {rec['per'][s]}/{len(GAMMA_GRID)}" for s in SPREAD_GRID)
        status = "PASS" if rec["p"] == rec["t"] else f"PASS {rec['p']}/{rec['t']}"
        print(f"  {fname:<24} {status} | {per}")
    econ_ok = all(summary[f]["p"] == summary[f]["t"] for f in summary if f.startswith("econ"))
    if econ_ok:
        print("\n  => VERDICT: PASS on ALL adverse-linked points - robustness claim holds.")
    else:
        print("\n  => VERDICT: robustness does NOT hold uniformly - see FAIL points above")

    if save_pnl is not None:
        out_path = Path(save_pnl)
        if out_path.suffix.lower() != ".npz":
            fixed = out_path.with_suffix(".npz")
            print(f"\n  note: --save-pnl writes .npz; saving to {fixed} instead of {out_path}")
            out_path = fixed
        out_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(str(out_path), minute_axis=pax, **pnl_series)
        print(f"Saved {len(pnl_series)} per-minute PnL series -> {out_path}")
        print(f"  Next: python3 src/psr_dsr.py --input {out_path}")

    con.close()
    print("\nDone.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Sensitivity analysis of the toxicity filter")
    ap.add_argument("--symbol", default="BTCUSDT")
    ap.add_argument("--save-pnl", default=None,
                    help="save per-minute PnL series (adverse-linked points) to this .npz")
    args = ap.parse_args()
    run_sensitivity(args.symbol, args.save_pnl)
