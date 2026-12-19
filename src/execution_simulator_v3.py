
"""
Market-maker execution simulator v3 (DuckDB -> numpy, no pandas).

Three model arms against one oracle ceiling:
  (A) LightGBM classifier on the binary is_toxic label (legacy arm)
  (B) LightGBM regressor on the signed adverse_bps     (economic target)
  (C) LightGBM classifier on the economic label: adverse_bps > ECON_BPS
  (O) ORACLE: reject top-N% by ACTUAL adverse_bps (ceiling of any filter)

Fetch cascade is version-independent:
    fetch_arrow_table -> arrow -> __arrow_c_stream__ -> fetch_record_batch
    -> fetchnumpy -> fetchall
Builds with no pyarrow integration (e.g. duckdb 2.0.x wheels) fall through
to fetchnumpy, which needs no pyarrow at all.

Sign-aware bootstrap verdicts: SIGNIFICANT (+) / SIGNIFICANT (-) /
not significant. SIGN AUDIT prints mean adverse of rejected vs kept vs
baseline.

Usage:
    python3 src/execution_simulator_v3.py [--symbol BTCUSDT]
"""
import argparse
import gc
import glob
import re
import time
import warnings
from pathlib import Path

import numpy as np
import duckdb
import lightgbm as lgb
from scipy.stats import rankdata, spearmanr

warnings.filterwarnings("ignore")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

FEATURES_V2 = ['queue_imbalance', 'ofi', 'microprice_dev', 'vpin_approx', 'session_code',
               'ofi_10s', 'ofi_60s', 'ofi_300s', 'vol_100', 'ret_5s',
               'trade_rate_60s', 'volume_60s', 'toxic_lag1', 'toxic_lag10', 'vpin_smooth']
FEATURES_BASE = ['queue_imbalance', 'ofi', 'microprice_dev', 'vpin_approx', 'session_code']
TARGET = 'is_toxic'

MAKER_FEE = 0.0004
SPREAD_CAPTURED_BPS = 0.5
ECON_BPS = 1.0
ANNUALIZATION = np.sqrt(525600 * 2)
CHUNK = 2_000_000
SPEARMAN_N = 2_000_000

SESSION_CASE = ("CASE WHEN session = 'Asian' THEN 0 WHEN session = 'London' THEN 1 "
                "WHEN session = 'NY' THEN 2 WHEN session = 'Late_NY' THEN 3 ELSE 0 END")

ADVERSE_EXPR = ("((future_mid - book_mid) / book_mid) * "
                "(CASE WHEN is_buyer_maker THEN -1.0 ELSE 1.0 END) * 10000.0")


# ----------------------------------------------------------------- fetch
def _cols_from_arrow_table(tbl):
    names = list(tbl.column_names)
    return {n: tbl.column(n).to_numpy(zero_copy_only=False) for n in names}


def fetch_columns(con, sql):
    """Execute SQL and return (dict colname -> numpy array, path_used).

    Cascade: fetch_arrow_table -> arrow -> __arrow_c_stream__ ->
    fetch_record_batch -> fetchnumpy -> fetchall. A missing method or an
    exception inside a step does not abort; the cascade moves on.
    """
    res = con.execute(sql)

    for name in ("fetch_arrow_table", "arrow"):
        fn = getattr(res, name, None)
        if callable(fn):
            try:
                tbl = fn()
                return _cols_from_arrow_table(tbl), name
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


# ----------------------------------------------------------------- data
def detect_dataset(symbol):
    v2 = sorted(glob.glob(str(PROCESSED_DIR / f"{symbol}_toxicity_features_v2_2023-*.parquet")))
    if v2:
        return v2, FEATURES_V2, True
    base = sorted(glob.glob(str(PROCESSED_DIR / f"{symbol}_toxicity_features_2023-*.parquet")))
    if base:
        print("v2 dataset not found, falling back to base features. "
              "Run: python3 src/toxicity_features_v2.py " + symbol)
    return base, FEATURES_BASE, False


def parquet_columns(con, path):
    rows = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()
    return [r[0] for r in rows]


def build_load_sql(path, features, cols):
    parts = []
    for c in features:
        if c in cols:
            parts.append(f'"{c}"')
        elif c == "session_code":
            if "session" in cols:
                parts.append(SESSION_CASE + " AS session_code")
            else:
                parts.append("0 AS session_code")
        else:
            raise RuntimeError(f"missing feature column '{c}' in {Path(path).name}")
    parts.append("transact_time")
    parts.append("is_buyer_maker")
    parts.append(ADVERSE_EXPR + " AS adverse_bps")
    parts.append(TARGET)
    drop = list(features) + ["future_mid", "book_mid", TARGET]
    where = " AND ".join(f'"{c}" IS NOT NULL' for c in drop)
    return f"SELECT {', '.join(parts)} FROM read_parquet('{path}') WHERE {where}"


def count_rows(con, sql):
    return con.execute(f"SELECT COUNT(*) FROM ({sql}) q").fetchone()[0]


def fill_from_sql(con, sql, features, X, y, tt, ibm, adv, offset):
    cols, _path = fetch_columns(con, sql)
    n = len(cols[TARGET])
    end = offset + n
    for j, c in enumerate(features):
        X[offset:end, j] = np.asarray(cols[c], dtype=np.float32)
    y[offset:end] = np.asarray(cols[TARGET], dtype=np.int8)
    if adv is not None:
        adv[offset:end] = np.asarray(cols["adverse_bps"], dtype=np.float32)
    if tt is not None:
        tt[offset:end] = np.asarray(cols["transact_time"], dtype=np.int64)
    if ibm is not None:
        ibm[offset:end] = np.asarray(cols["is_buyer_maker"], dtype=bool)
    del cols
    gc.collect()
    return n


# ----------------------------------------------------------------- models
def train_lgb_clf(X, y):
    w = float((y == 0).sum()) / max(float((y == 1).sum()), 1.0)
    model = lgb.LGBMClassifier(n_estimators=100, max_depth=3, scale_pos_weight=w,
                               random_state=42, n_jobs=-1, verbose=-1)
    model.fit(X, y)
    return model


def train_lgb_reg(X, y):
    model = lgb.LGBMRegressor(n_estimators=100, max_depth=3,
                              random_state=42, n_jobs=-1, verbose=-1)
    model.fit(X, y)
    return model


def predict_chunked(predict_fn, n, chunk=4_000_000):
    out = np.empty(n, dtype=np.float64)
    for s in range(0, n, chunk):
        e = min(s + chunk, n)
        out[s:e] = predict_fn(s, e)
    return out


# ----------------------------------------------------------------- analysis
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


def spearman_sub(pred, actual, n=SPEARMAN_N):
    n = min(n, len(pred))
    idx = np.linspace(0, len(pred) - 1, n).astype(np.int64)
    rho, _ = spearmanr(np.asarray(pred[idx], dtype=np.float64),
                       np.asarray(actual[idx], dtype=np.float64))
    return float(rho)


def sign_audit(y, adv, probs):
    m0 = float(adv[y == 0].mean())
    m1 = float(adv[y == 1].mean())
    base = float((y == 1).mean()) * 100.0
    print("\n--- SIGN AUDIT (label convention) ---")
    print(f"  mean adverse_bps | is_toxic=0: {m0:+.4f} | is_toxic=1: {m1:+.4f}")
    if m1 < m0:
        print("  -> ALERT REVERSED: toxic trades have LOWER adverse cost than non-toxic.")
        print("     Labels are inverted vs adverse selection. Fix: flip the is_toxic CASE")
        print("     branches in src/toxicity_features.py and rerun the pipeline.")
    else:
        print("  -> OK CANONICAL: toxic trades carry higher adverse cost. Consistent.")
    cutoff = np.quantile(probs, 0.80)
    rej = probs > cutoff
    kept = ~rej
    share = float(y[rej].mean()) * 100.0
    print(f"  toxic share among LightGBM top-20% rejected: {share:.2f}% vs base rate {base:.2f}%")
    print(f"  mean adverse_bps | rejected: {adv[rej].mean():+.4f} | "
          f"kept: {adv[kept].mean():+.4f} | baseline: {adv.mean():+.4f}")
    if adv[rej].mean() < adv.mean():
        print("  -> ALERT: the model ranks CHEAPER-than-average trades as most toxic "
              "(sign-level mismatch: the label is predictable, the COST is not).")
    else:
        print("  -> rejected pool carries higher-than-average adverse cost (consistent).")


def calc_metrics(rets, name, total_all):
    n = len(rets)
    mean_ret = float(rets.mean())
    win = float((rets > 0).mean() * 100)
    std = float(rets.std())
    sharpe = (mean_ret / std) * ANNUALIZATION if std > 0 else 0.0
    print(f"  [{name}] Trades: {n:,} ({n / total_all * 100:.1f}% kept) | "
          f"Avg PnL: {mean_ret:.2f} bps | WinRate: {win:.2f}% | Sharpe: {sharpe:.2f}")


def reject_top_mask(scores, pct):
    """Mask of kept rows after rejecting the top pct% by score (ties kept)."""
    cutoff = np.quantile(scores, 1.0 - pct / 100.0)
    return scores <= cutoff


def bootstrap_gains(tt, rets, points, n_boot=1000, seed=42):
    rng = np.random.default_rng(seed)
    minute_ids = tt // 60000
    uniq, inv = np.unique(minute_ids, return_inverse=True)
    n_clusters = len(uniq)
    print("\n--- BOOTSTRAP SIGNIFICANCE (clustered by minute, 95% CI of PnL gain) ---")
    print(f"  Clusters (minutes): {n_clusters:,}")
    total_sum = np.bincount(inv, weights=rets, minlength=n_clusters)
    total_cnt = np.bincount(inv, minlength=n_clusters).astype(float)
    for name, kept in points:
        kept_sum = np.bincount(inv[kept], weights=rets[kept], minlength=n_clusters)
        kept_cnt = np.bincount(inv[kept], minlength=n_clusters).astype(float)
        gains = np.empty(n_boot)
        for b in range(n_boot):
            idx = rng.integers(0, n_clusters, n_clusters)
            gains[b] = (kept_sum[idx].sum() / kept_cnt[idx].sum()
                        - total_sum[idx].sum() / total_cnt[idx].sum())
        point = float(rets[kept].mean() - rets.mean())
        lo, hi = np.percentile(gains, [2.5, 97.5])
        if lo > 0:
            verdict = "SIGNIFICANT (+)"
        elif hi < 0:
            verdict = "SIGNIFICANT (-)"
        else:
            verdict = "not significant"
        print(f"  [{name}] PnL gain: {point:+.3f} bps | 95% CI: [{lo:+.3f}, {hi:+.3f}] bps | {verdict}")


# ----------------------------------------------------------------- pipeline
def month_of(p):
    m = re.search(r"(\d{4}-\d{2})", Path(p).stem)
    return m.group(1) if m else Path(p).stem


def run_top_tier_simulation(symbol="BTCUSDT"):
    print("Loading data...")
    files, features, is_v2 = detect_dataset(symbol)
    if not files:
        raise FileNotFoundError(
            f"No parquet files found for {symbol} in {PROCESSED_DIR}. "
            f"Run src/toxicity_features.py and src/toxicity_features_v2.py {symbol} first.")
    print(f"Detected {'v2 dataset' if is_v2 else 'base dataset'}: "
          f"{len(files)} file(s), {len(features)} features")

    con = duckdb.connect()
    train_files = [f for f in files if month_of(f) != month_of(files[-1])]
    test_file = files[-1]

    # ---- train matrix: count first, allocate once, fill file by file ----
    print(f"\nPreparing train matrix (DuckDB/numpy, float32): {len(train_files)} month(s)...")
    prepared = []
    total = 0
    for p in train_files:
        cols = parquet_columns(con, p)
        sql = build_load_sql(p, features, cols)
        c = count_rows(con, sql)
        print(f"  {Path(p).name}: {c:,} rows after dropna")
        prepared.append((p, sql, c))
        total += c
    if total == 0:
        raise RuntimeError("train set is empty after dropna")
    X_train = np.empty((total, len(features)), dtype=np.float32)
    y_train = np.empty(total, dtype=np.int8)
    adv_train = np.empty(total, dtype=np.float32)
    off = 0
    for p, sql, c in prepared:
        got = fill_from_sql(con, sql, features, X_train, y_train, None, None, adv_train, off)
        if got != c:
            raise RuntimeError(f"{Path(p).name}: filled {got} rows, expected {c}")
        off += got
        print(f"  filled {Path(p).name} ({off:,}/{total:,}); RSS {rss_gb():.2f} GB")

    # ---- test month ----
    print("\nPreparing test month...")
    cols = parquet_columns(con, test_file)
    sql = build_load_sql(test_file, features, cols)
    n_test = count_rows(con, sql)
    if n_test == 0:
        raise RuntimeError("test month is empty after dropna")
    X_test = np.empty((n_test, len(features)), dtype=np.float32)
    y_test = np.empty(n_test, dtype=np.int8)
    tt_test = np.empty(n_test, dtype=np.int64)
    adv_test = np.empty(n_test, dtype=np.float32)
    fill_from_sql(con, sql, features, X_test, y_test, tt_test, None, adv_test, 0)
    print(f"  test rows after dropna: {n_test:,}; RSS {rss_gb():.2f} GB")

    # ---- models ----
    print("\nTraining Models (v3: is_toxic clf / adverse regressor / econ clf)...")
    zero_std = [f for f in features if np.ptp(X_train[:, features.index(f)]) == 0]
    if zero_std:
        print(f"  [WARN] constant features (LightGBM will ignore them): {', '.join(zero_std)}")

    arms = {}
    t0 = time.time()
    arms["is_toxic"] = train_lgb_clf(X_train, y_train)
    print(f"  LightGBM is_toxic trained in {time.time() - t0:.1f}s; RSS {rss_gb():.2f} GB")

    t0 = time.time()
    arms["adverse(reg)"] = train_lgb_reg(X_train, adv_train)
    print(f"  LightGBM adverse(reg) trained in {time.time() - t0:.1f}s; RSS {rss_gb():.2f} GB")

    y_econ_train = (adv_train > ECON_BPS).astype(np.int8)
    t0 = time.time()
    arms["econ"] = train_lgb_clf(X_train, y_econ_train)
    print(f"  LightGBM econ (adv > {ECON_BPS:.2f} bps) trained in {time.time() - t0:.1f}s; "
          f"RSS {rss_gb():.2f} GB (base rate {y_econ_train.mean() * 100:.1f}%)")

    del X_train, y_train, adv_train, y_econ_train
    gc.collect()

    probs = {
        "is_toxic": predict_chunked(
            lambda s, e: arms["is_toxic"].predict_proba(X_test[s:e])[:, 1], n_test).astype(np.float32),
        "adverse(reg)": predict_chunked(
            lambda s, e: arms["adverse(reg)"].predict(X_test[s:e]), n_test).astype(np.float32),
        "econ": predict_chunked(
            lambda s, e: arms["econ"].predict_proba(X_test[s:e])[:, 1], n_test).astype(np.float32),
    }
    del X_test
    gc.collect()

    print(f"  OOS quality: AUC(is_toxic) {auc_mw(probs['is_toxic'], y_test):.4f} | "
          f"AUC(econ label) {auc_mw(probs['econ'], (adv_test > ECON_BPS).astype(np.int8)):.4f} | "
          f"Spearman(pred_adv, actual adv) {spearman_sub(probs['adverse(reg)'], adv_test):+.4f}")

    # ---- sign audit before any PnL table ----
    sign_audit(y_test, adv_test, probs["is_toxic"])

    # ---- market maker simulation (H2) ----
    rets_all = SPREAD_CAPTURED_BPS - adv_test - (MAKER_FEE * 10000)
    total_all = n_test
    print(f"\n--- MARKET MAKER EXECUTION RESULTS "
          f"(test = {Path(test_file).stem}, {total_all:,} trades) ---")
    calc_metrics(rets_all, "Baseline (No Filter)", total_all)

    print("\n--- ORACLE GRID (reject top-N% by ACTUAL adverse_bps; ceiling of any filter) ---")
    points = []
    for pct in (10, 20, 30):
        kept = reject_top_mask(adv_test, pct)
        calc_metrics(rets_all[kept], f"ORACLE reject top{pct}%", total_all)
        points.append((f"ORACLE reject top{pct}%", kept))

    for arm in ("is_toxic", "adverse(reg)", "econ"):
        print(f"\n--- LIGHTGBM {arm.upper()} QUANTILE GRID (reject top-N% by predicted score) ---")
        for pct in (10, 20, 30):
            kept = reject_top_mask(probs[arm], pct)
            calc_metrics(rets_all[kept], f"LightGBM {arm} reject top{pct}%", total_all)
            points.append((f"LightGBM {arm} reject top{pct}%", kept))

    oracle_gain_20 = float(rets_all[reject_top_mask(adv_test, 20)].mean() - rets_all.mean())
    print(f"\n  Decision readout: oracle gain at top-20% = {oracle_gain_20:+.3f} bps (ceiling).")
    print("  Model gains above are to be read against this ceiling; if the ceiling is small, "
          "per-trade adverse-selection tail is largely unpredictable from order flow.")

    bootstrap_gains(tt_test, rets_all, points)

    con.close()
    print("\nDone.")


if __name__ == "__main__":
    _p = argparse.ArgumentParser(description="Market-maker execution simulator v3")
    _p.add_argument("--symbol", default="BTCUSDT", help="e.g. BTCUSDT, ETHUSDT")
    _args = _p.parse_args()
    run_top_tier_simulation(_args.symbol)
