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
from datetime import datetime as _dt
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
    # DUCKDB AGG FIX #374: raw book files are ROW-GROUP-SHUFFLED (probe:
    # order_viol=2, last rg holds month-start timestamps) and 300-940M rows.
    # In-RAM sort would need ~17GB+dup => OOM. Instead: streaming GROUP BY
    # second with arg_max(ts) => per-second LAST update, memory O(#seconds).
    files = sorted(glob.glob(str(RAW / f"{symbol}_book_{month}.parquet")))
    if not files: fail(f"no raw bookTicker for {symbol} {month}")
    import duckdb
    con = duckdb.connect()
    con.execute("SET memory_limit='8GB'; SET threads=4")
    frames = []
    for f in files:
        cols = pq.read_schema(f).names
        tcol = next((c for c in cols if "transact" in c.lower()), None)
        bcol = next((c for c in cols if "bid" in c.lower() and "price" in c.lower()), None)
        acol = next((c for c in cols if "ask" in c.lower() and "price" in c.lower()), None)
        if not all((tcol, bcol, acol)):
            fail(f"book cols unresolved in {f}: t={tcol} b={bcol} a={acol}; have {cols}")
        typ = str(pq.read_schema(f).field(tcol).type)   # arrow type: 'timestamp[ms]' | 'int64'
        if typ.startswith("timestamp"):
            sec_expr, ts_expr = f'epoch_ms("{tcol}") // 1000', f'"{tcol}"'
        else:
            vmin, vmax = con.execute(
                f'SELECT min("{tcol}"), max("{tcol}") FROM read_parquet(\'{f}\')').fetchone()
            vmax = float(vmax)
            if 1.5e12 < vmax < 3e12:               # integer epoch-ms
                sec_expr, ts_expr = f'CAST("{tcol}" AS BIGINT) // 1000', f'CAST("{tcol}" AS BIGINT)'
            elif 1.5e9 < vmax < 3e9:               # integer epoch-seconds
                sec_expr, ts_expr = f'CAST("{tcol}" AS BIGINT)', f'CAST("{tcol}" AS BIGINT)'
            else:
                fail(f"ts unit unresolved in {f}: arrow type={typ} range={vmin}..{vmax}")
        q = (f"SELECT {sec_expr} AS sec, "
             f"arg_max({bcol}, {ts_expr}) AS b, arg_max({acol}, {ts_expr}) AS a "
             f"FROM read_parquet('{f}') GROUP BY sec")
        df = con.execute(q).df()
        print(f"[H5 {month}] aggregated {f}: {len(df):,} distinct seconds")
        frames.append(df)
        del df
    con.close()
    out = pd.concat(frames, ignore_index=True).sort_values("sec")
    del frames
    secs = out["sec"].to_numpy()
    t0, t1 = pd.Timestamp(int(secs[0]), unit="s"), pd.Timestamp(int(secs[-1]), unit="s")
    if not (2020 <= t0.year <= 2030 and 2020 <= t1.year <= 2030):
        fail(f"suspicious ts range {t0}..{t1} — check unit")
    if len(secs) < 2_000_000:
        fail(f"book coverage {len(secs):,}s << month (~2.5M s) — investigate (decisions #373-374)")
    idx = pd.date_range(t0, t1, freq="1s")
    print(f"[H5 {month}] coverage {len(secs)/len(idx):.1%} "
          f"({len(idx) - len(secs):,} gap-seconds filled by ffill)")
    df = out.set_index(pd.DatetimeIndex(pd.to_datetime(secs, unit="s")))[["b", "a"]] \
            .reindex(idx).ffill()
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
    # PYWT STRUCTURE FIX #377: trim_approx=False returns [(cA_j,cD_j),...] tuples
    # (len = level) -> flat indexing d[li] crashes at d[8]. trim_approx=True gives
    # flat [cA_max, cD_max, cD_(max-1), ..., cD_1]; detail j at maxlev - j + 1.
    maxlev = max(levels)
    Lmax = 2 ** maxlev
    pad = (-len(x)) % Lmax
    if pad: x = np.concatenate([x, np.zeros(pad)])   # swt needs len % 2^level == 0
    d = pywt.swt(x, WAV, level=maxlev, trim_approx=True, norm=True)
    assert len(d) == maxlev + 1, f"unexpected swt structure: len={len(d)}"
    n_eff = len(x) - pad
    return {j: d[maxlev - j + 1][:n_eff] for j in sorted(levels)}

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
                    if (b_ + 1) % 100 == 0:
                        print(f"[H5 {month} {lvl_name}/{variant} j={j}] perm {b_+1}/{N_PERM}", flush=True)
                    off = int(rng.integers(BLOCK, len(s1) - BLOCK))
                    w1p = np.roll(w1[j], off)
                    rp = xcorr(w1p[TRIM:-TRIM], w2[j][TRIM:-TRIM])
                    stats[b_] = np.abs(rp).max()
                pval = (1 + (stats >= abs(rho[k])).sum()) / (N_PERM + 1)
                rows.append([symbol, month, lvl_name, variant, j, th, rho[k], pval, np.nan])
    df = pd.DataFrame(rows, columns=["symbol","month","level","variant","j","theta_s","rho","p","q_holm"])
    mask = df["j"].isin(VERDICT) & (df["variant"] == "resid")
    # HOLM FIX #381: old loop walked ascending-ps REVERSED and assigned the
    # LARGEST multiplier to the LARGEST p (inverted step-down; q hit the 0.005
    # floor, FWER uncontrolled), and pooled 12 tests across levels — at perm
    # floor 1/200 pooled-12 Holm can never reach q<0.05 (12*0.005=0.06).
    # Registered wording: Holm across VERDICT SCALES (6) per aggregation level;
    # standard step-down: ascending p, multiplier (m - rank + 1), cumulative max.
    for lvl in AGG:
        sel = mask & (df["level"] == lvl)
        ps = df.loc[sel, "p"].to_numpy(); m = len(ps)
        order = np.argsort(ps)
        q = np.empty(m); run = 0.0
        for r, i2 in enumerate(order):
            run = max(run, ps[i2] * (m - r)); q[i2] = run
        df.loc[sel, "q_holm"] = q
    out = Path(f"results/h5_spectral_{symbol}_{month}_p{N_PERM}_{_dt.now():%Y%m%d_%H%M}.csv")
    df.to_csv(out, index=False)
    res = df[mask & (df["q_holm"] < 0.05) & (df["theta_s"] > 0)]
    # VERDICT COUNT FIX #380: registered criterion is per AGGREGATION LEVEL
    # (>=3/6 scales), not per CSV row; strict semantics: PASS requires >=3/6
    # on BOTH levels independently (counted per level, not pooled).
    per_lvl = {lvl: len(res[res["level"] == lvl]) for lvl in sorted(res["level"].unique())}
    print(f"[H5 {month}] stages: grid={len(grid)} tox1_nan={int(np.isnan(tox1.to_numpy()).sum())} resid_nan={int(np.isnan(resid).sum())}")
    for lvl in AGG:
        n = per_lvl.get(lvl, 0)
        print(f"[H5 {month}] verdict {lvl}: {n}/{len(VERDICT)} scales sig-positive -> "
              f"{'OK' if n >= 3 else 'BELOW'}")
    ok = all(per_lvl.get(lvl, 0) >= 3 for lvl in AGG)
    print(f"[H5 {month}] VERDICT {'PASS' if ok else 'FAIL'} (criterion: >=3/6 on both levels)")
    print(f"[SUCCESS] {out}")

if __name__ == "__main__":
    sym = sys.argv[1]
    months = sys.argv[2].split(",")
    if "--probe" in sys.argv: probe(sym, months[0])
    # PERM FLAG FIX #390: --perm was documented but never parsed — every run
    # (smoke, 10-month batch, the first "perm-999" attempt) silently used
    # N_PERM=199; the failed attempt reproduced batch verdicts byte-for-byte
    # (deterministic seeds) — proof of the no-op.
    if "--perm" in sys.argv:
        N_PERM = int(sys.argv[sys.argv.index("--perm") + 1])
        print(f"[H5] N_PERM = {N_PERM}")
    for m in months: run_month(sym, m)
