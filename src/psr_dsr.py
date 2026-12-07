
"""
PSR / DSR validation of headline Sharpe ratios (Bailey & Lopez de Prado, 2014).

Implements, in per-period units (annualization is reporting-only):
  - Probabilistic Sharpe Ratio with skew/kurtosis correction:
        PSR(SR*) = Phi( (SR - SR*) * sqrt(n_eff - 1)
                        / sqrt(1 - g3*SR + (g4 - 1)/4 * SR^2) )
    where g3 = skewness, g4 = RAW kurtosis (normal = 3).
  - Expected max Sharpe under N zero-skill trials (eq. 1):
        SR0 = sqrt(V[SR]) * ((1 - gE) * Z(1 - 1/N) + gE * Z(1 - 1/(N*e)))
    with gE = Euler-Mascheroni constant.
  - DSR = PSR evaluated against SR0 (eq. 2) - the headline number.
  - Effective sample size via lag-1 autocorrelation:
        n_eff = n * (1 - rho) / (1 + rho)

IMPORTANT (saturation): on per-trade rows (~33M observations) PSR saturates to
1.0 regardless of deflation - z ~ SR*sqrt(n) is astronomically large. Feed this
module AGGREGATED per-minute PnL (the .npz produced by
`sensitivity_analysis.py --save-pnl`), where n ~ 44k/month and autocorrelation
is real. The npz mode also reports the PAIRED gain series (filter - matched
baseline), which is the headline statistic to deflate.

Usage:
    python3 src/psr_dsr.py --input results/pnl_btc.npz
    python3 src/psr_dsr.py --input results/pnl_btc.npz --n-trials 168
    python3 src/psr_dsr.py --input series.npy --label "econ top20"
    python3 src/psr_dsr.py --self-test
"""
import argparse
import math
import sys

import numpy as np
from scipy.stats import norm, skew as skewness, kurtosis

PERIODS_PER_YEAR = 525600  # per-minute series, 365 * 1440


# ------------------------------- core formulas -------------------------------

def effective_n(returns):
    """Effective sample size with lag-1 autocorrelation correction."""
    r = np.asarray(returns, dtype=np.float64)
    n = len(r)
    if n < 3:
        return float(n)
    r0 = r - r.mean()
    denom = float(np.dot(r0, r0))
    if denom <= 0:
        return float(n)
    rho = float(np.dot(r0[:-1], r0[1:]) / denom)
    rho = min(max(rho, -0.99), 0.99)
    return n * (1.0 - rho) / (1.0 + rho)


def psr(sr, sr0, n_eff, skew, kurt_raw):
    """Probabilistic Sharpe Ratio: P(true SR > sr0), skew/kurt-corrected."""
    sr = float(sr); sr0 = float(sr0)
    denom = 1.0 - skew * sr + (kurt_raw - 1.0) / 4.0 * sr * sr
    denom = math.sqrt(max(denom, 1e-12))
    n_eff = max(float(n_eff), 3.0)
    z = (sr - sr0) * math.sqrt(n_eff - 1.0) / denom
    return float(norm.cdf(z))


def sr0_expected_max(var_sr, n_trials):
    """Expected max Sharpe among N zero-skill trials (eq. 1), per-period units."""
    if var_sr is None or var_sr <= 0 or n_trials <= 1:
        return 0.0
    g_e = 0.5772156649015329
    z1 = norm.ppf(1.0 - 1.0 / n_trials)
    ze = norm.ppf(1.0 - 1.0 / (n_trials * math.e))
    return math.sqrt(var_sr) * ((1.0 - g_e) * z1 + g_e * ze)


def var_sr_approx(sr, n):
    """Var[SR] for a single series when no cross-trial SRs are available."""
    n = max(float(n), 2.0)
    return (1.0 + 0.5 * sr * sr) / n


def series_stats(returns):
    """Per-period SR, skew, raw kurtosis, n_eff, annualized SR."""
    r = np.asarray(returns, dtype=np.float64)
    sd = float(r.std(ddof=1)) if len(r) > 1 else 0.0
    sr = float(r.mean()) / sd if sd > 0 else 0.0
    g3 = float(skewness(r)) if len(r) >= 3 and sd > 0 else 0.0
    g4 = float(kurtosis(r, fisher=False)) if len(r) >= 4 and sd > 0 else 3.0
    n_eff = effective_n(r)
    return {"sr": sr, "skew": g3, "kurt": g4, "n_eff": n_eff,
            "n": len(r), "sr_ann": sr * math.sqrt(PERIODS_PER_YEAR)}


def deflated_sharpe(returns, n_trials, var_sr=None):
    """Full DSR pipeline for one series. Returns dict with PSR/SR0/DSR."""
    st = series_stats(returns)
    if var_sr is None:
        var_sr = var_sr_approx(st["sr"], st["n_eff"])
    sr0 = sr0_expected_max(var_sr, n_trials)
    psr_val = psr(st["sr"], sr0, st["n_eff"], st["skew"], st["kurt"])
    psr0_val = psr(st["sr"], 0.0, st["n_eff"], st["skew"], st["kurt"])
    return {**st, "sr0": sr0, "var_sr": float(var_sr),
            "dsr": psr_val, "psr": psr0_val}


# ------------------------------ grid bookkeeping ------------------------------

def count_grid():
    """Number of configurations explored by sensitivity_analysis.py:
    3 spreads x (1 baseline + 4 filters) x 3 gamma = 45 adverse-linked points
    (plus the uniform-lambda arm: 3 spreads x (4 baselines/filters lines x 5) = 60
    -> total 105; we deflate with the full 105)."""
    return 3 * (1 + 4) * 3 + 3 * (4 + 1) * 4


def paired_gain_key(key):
    """'gamma0.10|spr0.50|econ reject top20%' -> ('gamma0.10|spr0.50', filter name)."""
    parts = key.split("|")
    if len(parts) < 3:
        return None, None
    return "|".join(parts[:2]), parts[2]


# --------------------------------- reporting ----------------------------------

def report_npz(path, n_trials, drop_zeros=False, label_filter=None):
    d = np.load(path)
    axis = d["minute_axis"]
    keys = [k for k in d.files if k != "minute_axis"]
    if label_filter:
        keys = [k for k in keys if label_filter in k]
    if not keys:
        print(f"no series matching filter {label_filter!r} in {path}")
        return

    # NOTE: Var[SR] in Bailey-LPdP is the variance of the SR *estimator*
    # (std error), computed per series as (1 - g3*SR + (g4-1)/4*SR^2)/(n-1) -
    # NOT the cross-sectional spread of SRs across heterogeneous series
    # (a no-filter baseline would inflate it and kill all DSRs spuriously).

    print(f"\n--- PSR/DSR table: {path} ---")
    print(f"  trials (N): {n_trials} | SR0 source: estimator-variance per series")
    print(f"  {'series':<46} {'SR/period':>10} {'SR ann.':>10} "
          f"{'n_eff':>8} {'SR0':>9} {'PSR':>7} {'DSR':>7}")
    results = {}
    for k in keys:
        r = d[k].astype(np.float64)
        if drop_zeros:
            r = r[r != 0.0]
        res = deflated_sharpe(r, n_trials)
        results[k] = res
        print(f"  {k:<46} {res['sr']:>10.5f} {res['sr_ann']:>10.1f} "
              f"{res['n_eff']:>8.0f} {res['sr0']:>9.5f} {res['psr']:>7.3f} {res['dsr']:>7.3f}")

    # paired gains: filter minus matched baseline, same gamma/spread cell
    groups = {}
    for k in keys:
        head, tail = paired_gain_key(k)
        groups.setdefault(head, {})[tail] = k
    print(f"\n  paired gains (filter - matched baseline, same cell):")
    print(f"  {'cell':<30} {'filter':<24} {'gain SR/period':>14} {'gain SR ann.':>12} "
          f"{'n_eff':>8} {'DSR':>7}")
    for head, tails in sorted(groups.items()):
        if "BASELINE" not in tails:
            continue
        base = d[tails["BASELINE"]].astype(np.float64)
        for tail, k in sorted(tails.items()):
            if tail == "BASELINE":
                continue
            g = d[k].astype(np.float64) - base
            if drop_zeros:
                keep = g != 0.0
                g = g[keep]
            if len(g) < 10:
                continue
            res = deflated_sharpe(g, n_trials)
            flag = " **" if res["dsr"] < 0.95 else ""
            print(f"  {head:<30} {tail:<24} {res['sr']:>14.6f} {res['sr_ann']:>12.2f} "
                  f"{res['n_eff']:>8.0f} {res['dsr']:>7.3f}{flag}")


def report_series(path, n_trials, label):
    if path.endswith(".npz"):
        report_npz(path, n_trials)
        return
    if path.endswith(".npy"):
        r = np.load(path)
    elif path.endswith(".csv") or path.endswith(".txt"):
        r = np.loadtxt(path)
        if r.ndim > 1:
            r = r[:, 0]
    else:
        raise ValueError(f"unsupported input: {path}")
    r = np.asarray(r, dtype=np.float64)
    res = deflated_sharpe(r, n_trials)
    print(f"\n--- PSR/DSR: {label or path} ---")
    print(f"  n: {res['n']:,} | n_eff: {res['n_eff']:,.0f} | SR/period: {res['sr']:.6f}"
          f" | SR ann.: {res['sr_ann']:.2f}")
    print(f"  skew: {res['skew']:+.3f} | kurt(raw): {res['kurt']:.3f}"
          f" | SR0 (N={n_trials}): {res['sr0']:.6f}")
    print(f"  PSR (vs 0): {res['psr']:.4f} | DSR (vs SR0): {res['dsr']:.4f}")


# --------------------------------- self-tests ---------------------------------

def _self_test():
    failures = []

    def check(name, cond):
        print(f"  [{name:<28}] {'PASS' if cond else 'FAIL'}")
        if not cond:
            failures.append(name)

    rng = np.random.default_rng(7)

    # T1: PSR sanity - Gaussian iid standardized to EXACT SR = 3/sqrt(n)
    n = 20000
    x = rng.normal(0.0, 1.0, size=n)
    r = (x - x.mean()) / x.std(ddof=1) + 3.0 / math.sqrt(n)
    res = deflated_sharpe(r, n_trials=4)
    check("T1 PSR sanity (z~3)", 0.99 <= res["psr"] <= 1.0)

    # T2: DSR monotone decreasing in N (SR at the scale of SR0)
    sr_target = 0.02
    r = rng.normal(sr_target, 1.0, size=10000)
    dsrs = [deflated_sharpe(r, n_trials=nt)["dsr"] for nt in (4, 100, 1000, 10000)]
    check("T2 DSR monotone in N", all(a > b for a, b in zip(dsrs, dsrs[1:])))

    # T3: kurtosis penalty at formula level (same SR, heavier tails -> lower PSR)
    sr, sr0, ne = 0.05, 0.0, 5000.0
    p_norm = psr(sr, sr0, ne, 0.0, 3.0)
    p_fat = psr(sr, sr0, ne, 0.0, 9.0)
    check("T3 kurtosis penalty", p_fat < p_norm)

    # T4: negative skew penalty at formula level
    p_sym = psr(sr, sr0, ne, 0.0, 3.0)
    p_neg = psr(sr, sr0, ne, -1.0, 3.0)
    check("T4 skew penalty", p_neg < p_sym)

    # T5: n_eff ~ n/3 for AR(1) with rho=0.5
    rho = 0.5
    x = np.empty(60000)
    x[0] = 0.0
    eps = rng.normal(0, math.sqrt(1 - rho * rho), size=60000)
    for i in range(1, 60000):
        x[i] = rho * x[i - 1] + eps[i]
    ne5 = effective_n(x)
    ratio5 = ne5 / 60000
    check("T5 n_eff ~ n/3 (AR1 .5)", abs(ratio5 - 1.0 / 3.0) < 0.10)

    # T6: high N kills a small SR (exact SR = 0.05, sd = 1, n = 5000:
    # SR0(N=4) ~ 0.010 -> z ~ +2.8 -> DSR ~ 0.997; SR0(N=10k) ~ 0.053 -> z ~ -0.2)
    x6 = rng.normal(0.0, 1.0, size=5000)
    r6 = (x6 - x6.mean()) / x6.std(ddof=1) + 0.05
    d4 = deflated_sharpe(r6, n_trials=4)
    d10k = deflated_sharpe(r6, n_trials=10000)
    check("T6 deflation kills small SR", d4["dsr"] > 0.9 and d10k["dsr"] < 0.6)

    # T7: grid count matches the sensitivity grid
    check("T7 grid count = 105", count_grid() == 105)

    # T8: E[max SR] ~ sqrt(2 ln N) * sqrt(V) for large N
    vals = [sr0_expected_max(1.0, nt) / math.sqrt(2 * math.log(nt)) for nt in (1e4, 1e6, 1e8)]
    check("T8 E[maxSR] ~ sqrt(2 ln N)", all(abs(v - 1.0) < 0.20 for v in vals))

    # T9: end-to-end - strong gain DSR high; zero-effect gain deflated below PSR
    nm = 20000
    base = rng.normal(0, 1.0, size=nm)
    strong = base + rng.normal(0.05, 1.0, size=nm)          # real edge
    zero = base + rng.normal(0.0, 0.002, size=nm)           # noise-only edge
    d_strong = deflated_sharpe(strong, n_trials=105)
    d_zero = deflated_sharpe(zero, n_trials=105)
    check("T9a strong gain DSR > 0.95", d_strong["dsr"] > 0.95)
    check("T9b zero-effect deflated", d_zero["dsr"] < d_zero["psr"])

    print(f"\n  => {9 - len(failures)}/9 self-tests PASS")
    if failures:
        print(f"  FAILED: {failures}")
        sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PSR/DSR validation (Bailey & Lopez de Prado 2014)")
    ap.add_argument("--input", default=None, help=".npz (from --save-pnl) or single-series .npy/.csv/.txt")
    ap.add_argument("--label", default=None)
    ap.add_argument("--n-trials", type=int, default=105, help="number of configurations explored")
    ap.add_argument("--drop-zeros", action="store_true",
                    help="drop zero-PnL minutes before computing stats")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        _self_test()
    elif args.input:
        report_series(args.input, args.n_trials, args.label)
    else:
        print("nothing to do: pass --input or --self-test")
        sys.exit(2)
