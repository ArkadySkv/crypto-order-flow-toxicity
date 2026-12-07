
"""
Market-maker execution simulator v2.2 (DuckDB -> numpy, no pandas).

Fetch cascade is version-independent:
    fetch_arrow_table -> arrow -> __arrow_c_stream__ -> fetch_record_batch
    -> fetchnumpy -> fetchall
Builds with no pyarrow integration (e.g. duckdb 2.0.x wheels) fall through
to fetchnumpy, which needs no pyarrow at all. The path actually used is
printed per file ("fetch path: ...").

Also prints a SIGN AUDIT (mean adverse cost by is_toxic label, toxic share
among rejected trades, OOS AUC) before any PnL table.

Usage:
    python3 src/execution_simulator_v2.py
"""
import gc
import glob
import time
import warnings
from pathlib import Path

import numpy as np
import duckdb
import lightgbm as lgb
from scipy.stats import rankdata
from sklearn.linear_model import SGDClassifier

warnings.filterwarnings("ignore")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

FEATURES_V2 = ['queue_imbalance', 'ofi', 'microprice_dev', 'vpin_approx', 'session_code',
               'ofi_10s', 'ofi_60s', 'ofi_300s', 'vol_100', 'ret_5s',
               'trade_rate_60s', 'volume_60s', 'toxic_lag1', 'toxic_lag10', 'vpin_smooth']
FEATURES_BASE = ['queue_imbalance', 'ofi', 'microprice_dev', 'vpin_approx', 'session_code']
TARGET = 'is_toxic'

MAKER_FEE = 0.0000
SPREAD_CAPTURED_BPS = 1.0
ANNUALIZATION = np.sqrt(525600 * 2)

CHUNK = 2_000_000

SESSION_CASE = ("CASE WHEN session = 'Asian' THEN 0 WHEN session = 'London' THEN 1 "
                "WHEN session = 'NY' THEN 2 WHEN session = 'Late_NY' THEN 3 ELSE 0 END")

# adverse selection cost of the maker, bps: positive = maker loses
ADVERSE_EXPR = ("((future_mid - book_mid) / book_mid) * "
                "(CASE WHEN is_buyer_maker THEN -1.0 ELSE 1.0 END) * 10000.0")


# ----------------------------------------------------------------- fetch
def _cols_from_arrow_table(tbl):
    names = list(tbl.column_names)
    return {n: tbl.column(n).to_numpy(zero_copy_only=False) for n in names}


def fetch_columns(con, sql):
    """Execute SQL and return (dict colname -> numpy array, path_used).

    Tries, in order:
      1. result.fetch_arrow_table()   (most builds with pyarrow present)
      2. result.arrow()               (older/other naming)
      3. result.__arrow_c_stream__    (Arrow PyCapside interface)
      4. result.fetch_record_batch()  (record-batch reader)
      5. result.fetchnumpy()          (no pyarrow required, always available)
      6. result.fetchall()            (last resort, row-wise)
    A missing method or an exception inside a step does not abort: the
    cascade simply moves to the next step.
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
def detect_dataset():
    v2 = sorted(glob.glob(str(PROCESSED_DIR / "BTCUSDT_toxicity_features_v2_2023-*.parquet")))
    if v2:
        return v2, FEATURES_V2, True
    base = sorted(glob.glob(str(PROCESSED_DIR / "BTCUSDT_toxicity_features_2023-*.parquet")))
    return base, FEATURES_BASE, False


def parquet_columns(con, path):
    """Column names via positional DESCRIBE read (version-independent)."""
    rows = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()
    return [r[0] for r in rows]


def build_load_sql(path, features, cols):
    """SELECT features + side columns with a dropna WHERE, from one parquet.

    session_code is taken from the file when present, computed from
    'session' when the file carries sessions, or set to a neutral 0.
    """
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
    """Fetch one file through the duckdb fetch cascade and scatter it into
    preallocated numpy buffers. Returns the number of rows filled."""
    cols, path_used = fetch_columns(con, sql)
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
    print(f"  fetch path: {path_used}")
    return n


# ----------------------------------------------------------------- training
def stream_moments(X, chunk=CHUNK):
    """Mean/std in float64 without materializing a full float64 copy."""
    n, k = X.shape
    cnt = 0.0
    s1 = np.zeros(k, dtype=np.float64)
    s2 = np.zeros(k, dtype=np.float64)
    for s in range(0, n, chunk):
        e = min(s + chunk, n)
        blk = X[s:e].astype(np.float64)
        s1 += blk.sum(axis=0)
        s2 += np.square(blk).sum(axis=0)
        cnt += (e - s)
        del blk
    mean = s1 / cnt
    var = np.maximum(s2 / cnt - mean ** 2, 1e-12)
    return mean, np.sqrt(var)


def train_lgb(X, y):
    w = float((y == 0).sum()) / max(float((y == 1).sum()), 1.0)
    model = lgb.LGBMClassifier(n_estimators=100, max_depth=3, scale_pos_weight=w,
                               random_state=42, n_jobs=-1, verbose=-1)
    model.fit(X, y)
    return model


def train_sgd_stream(X, y, mean, std, epochs=3):
    """Streaming LogisticRegression equivalent: SGDClassifier(loss='log_loss')
    over standardized chunks. Same class-weight policy as the original
    LogisticRegression (none), so the comparison stays fair."""
    clf = SGDClassifier(loss="log_loss", random_state=42, alpha=1e-4,
                        learning_rate="optimal", tol=None)
    classes = np.array([0, 1])
    rng = np.random.default_rng(42)
    n = X.shape[0]
    for _ in range(epochs):
        perm = rng.permutation(n)
        for s in range(0, n, CHUNK):
            idx = perm[s:min(s + CHUNK, n)]
            Xc = (X[idx] - mean) / std
            clf.partial_fit(Xc, y[idx], classes=classes)
            del Xc
        gc.collect()
    return clf


def predict_chunked(predict_fn, n, chunk=4_000_000):
    out = np.empty(n, dtype=np.float64)
    for s in range(0, n, chunk):
        e = min(s + chunk, n)
        out[s:e] = predict_fn(s, e)
    return out


# ----------------------------------------------------------------- analysis
def auc_mw(scores, labels):
    """AUC via Mann-Whitney ranks (tie-aware, matches roc_auc_score)."""
    scores = np.asarray(scores, dtype=np.float64)
    labels = np.asarray(labels)
    pos = labels == 1
    n1 = int(pos.sum())
    n0 = int(len(labels) - n1)
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = rankdata(scores)
    return float((r[pos].sum() - n1 * (n1 + 1) / 2.0) / (n1 * n0))


def sign_audit(y, adv, probs_lgb):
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
    cutoff = np.quantile(probs_lgb, 0.80)
    rej = probs_lgb > cutoff
    share = float(y[rej].mean()) * 100.0
    print(f"  toxic share among LightGBM top-20% rejected: {share:.2f}% vs base rate {base:.2f}%")
    if share < base:
        print("  -> ALERT: rejected trades are LESS toxic than average (model/label mismatch).")
    else:
        print("  -> rejected pool is enriched in toxic trades (consistent with the model).")


def calc_metrics(rets, name, total_all):
    n = len(rets)
    mean_ret = float(rets.mean())
    win = float((rets > 0).mean() * 100)
    std = float(rets.std())
    sharpe = (mean_ret / std) * ANNUALIZATION if std > 0 else 0.0
    print(f"  [{name}] Trades: {n:,} ({n / total_all * 100:.1f}% kept) | "
          f"Avg PnL: {mean_ret:.2f} bps | WinRate: {win:.2f}% | Sharpe: {sharpe:.2f}")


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
        verdict = "SIGNIFICANT" if lo > 0 else "not significant"
        print(f"  [{name}] PnL gain: {point:+.3f} bps | 95% CI: [{lo:+.3f}, {hi:+.3f}] bps | {verdict}")


# ----------------------------------------------------------------- pipeline
def run_top_tier_simulation():
    print("Loading data...")
    files, features, is_v2 = detect_dataset()
    if not files:
        raise FileNotFoundError(
            f"No parquet files found in {PROCESSED_DIR}. Run src/toxicity_features.py first.")
    if is_v2:
        print(f"Detected v2 dataset: {len(files)} file(s), {len(features)} features")
    else:
        print(f"v2 dataset not found, falling back to base features ({len(features)}). "
              "Run src/toxicity_features_v2.py for the rolling-window feature set.")

    con = duckdb.connect()
    month_of = lambda p: Path(p).stem.split("2023-")[1][:2]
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
    off = 0
    for p, sql, c in prepared:
        got = fill_from_sql(con, sql, features, X_train, y_train, None, None, None, off)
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
    print("\nTraining Models (LightGBM vs streaming LogReg)...")
    mean, std = stream_moments(X_train)
    zero_std = [f for f, s in zip(features, std) if s == 0]
    if zero_std:
        print(f"  [WARN] constant features (model will ignore them): {', '.join(zero_std)}")

    t0 = time.time()
    lgb_model = train_lgb(X_train, y_train)
    print(f"  LightGBM trained in {time.time() - t0:.1f}s; RSS {rss_gb():.2f} GB")

    t0 = time.time()
    sgd = train_sgd_stream(X_train, y_train, mean, std)
    print(f"  LogReg (SGD streaming) trained in {time.time() - t0:.1f}s; RSS {rss_gb():.2f} GB")

    del X_train, y_train
    gc.collect()

    probs_lgb = predict_chunked(lambda s, e: lgb_model.predict_proba(X_test[s:e])[:, 1],
                                n_test).astype(np.float32)
    probs_lr = predict_chunked(
        lambda s, e: sgd.predict_proba((X_test[s:e] - mean) / std)[:, 1], n_test).astype(np.float32)
    del X_test, mean, std
    gc.collect()

    print(f"  OOS AUC: LightGBM {auc_mw(probs_lgb, y_test):.4f} | LogReg {auc_mw(probs_lr, y_test):.4f}")

    # ---- sign audit before any PnL table ----
    sign_audit(y_test, adv_test, probs_lgb)

    # ---- market maker simulation (H2) ----
    rets_all = SPREAD_CAPTURED_BPS - adv_test - (MAKER_FEE * 10000)
    total_all = n_test
    print(f"\n--- MARKET MAKER EXECUTION RESULTS (test = {Path(test_file).stem}, "
          f"{total_all:,} trades) ---")
    calc_metrics(rets_all, "Baseline (No Filter)", total_all)

    points = []
    for model_name, probs in (("LightGBM", probs_lgb), ("LogReg", probs_lr)):
        print(f"\n--- WITH {model_name} FILTER (threshold grid) ---")
        for threshold in np.arange(0.50, 0.71, 0.05):
            kept = probs < threshold
            if kept.sum() == 0:
                continue
            calc_metrics(rets_all[kept], f"{model_name} thr={threshold:.2f}", total_all)

        print(f"\n--- {model_name} QUANTILE GRID (reject top-N% by predicted toxicity) ---")
        for pct in (10, 20, 30):
            cutoff = np.quantile(probs, 1 - pct / 100.0)
            kept = probs <= cutoff
            calc_metrics(rets_all[kept], f"{model_name} reject top{pct}%", total_all)
            points.append((f"{model_name} reject top{pct}%", kept))

    points.append(("LightGBM thr=0.60", probs_lgb < 0.60))
    bootstrap_gains(tt_test, rets_all, points)

    con.close()
    print("\nDone.")


if __name__ == "__main__":
    run_top_tier_simulation()
