#!/usr/bin/env python3
"""h5_spectral (2026-12-07): H5 scale-localized lead-lag (H&K 2018 adaptation).
Frozen design (decisions #364, #367):
  wavelet LA(20) = pywt 'sym20', stationary (periodization) transform
  verdict scales j=1..6 (bands ~2..64 s); j=7..8 exploratory only
  lag grid +-300 s step 1 s; theta_hat_j = argmax |rho_j(theta)|
  null: circular-shift permutation (block 1800 s), max-over-grid stat,
        Holm across verdict scales  [OUR addition, not from H&K]
  controls: verdict on RESIDUAL variant only — toxicity projected on
        vol_100 + trade_rate_60s at the same frequency (#360)
  aggregation: 1m and 5m toxicity variants (A&B eq(5) rationale)
  registered PASS: >=3/6 verdict scales with Holm-significant POSITIVE
        theta in residual variant (positive theta = toxicity leads price)

Usage:
  python3 src/h5_spectral.py SYMBOL 2024-01 --probe
  python3 src/h5_spectral.py SYMBOL 2024-01,2024-02 [--perm 199]
"""
import sys, glob, zlib
import numpy as np, pandas as pd, pyarrow.parquet as pq
import pywt
from pathlib import Path

PROC, RAW = Path("data/processed"), Path("data/raw")
LAGS = np.arange(-300, 301)
VERDICT, EXPLOR = list(range(1, 7)), [7, 8]
WAV, MODE = "sym20", "periodization"       # LA(20)
BLOCK, TRIM, N_PERM = 1800, 4096, 199      # shift block; edge trim (samples)
AGG = {"1m": 60, "5m": 300}

def fail(m): print(f"[FATAL] {m}"); sys.exit(1)

def probe(symbol, month):
    p = PROC / f"{symbol}_toxicity_features_v2a_{month}.parquet"
    if not p.exists(): fail(f"missing {p}")
    print(f"[PROBE] v2a schema {p.name}:")
    for c in pq.read_schema(p).names: print("   ", c)
    files = sorted(glob.glob(str(RAW / f"{symbol}_book*{month}*"))) or \
            sorted(glob.glob(str(RAW / f"*{symbol}*book*{month}*")))
    print(f"[PROBE] raw book files ({len(files)}):", files[:3])
    if files:
        print(f"[PROBE] schema of {files[0]}:")
        for c in pq.read_schema(files[0]).names: print("   ", c)
    sys.exit(0)

def load_tox(symbol, month):
    p = PROC / f"{symbol}_toxicity_features_v2a_{month}.parquet"
    cols = pq.read_schema(p).names
    tcol = pick(cols, "transact_time")
    cand = [c for c in cols if c == "is_toxic"]     # probe 2026-12-07: exact name
    if len(cand) != 1: fail(f"is_toxic not found; cols={cols}")
    vol = pick(cols, "vol_100"); rate = pick(cols, "trade_rate_60s")
    df = pq.read_table(p, columns=[tcol, cand[0], vol, rate]).to_pandas()
    return df.rename(columns={cand[0]: "tox", vol: "vol", rate: "rate", tcol: "ts"})

def pick(cols, want):
    hit = [c for c in cols if c.lower() == want]
    if len(hit) != 1: fail(f"column '{want}' not found; have: {cols}")
    return hit[0]

def load_mid_1s(symbol, month):
    files = sorted(glob.glob(str(RAW / f"{symbol}_book_{month}.parquet")))
    if not files: fail(f"no raw bookTicker for {symbol} {month}")
    ts_all, b_all, a_all = [], [], []
    for f in files:
        cols = pq.read_schema(f).names
        tcol = next((c for c in cols if "transact" in c.lower()), None)
        bcol = next((c for c in cols if "bid" in c.lower() and "price" in c.lower()), None)
        acol = next((c for c in cols if "ask" in c.lower() and "price" in c.lower()), None)
        if not all((tcol, bcol, acol)):
            fail(f"book cols unresolved in {f}: t={tcol} b={bcol} a={acol}; have {cols}")
        tc, bc, ac = [], [], []
        for batch in pq.ParquetFile(f).iter_batches(batch_size=2_000_000, columns=[tcol, bcol, acol]):
            ts = batch.column(0).to_numpy()
            ts = ts.astype("datetime64[s]").astype("int64") if np.issubdtype(ts.dtype, np.datetime64) \
                 else ts.astype("int64") // 1000
            tc.append(ts)
            bc.append(batch.column(1).to_numpy().astype("float64"))
            ac.append(batch.column(2).to_numpy().astype("float64"))
        ts_all.append(np.concatenate(tc)); b_all.append(np.concatenate(bc)); a_all.append(np.concatenate(ac))
        del tc, bc, ac
        print(f"[H5 {month}] loaded {f}: {len(ts_all[-1]):,} rows")
    ts = np.concatenate(ts_all); b = np.concatenate(b_all); a = np.concatenate(a_all)
    del ts_all, b_all, a_all
    if not (1_600_000_000 < ts.min() < 2_000_000_000):
        fail(f"suspicious ts range {ts.min()}..{ts.max()} — check unit")
    order = np.argsort(ts, kind="stable")            # SORT FIX #373: file may be unsorted
    ts, b, a = ts[order], b[order], a[order]; del order
    starts = np.flatnonzero(np.concatenate(([True], ts[1:] != ts[:-1])))
    secs = ts[starts]
    last_idx = np.concatenate((starts[1:] - 1, [len(ts) - 1]))   # last update per second
    t0, t1 = pd.Timestamp(int(secs[0]), unit="s"), pd.Timestamp(int(secs[-1]), unit="s")
    print(f"[H5 {month}] distinct seconds: {len(secs):,} ({t0} .. {t1})")
    if len(secs) < 2_000_000:
        fail(f"book coverage {len(secs):,}s << month (~2.5M s) — file incomplete; "
             f"re-download or restrict H5 window (decisions #373)")
    idx = pd.date_range(t0, t1, freq="1s")
    gaps = len(idx) - len(secs)
    print(f"[H5 {month}] coverage {len(secs)/len(idx):.1%} ({gaps:,} gap-seconds filled by ffill)")
    df = pd.DataFrame({"b": b[last_idx], "a": a[last_idx]}, index=idx).ffill()
    mid = (df["b"] + df["a"]) / 2.0
    ret = np.diff(np.log(mid.to_numpy())) * 1e4        # bps
    return mid.index[1:], ret

def xcorr(a, b):
    """cross-corr over LAGS: rho(θ) = corr(a[t], b[t+θ]); θ>0 => a leads b."""
    n = len(a)
    if n < 4 * len(LAGS) + 2 * TRIM: fail(f"series too short: {n}")
    a = (a - a.mean()) / (a.std() + 1e-12)
    b = (b - b.mean()) / (b.std() + 1e-12)
    N = 1 << int(np.ceil(np.log2(2 * n)))
    fa, fb = np.fft.rfft(a, N), np.fft.rfft(b, N)
    c = np.fft.irfft(fa * np.conj(fb), N)
    vals = np.empty(len(LAGS))
    for i, th in enumerate(LAGS):
        k = th % N
        vals[i] = c[k] / (n - 2 * TRIM)
    return vals

def swt_details(x, levels):
    Lmax = 2 ** max(levels)
    pad = (-len(x)) % Lmax
    if pad: x = np.concatenate([x, np.zeros(pad)])   # swt needs len % 2^level == 0
    d = pywt.swt(x, WAV, level=max(levels), trim_approx=False, norm=True)
    # pywt returns [cA_L, cD_L, ..., cD_1]; detail j = band ~2^j s
    out = {}
    li = 1
    n_eff = len(x) - pad
    for j in sorted(levels, reverse=True):
        out[j] = d[li][:n_eff]; li += 2
    return {j: out[j] for j in sorted(levels)}

def run_month(symbol, month):
    tox = load_tox(symbol, month)
    tox["ts"] = pd.to_datetime(tox["ts"], unit="ms")
    times, ret = load_mid_1s(symbol, month)
    grid = pd.DatetimeIndex(times)
    tox1 = tox.set_index("ts")["tox"].resample("1s").mean().reindex(grid).ffill().bfill()   # share per second; bfill fills leading seconds before first trade
    ctl  = tox.set_index("ts")[["vol", "rate"]].resample("1s").mean().reindex(grid).ffill().bfill()
    X = np.column_stack([np.ones(len(ctl)), ctl["vol"].to_numpy(), ctl["rate"].to_numpy()])
    beta, *_ = np.linalg.lstsq(X, tox1.to_numpy(), rcond=None)
    resid = tox1.to_numpy() - X @ beta                 # residual variant (#360)
    rows = []
    for lvl_name, sec in AGG.items():
        for variant, series in (("raw", tox1.to_numpy()), ("resid", resid)):
            # ALIGN FIX #373: resample bins sit on day/minute boundaries; the old
            # offset reindex grid matched NO bin -> all-NaN -> FATAL (deterministic).
            coarse = pd.Series(series, index=grid).resample(
                f"{sec}s", label="left", closed="left").mean().ffill().bfill()
            if coarse.isna().any(): fail(f"{lvl_name}/{variant}: NaN in aggregated series")
            s1 = coarse.reindex(grid, method="ffill").to_numpy()   # step fn on 1s grid
            w1 = swt_details(s1 - s1.mean(), VERDICT + EXPLOR)
            w2 = swt_details(ret, VERDICT + EXPLOR)
            for j in VERDICT + EXPLOR:
                rho = xcorr(w1[j][TRIM:-TRIM], w2[j][TRIM:-TRIM])
                k = int(np.argmax(np.abs(rho))); th = int(LAGS[k])
                if j in EXPLOR or variant == "raw":
                    rows.append([symbol, month, lvl_name, variant, j, th, rho[k], np.nan, np.nan]); continue
                stats = np.empty(N_PERM)
                rng = np.random.default_rng(zlib.crc32(f"{symbol}{month}".encode()) + j)
                for b_ in range(N_PERM):
                    off = int(rng.integers(BLOCK, len(s1) - BLOCK))
                    w1p = np.roll(w1[j], off)
                    rp = xcorr(w1p[TRIM:-TRIM], w2[j][TRIM:-TRIM])
                    stats[b_] = np.abs(rp).max()
                pval = (1 + (stats >= abs(rho[k])).sum()) / (N_PERM + 1)
                rows.append([symbol, month, lvl_name, variant, j, th, rho[k], pval, np.nan])
    df = pd.DataFrame(rows, columns=["symbol","month","level","variant","j","theta_s","rho","p","q_holm"])
    mask = df["j"].isin(VERDICT) & (df["variant"] == "resid")
    ps = df.loc[mask, "p"].to_numpy()
    order = np.argsort(ps); m = len(ps)
    q = np.empty(m); prev = 0.0
    for r, idx_ in enumerate(order[::-1]):
        val = ps[idx_] * m / (m - r); prev = min(prev if r else 1.0, val); q[idx_] = prev
    df.loc[mask, "q_holm"] = q
    out = Path(f"results/h5_spectral_{symbol}.csv")
    df.to_csv(out, mode="a", header=not out.exists(), index=False)
    res = df[mask & (df["q_holm"] < 0.05) & (df["theta_s"] > 0)]
    print(f"[H5 {month}] stages: grid={len(grid)} tox1_nan={int(np.isnan(tox1.to_numpy()).sum())} resid_nan={int(np.isnan(resid).sum())}")
    print(f"[H5 {month}] verdict scales with significant positive theta (resid): "
          f"{len(res)}/{len(VERDICT)} -> {'PASS' if len(res) >= 3 else 'FAIL'}")
    print(f"[SUCCESS] {out}")

if __name__ == "__main__":
    sym = sys.argv[1]
    months = sys.argv[2].split(",")
    if "--probe" in sys.argv: probe(sym, months[0])
    for m in months: run_month(sym, m)
