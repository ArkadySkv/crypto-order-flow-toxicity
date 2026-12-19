
"""
Session heterogeneity analysis (H3): per-session model quality, PnL gains,
oracle ceilings, day-of-week effects and hourly adverse profile.

Training protocol matches sensitivity_analysis.py: econ classifier
(adverse > 1.0 bps) = primary, is_toxic classifier = contrast;
train = all months except the last, test = the last month.

Outputs:
  - per-session table: n, share, mean adverse, econ base rate,
    AUC(econ), AUC(is_toxic), PnL gain of the global econ filter
    (spread=0.50, gamma=0.10, matched baseline) with minute-clustered
    bootstrap CI, and oracle top-20% ceiling gain within the session
  - day-of-week table (UTC; epoch-based, 0 = Thursday)
  - hourly adverse profile (24 UTC hours)
  - cross-session comparison: max/min gain sessions, CI disjointness

Usage:
    python3 src/session_breakdown.py
    python3 src/session_breakdown.py --symbol ETHUSDT
"""
import argparse
import gc
import glob
import sys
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

ECON_THRESHOLD_BPS = 1.0
SPREAD = 0.50          # half-spread captured, bps (headline point)
GAMMA = 0.10           # adverse-linked fill strength
LAMBDA_BASE = 0.5
N_BOOT = 1000
SEED = 42

SESSION_ORDER = ["Asian", "London", "NY", "Late_NY"]
DOW_NAMES = ["Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Wed"]  # epoch day 0 = Thursday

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


def detect_dataset(symbol):
    v2 = sorted(glob.glob(str(PROCESSED_DIR / f"{symbol}_toxicity_features_v2_2023-*.parquet")))
    if v2:
        return v2, FEATURES_V2, True
    base = sorted(glob.glob(str(PROCESSED_DIR / f"{symbol}_toxicity_features_2023-*.parquet")))
    return base, FEATURES_BASE, False


def parquet_columns(con, path):
    rows = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{path}')").fetchall()
    return [r[0] for r in rows]


def dropna_condition(cols, features):
    """WHERE clause over columns PHYSICALLY present in the parquet only.
    Computed aliases (session_code) are never NULL, so excluding them
    keeps the row set identical to prepare_matrix (asserted per file)."""
    cond = []
    for c in features:
        if c in cols:
            cond.append(f'"{c}" IS NOT NULL')
    for c in ("future_mid", "book_mid"):
        if c in cols:
            cond.append(f'"{c}" IS NOT NULL')
    return " AND ".join(cond)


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


def stream_labels(con, prepared):
    """Stream is_toxic labels aligned with prepare_matrix (same WHERE per file)."""
    parts = []
    for p, sql, c in prepared:
        where = sql.split(" WHERE ", 1)[1]
        cols, _ = fetch_columns(con, f"SELECT is_toxic FROM read_parquet('{p}') WHERE {where}")
        arr = np.asarray(cols["is_toxic"]).astype(np.int8)
        if len(arr) != c:
            raise RuntimeError(f"{Path(p).name}: labels {len(arr)} != expected {c}")
        parts.append(arr)
        del cols
        gc.collect()
    return np.concatenate(parts)


def fetch_meta(con, p, where):
    """Per-test-row metadata aligned with the matrix: tt, session, side, labels."""
    cols, _ = fetch_columns(con, (
        f"SELECT transact_time, session, is_buyer_maker, is_toxic, "
        f"{ADVERSE_EXPR} AS adverse_bps FROM read_parquet('{p}') WHERE {where}"))
    return cols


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
    m = float(adv.mean())
    print("\n--- SIGN AUDIT (label convention) ---")
    print(f"  mean adverse_bps: {m:+.4f} (must be materially positive for a maker)")
    if m <= 0:
        print("  -> ALERT REVERSED: labels are inverted vs adverse selection. Aborting.")
        sys.exit(2)
    print("  -> OK CANONICAL. Continuing.")


def lam_adverse(z, gamma):
    return np.clip(LAMBDA_BASE + gamma * z, 0.02, 1.0)


def bootstrap_gain(tt, mask, er_all, n_boot=N_BOOT, seed=SEED):
    """Clustered (minute) bootstrap of mean(er | kept) - mean(er | all).
    Clusters are built from the FULL tt of the sample passed in, so
    bincount weights never diverge in length."""
    rng = np.random.default_rng(seed)
    minute_ids = np.asarray(tt) // 60000
    uniq, inv = np.unique(minute_ids, return_inverse=True)
    n_clusters = len(uniq)
    kept = np.asarray(mask, dtype=bool)
    er_all = np.asarray(er_all, dtype=np.float64)
    total_sum = np.bincount(inv, weights=er_all, minlength=n_clusters)
    total_cnt = np.bincount(inv, minlength=n_clusters).astype(float)
    kept_sum = np.bincount(inv[kept], weights=er_all[kept], minlength=n_clusters)
    kept_cnt = np.bincount(inv[kept], minlength=n_clusters).astype(float)
    gains = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n_clusters, n_clusters)
        gains[b] = (kept_sum[idx].sum() / kept_cnt[idx].sum()
                    - total_sum[idx].sum() / total_cnt[idx].sum())
    point = float(er_all[kept].mean() - er_all.mean())
    lo, hi = np.percentile(gains, [2.5, 97.5])
    if lo > 0:
        verdict = "SIGNIFICANT (+)"
    elif hi < 0:
        verdict = "SIGNIFICANT (-)"
    else:
        verdict = "not significant"
    return point, lo, hi, verdict


def dow_index(tt_ms):
    """0 = Thursday (epoch day 0). Verify: 2023-12-01 -> Fri."""
    return (np.asarray(tt_ms) // 86400000) % 7


def hour_of_day(tt_ms):
    return (np.asarray(tt_ms) // 3600000) % 24


def run_session_breakdown(symbol):
    print("Loading data...")
    files, features, is_v2 = detect_dataset(symbol)
    if not files:
        raise FileNotFoundError(f"No parquet files found for {symbol} in {PROCESSED_DIR}.")
    print(f"Dataset: {len(files)} file(s), {len(features)} features "
          f"({'v2 rolling-window' if is_v2 else 'base'}) for {symbol}")

    con = duckdb.connect()
    month_of = lambda p: Path(p).stem.split("2023-")[1][:2]
    train_files = [f for f in files if month_of(f) != month_of(files[-1])]
    test_file = files[-1]

    print("\nPreparing train matrix (DuckDB/numpy, float32)...")
    X_train, adv_train, prepared = prepare_matrix(con, train_files, features)
    y_is = stream_labels(con, prepared)
    y_econ = (adv_train > ECON_THRESHOLD_BPS).astype(np.int32)
    print(f"  econ label: adverse > {ECON_THRESHOLD_BPS:.2f} bps, base rate "
          f"{y_econ.mean() * 100:.1f}%")

    print("\nTraining LightGBM classifiers (econ = primary, is_toxic = contrast)...")
    econ_clf = train_lgb_clf(X_train, y_econ)
    is_clf = train_lgb_clf(X_train, y_is)
    print(f"  trained; RSS {rss_gb():.2f} GB")

    print("\nPreparing test month...")
    X_test, adv_test, prepared_test = prepare_matrix(con, [test_file], features)
    meta_parts = []
    for p, sql, c in prepared_test:
        where = sql.split(" WHERE ", 1)[1]
        m = fetch_meta(con, p, where)
        if len(m["transact_time"]) != c:
            raise RuntimeError(f"{Path(p).name}: meta rows {len(m['transact_time'])} != {c}")
        meta_parts.append(m)
    tt = np.concatenate([m["transact_time"] for m in meta_parts]).astype(np.int64)
    sess = np.concatenate([np.asarray(m["session"]).astype(str) for m in meta_parts])
    is_toxic_test = np.concatenate([np.asarray(m["is_toxic"]).astype(np.int8) for m in meta_parts])
    adv_chk = np.concatenate([np.asarray(m["adverse_bps"]) for m in meta_parts])
    del meta_parts
    gc.collect()

    # Integrity: SQL-computed adverse must match the matrix column
    if not np.allclose(adv_chk, adv_test, atol=1e-4, rtol=1e-5):
        raise RuntimeError("adverse_bps mismatch between matrix and meta fetch")
    del adv_chk
    n_test = len(tt)
    print(f"  test rows: {n_test:,}; RSS {rss_gb():.2f} GB")

    sign_audit(adv_test)

    print("Predicting...")
    p_econ = predict_chunked(econ_clf, X_test)
    p_is = predict_chunked(is_clf, X_test)
    auc_econ_all = auc_mw(p_econ, (adv_test > ECON_THRESHOLD_BPS).astype(np.int8))
    auc_is_all = auc_mw(p_is, is_toxic_test)
    print(f"  OOS AUC: econ {auc_econ_all:.4f} | is_toxic {auc_is_all:.4f}")

    del X_test
    gc.collect()

    # Global econ filter: reject top-20% by predicted score
    q80 = np.quantile(p_econ, 0.80)
    mask = p_econ <= q80

    # Fill model: adverse-linked, gamma=GAMMA, matched to the whole test sample
    z = (adv_test - adv_test.mean()) / (adv_test.std() + 1e-12)
    lam_full = lam_adverse(z, GAMMA)
    net = SPREAD - adv_test
    er_all = lam_full * net

    # ---------------- Per-session table ----------------
    print(f"\n--- PER-SESSION TABLE (econ filter top-20%, spread={SPREAD}, "
          f"gamma={GAMMA}, matched baseline) ---")
    print(f"  {'session':<8} {'n':>10} {'share':>6} {'adv':>7} {'base%':>6} "
          f"{'AUCe':>6} {'AUCi':>6} {'gain':>8} {'95% CI':>21} {'oracle':>8} verdict")
    results = {}
    for s in SESSION_ORDER:
        sel = sess == s
        n_s = int(sel.sum())
        if n_s < 1000:
            print(f"  {s:<8} {n_s:>10,} (skipped: too few rows)")
            continue
        adv_s = adv_test[sel]
        er_s = er_all[sel]
        mask_s = mask[sel]
        tt_s = tt[sel]
        auc_e = auc_mw(p_econ[sel], (adv_s > ECON_THRESHOLD_BPS).astype(np.int8))
        auc_i = auc_mw(p_is[sel], is_toxic_test[sel])
        pt, lo, hi, verdict = bootstrap_gain(tt_s, mask_s, er_s)
        # Oracle top-20% WITHIN session (ceiling for session-local ranking)
        thr = np.quantile(adv_s, 1 - 0.20)
        omask = adv_s <= thr
        o_pt, o_lo, o_hi, _ = bootstrap_gain(tt_s, omask, er_s)
        share = n_s / n_test * 100
        base_rate = float((adv_s > ECON_THRESHOLD_BPS).mean() * 100)
        print(f"  {s:<8} {n_s:>10,} {share:>5.1f}% {adv_s.mean():>+7.3f} {base_rate:>5.1f}% "
              f"{auc_e:>6.4f} {auc_i:>6.4f} {pt:>+8.3f} [{lo:+.3f},{hi:+.3f}] {o_pt:>+8.3f} {verdict}")
        results[s] = dict(n=n_s, auc_e=auc_e, auc_i=auc_i, gain=pt, lo=lo, hi=hi,
                          oracle=o_pt, verdict=verdict)

    # ---------------- Day-of-week ----------------
    print("\n--- DAY-OF-WEEK (UTC; epoch-based) ---")
    dow = dow_index(tt)
    for d in range(7):
        sel = dow == d
        if sel.sum() < 1000:
            continue
        print(f"  {DOW_NAMES[d]}: n={int(sel.sum()):>10,} ({sel.sum() / n_test * 100:4.1f}%) "
              f"| mean adverse {adv_test[sel].mean():+.3f} bps "
              f"| base rate {(adv_test[sel] > ECON_THRESHOLD_BPS).mean() * 100:5.1f}% "
              f"| filter gain {er_all[sel & mask].mean() - er_all[sel].mean():+.3f} bps")

    # ---------------- Hourly adverse profile ----------------
    print("\n--- HOURLY ADVERSE PROFILE (UTC hours; mean adverse_bps / n) ---")
    hr = hour_of_day(tt)
    row = []
    for h in range(24):
        sel = hr == h
        row.append(f"{h:02d}:{adv_test[sel].mean():+.2f}")
    for i in range(0, 24, 8):
        print("  " + "  ".join(row[i:i + 8]))

    # ---------------- Cross-session comparison ----------------
    print("\n--- CROSS-SESSION COMPARISON ---")
    if len(results) >= 2:
        best = max(results, key=lambda s: results[s]["gain"])
        worst = min(results, key=lambda s: results[s]["gain"])
        b, w = results[best], results[worst]
        disjoint = (b["lo"] > w["hi"]) or (w["lo"] > b["hi"])
        spread_auc = max(results[s]["auc_e"] for s in results) - min(results[s]["auc_e"] for s in results)
        print(f"  best session:  {best:<8} gain {b['gain']:+.3f} [{b['lo']:+.3f}, {b['hi']:+.3f}]")
        print(f"  worst session: {worst:<8} gain {w['gain']:+.3f} [{w['lo']:+.3f}, {w['hi']:+.3f}]")
        print(f"  95% CIs {'DISJOINT' if disjoint else 'overlap'}; "
              f"AUC(econ) spread across sessions: {spread_auc:.4f}")
        verdict = ("HETEROGENEOUS (CI-disjoint gains)" if disjoint
                   else "partially heterogeneous (CIs overlap)")
        print(f"  => Session heterogeneity: {verdict}")

    con.close()
    print("\nDone.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="BTCUSDT")
    args = ap.parse_args()
    run_session_breakdown(args.symbol)


if __name__ == "__main__":
    main()
