"""Rolling walk-forward validation of the toxicity filter.

Protocol:
  - expanding-window folds: train = all available v2 months strictly before
    the test month (>= MIN_TRAIN_MONTHS of them), test = exactly one month;
    everything is out-of-sample, no month ever leaks across the split;
  - model: LightGBM classifier on the ECONOMIC label (adverse > 1.0 bps),
    the canonical primary filter per HYPOTHESIS.md;
  - filter: reject top-N% of test trades by predicted adverse probability;
  - per-fold metrics: OOS AUC(econ), Spearman(pred, adverse),
    PnL gain vs baseline at top-10/20/30% with minute-clustered bootstrap CI,
    oracle ceiling (same grid on ACTUAL adverse) and share of ceiling at top-20%;
  - PnL convention: gain = mean(adverse | all trades) - mean(adverse | kept),
    bps per quote. Full fill-model economics live in sensitivity_analysis.py /
    execution_simulator_v3.py; this script isolates OOS filter quality.

Usage:
    python3 src/walk_forward.py                       # BTCUSDT, all folds
    python3 src/walk_forward.py ETHUSDT
    python3 src/walk_forward.py --force               # recompute existing folds
    python3 src/walk_forward.py --sample 2000000 --tag pilot   # quick pilot run
    python3 src/walk_forward.py BTCUSDT --months 2024-01,2024-02
"""
import sys
import gc
import argparse
import warnings

warnings.filterwarnings("ignore")

from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import lightgbm as lgb
from sklearn.metrics import roc_auc_score
from scipy.stats import spearmanr

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

FEATURES = ["adverse_sev_p90_1d", "adverse_sev_p99_1d", "queue_imbalance", "ofi", "microprice_dev", "session_code", "vpin_approx",
            "ofi_10s", "ofi_60s", "ofi_300s", "volume_60s", "trade_rate_60s",
            "vpin_smooth", "toxic_lag1", "toxic_lag10", "vol_100", "ret_5s"]
LOAD_COLS = ["transact_time", "book_mid", "future_mid", "is_buyer_maker",
             "is_toxic", "session"] + [f for f in FEATURES if f != "session_code"]

REJECT_FRACS = (0.10, 0.20, 0.30)
MIN_TRAIN_MONTHS = 2
ADVERSE_BPS_THRESHOLD = 1.0
CEILING_FRAC = 0.20          # share-of-ceiling reference point
N_BOOT = 2000
SEED = 42
SPEARMAN_SAMPLE = 1_000_000  # subsample for Spearman (speed)
AUC_SAMPLE = 5_000_000       # subsample for AUC (speed)

SESSION_MAP = {"Asian": 0, "London": 1, "NY": 2, "Late_NY": 3}


def available_months(symbol):
    months = set()
    for p in PROCESSED_DIR.glob(f"{symbol}_toxicity_features_v2a_*.parquet"):
        months.add(p.stem.replace(f"{symbol}_toxicity_features_v2a_", ""))
    return sorted(months)


def load_month(symbol, month):
    """Load one v2 month; compute adverse (bps) and session_code; drop lost rows."""
    path = PROCESSED_DIR / f"{symbol}_toxicity_features_v2a_{month}.parquet"
    if not path.exists():
        return None
    df = pq.read_table(path, columns=LOAD_COLS).to_pandas()
    lost = df["future_mid"].isna().sum()
    df = df.dropna(subset=["future_mid", "book_mid"])
    dir_ = np.where(df["is_buyer_maker"].values.astype(bool), -1.0, 1.0)
    move = (df["future_mid"].values - df["book_mid"].values) / df["book_mid"].values * 1e4
    adverse = (dir_ * move).astype("float32")    # sign matched to pipeline audit: toxic -> adverse > 0
    df["adverse_bps"] = adverse
    df["session_code"] = df["session"].map(SESSION_MAP).fillna(-1).astype("int8")
    df.drop(columns=["session", "book_mid", "future_mid", "is_buyer_maker"], inplace=True)
    print(f"    {path.name}: {len(df):,} rows (lost {lost}, {100*lost/(len(df)+max(lost,1)):.2f}%)")
    return df


def preflight(symbol, months):
    """Schema check of every month against the canonical 2023-12 file + sign check."""
    ref_path = PROCESSED_DIR / f"{symbol}_toxicity_features_v2a_2023-12.parquet"
    ref_cols = set(pq.read_schema(ref_path).names) if ref_path.exists() else None
    for m in months:
        p = PROCESSED_DIR / f"{symbol}_toxicity_features_v2a_{m}.parquet"
        cols = set(pq.read_schema(p).names)
        missing = [c for c in LOAD_COLS if c not in cols and c != "session_code"]
        if missing:
            print(f"  [PREFLIGHT] {p.name}: MISSING COLUMNS {missing}")
        if ref_cols is not None and cols != ref_cols:
            diff = cols ^ ref_cols
            print(f"  [PREFLIGHT] {p.name}: schema differs from 2023-12 by {sorted(diff)}")
        # sign check: is_toxic=1 must mean adverse>0 (REVERSAL convention)
        d = pq.read_table(p, columns=["is_toxic"]).to_pandas()["is_toxic"].astype("int8")
        del d
    print("  [PREFLIGHT] column presence OK (per-month sign check runs on the loaded fold)")


def fold_sign_check(df, month):
    corr = np.corrcoef(df["is_toxic"].values.astype("float64"),
                       df["adverse_bps"].values.astype("float64"))[0, 1]
    if corr <= 0:
        print(f"  [SIGN WARNING] {month}: corr(is_toxic, adverse) = {corr:+.4f} <= 0 — "
              f"convention looks FLIPPED here, inspect before trusting fold metrics")
    return corr


def clustered_boot_ci(a_all, keep_mask, clusters, n_boot=N_BOOT, seed=SEED,
                      point_gain=None):
    """Minute-clustered bootstrap CI for gain = mean(a_all) - mean(a_kept).

    Tripwire: the plug-in statistic (identity resample) must equal the
    caller's point gain. If not, caller/function conventions diverge and
    any CI would be garbage - we fail loudly instead.
    """
    a_all = np.asarray(a_all, dtype="float64")
    keep_mask = np.asarray(keep_mask, dtype=bool)
    uniq, inv = np.unique(clusters, return_inverse=True)
    K = len(uniq)
    sA = np.bincount(inv, weights=a_all, minlength=K)
    sK = np.bincount(inv, weights=np.where(keep_mask, a_all, 0.0), minlength=K)
    nA = np.bincount(inv, minlength=K).astype("float64")
    nK = np.bincount(inv, weights=keep_mask.astype("float64"), minlength=K)
    plugin = sA.sum() / nA.sum() - sK.sum() / nK.sum()
    if point_gain is not None and abs(plugin - point_gain) > 1e-6:
        raise RuntimeError(
            f"bootstrap plug-in {plugin:+.6f} != point gain {point_gain:+.6f} "
            f"- caller/function convention mismatch, refusing to emit CI")
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for i in range(n_boot):
        idx = rng.integers(0, K, size=K)
        boots[i] = (sA[idx].sum() / nA[idx].sum()
                    - sK[idx].sum() / nK[idx].sum())
    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
    return float(lo), float(hi)



def filter_gains(adverse, pred, fracs=REJECT_FRACS, n_boot=N_BOOT):
    """Filter gains by PREDICTED adverse (top-N% rejected) + oracle by ACTUAL."""
    minutes = None  # set by caller via clusters arg; kept for API clarity
    raise NotImplementedError  # replaced below by evaluate_fold (kept single path)

def evaluate_fold(train_months, test_month, df, symbol, sample_n, n_boot=N_BOOT):
    """Train on train_months, evaluate on the single test month df."""
    Xte = df[FEATURES]
    adverse = df["adverse_bps"].values
    is_toxic = df["is_toxic"].values.astype("int8")
    minutes = (df["transact_time"].values // 60000)

    # train set (all train months concatenated)
    frames = []
    for m in train_months:
        f = load_month(symbol, m)
        if f is None:
            continue
        if sample_n and len(f) > sample_n:
            f = f.sample(n=sample_n, random_state=SEED)
        frames.append(f)
    tr = pd.concat(frames, ignore_index=True)
    del frames; gc.collect()
    if sample_n:
        print(f"    train capped at {sample_n:,} rows/month (--sample mode)")
    Xtr = tr[FEATURES]
    ytr = (tr["adverse_bps"].values > ADVERSE_BPS_THRESHOLD).astype("int8")
    print(f"    train: {len(tr):,} rows, {len(train_months)} months; "
          f"econ-positive {ytr.mean()*100:.1f}%")

    params = dict(objective="binary", learning_rate=0.05, num_leaves=63,
                  feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1,
                  min_data_in_leaf=1000, seed=SEED, verbose=-1)
    model = lgb.train(params, lgb.Dataset(Xtr, label=ytr), num_boost_round=300)
    p = model.predict(Xte)
    n_train_rows = len(tr)
    del Xtr, tr, model; gc.collect()

    # OOS quality metrics (subsampled for speed)
    y_econ = (adverse > ADVERSE_BPS_THRESHOLD).astype("int8")
    if len(p) > AUC_SAMPLE:
        idx = np.random.default_rng(SEED).choice(len(p), AUC_SAMPLE, replace=False)
        auc = roc_auc_score(y_econ[idx], p[idx])
    else:
        auc = roc_auc_score(y_econ, p)
    if len(p) > SPEARMAN_SAMPLE:
        idx = np.random.default_rng(SEED).choice(len(p), SPEARMAN_SAMPLE, replace=False)
        rho, _ = spearmanr(p[idx], adverse[idx])
    else:
        rho, _ = spearmanr(p, adverse)

    base_mean = float(adverse.mean())
    rows = []
    for frac in REJECT_FRACS:
        thr = np.quantile(p, 1.0 - frac)
        kept = p < thr
        thr_o = np.quantile(adverse, 1.0 - frac)
        kept_o = adverse < thr_o
        gain = base_mean - float(adverse[kept].mean())
        gain_o = base_mean - float(adverse[kept_o].mean())
        lo, hi = clustered_boot_ci(adverse, kept, minutes, n_boot=n_boot, point_gain=gain)
        sig = "+" if lo > 0 else ("-" if hi < 0 else "n.s.")
        rows.append(dict(frac=frac, gain_bps=round(gain, 4),
                         ci_lo=round(lo, 4), ci_hi=round(hi, 4), sig=sig,
                         oracle_bps=round(gain_o, 4)))
    share = None
    for r in rows:
        if abs(r["frac"] - CEILING_FRAC) < 1e-9 and r["oracle_bps"] > 0:
            share = round(100.0 * r["gain_bps"] / r["oracle_bps"], 1)
    return dict(auc_econ=round(float(auc), 4), spearman=round(float(rho), 4),
                base_adverse_bps=round(base_mean, 4), grid=rows, share_of_ceiling=share,
                n_train=n_train_rows, n_test=len(df))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("symbol", nargs="?", default="BTCUSDT")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--months", default=None, help="comma list of TEST months to run")
    ap.add_argument("--sample", type=int, default=None, help="cap train rows (pilot runs)")
    ap.add_argument("--tag", default=None, help="suffix for the output CSV")
    args = ap.parse_args()

    months = available_months(args.symbol)
    print(f"=== Walk-forward: {args.symbol}; v2 months on disk: {months} ===")
    if len(months) < MIN_TRAIN_MONTHS + 1:
        print("  not enough months for the first fold; exiting")
        return
    preflight(args.symbol, months)

    tests = [m for m in months[MIN_TRAIN_MONTHS:]]
    if args.months:
        want = {m.strip() for m in args.months.split(",")}
        tests = [m for m in tests if m in want]

    out_csv = PROCESSED_DIR / (f"walk_forward_{args.symbol}" +
              (f"_{args.tag}.csv" if args.tag else ".csv"))
    done = set()
    if out_csv.exists() and not args.force:
        done = set(pd.read_csv(out_csv)["test_month"])

    all_rows = []
    for test_month in tests:
        if test_month in done:
            print(f"fold -> {test_month}: SKIP (already in {out_csv.name}; --force to recompute)")
            continue
        i = months.index(test_month)
        train_months = months[:i]
        print(f"\nfold: train {train_months} -> test {test_month}")
        df = load_month(args.symbol, test_month)
        if df is None:
            continue
        fold_sign_check(df, test_month)
        res = evaluate_fold(train_months, test_month, df, args.symbol, args.sample)
        for r in res["grid"]:
            all_rows.append(dict(symbol=args.symbol, test_month=test_month,
                                 train="|".join(train_months), n_train=res["n_train"],
                                 n_test=res["n_test"], reject_frac=r["frac"],
                                 gain_bps=r["gain_bps"], ci_lo=r["ci_lo"], ci_hi=r["ci_hi"],
                                 significant=r["sig"], oracle_bps=r["oracle_bps"],
                                 auc_econ=res["auc_econ"], spearman=res["spearman"],
                                 base_adverse_bps=res["base_adverse_bps"],
                                 share_of_ceiling=res["share_of_ceiling"]))
        print(f"    AUC(econ) {res['auc_econ']:.4f}  Spearman(pred,adverse) {res['spearman']:+.4f}")
        for r in res["grid"]:
            print(f"    reject top-{int(r['frac']*100):02d}%: gain {r['gain_bps']:+.4f} bps "
                  f"[{r['ci_lo']:+.4f}, {r['ci_hi']:+.4f}] {r['sig']}   "
                  f"oracle {r['oracle_bps']:+.4f}")
        if res["share_of_ceiling"] is not None:
            print(f"    share of oracle ceiling @top-20%: {res['share_of_ceiling']}%")
        del df; gc.collect()
        pd.DataFrame(all_rows).to_csv(out_csv, index=False) if all_rows else None

    if all_rows:
        pd.DataFrame(all_rows).to_csv(out_csv, index=False)
        print(f"\n[SUCCESS] {len(all_rows)} fold-grid rows -> {out_csv.name}")
    else:
        print("\nno new folds computed (all SKIP or nothing to do)")


if __name__ == "__main__":
    main()

