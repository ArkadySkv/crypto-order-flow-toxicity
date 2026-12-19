import numpy as np, pandas as pd, pyarrow.parquet as pq

P = "data/processed/BTCUSDT_toxicity_features_"
v2 = pq.read_table(P+"v2_2023-12.parquet",
      columns=["transact_time","book_mid","future_mid","is_buyer_maker"]).to_pandas()
ref = pq.read_table(P+"v2a_2023-12.parquet",
      columns=["adverse_sev_p90_1d","adverse_sev_p99_1d"]).to_pandas()

ts = pd.to_datetime(v2.transact_time, unit="ms")
print("pandas", pd.__version__, "| ts monotonic:", ts.is_monotonic_increasing)

# FIKS: .to_numpy() do konstruktora — pozitsionnye dannye, nikakogo reindex
adv = (((v2.future_mid - v2.book_mid) / v2.book_mid * 1e4).to_numpy()
       * np.where(v2.is_buyer_maker.to_numpy(), -1.0, 1.0))
s = pd.Series(adv, index=ts.to_numpy()).sort_index()
print(f"canary: s non-NaN share = {s.notna().mean():.4f}  (must be ~1.0)")
tsv = s.index.to_numpy()

t0, t1 = pd.Timestamp("2023-12-11"), pd.Timestamp("2023-12-18")
m = (tsv >= np.datetime64(t0)) & (tsv < np.datetime64(t1))
r90 = ref.adverse_sev_p90_1d.to_numpy()
r99 = ref.adverse_sev_p99_1d.to_numpy()
print(f"mask n={m.sum():,} | adv NaN in slice: {np.isnan(s.to_numpy()[m]).sum():,}")

def ev(name, a90, a99):
    a90 = np.asarray(a90, dtype="float64")[m]
    a99 = np.asarray(a99, dtype="float64")[m]
    rm90, rm99 = r90[m], r99[m]
    ok  = ~np.isnan(rm90) & ~np.isnan(a90)
    ok9 = ~np.isnan(rm99) & ~np.isnan(a99)
    if ok.sum() < 1000 or ok9.sum() < 1000:
        print(f"{name:34s} SKIP (ok p90={ok.sum()} p99={ok9.sum()})"); return
    c90 = np.corrcoef(rm90[ok], a90[ok])[0,1]
    c99 = np.corrcoef(rm99[ok9], a99[ok9])[0,1]
    print(f"{name:34s} p90 corr={c90:.5f} medabs={np.nanmedian(np.abs(rm90-a90)):.4g} | p99 corr={c99:.5f}")

# 1) per-trade
ev("trade rolling1D shift1",
   s.rolling("1D").quantile(0.90).shift(1).values, s.rolling("1D").quantile(0.99).shift(1).values)
ev("trade rolling1D no-shift",
   s.rolling("1D").quantile(0.90).values, s.rolling("1D").quantile(0.99).values)

# 2) posekundnaya setka -> nazad na sdelki cherez searchsorted
for agg, nm in ((s.resample("1s").mean(), "per-sec MEAN"), (s.resample("1s").max(), "per-sec MAX")):
    q90 = agg.rolling("1D").quantile(0.90).shift(1); q99 = agg.rolling("1D").quantile(0.99).shift(1)
    pos = np.searchsorted(agg.index.values, tsv, side="right") - 1
    valid = pos >= 0; pos_c = np.clip(pos, 0, None)
    ev(nm + " shift1",
       np.where(valid, q90.values[pos_c], np.nan), np.where(valid, q99.values[pos_c], np.nan))

# 3) kalendarnyy predydushchiy den
d90 = s.resample("1D").quantile(0.90).shift(1); d99 = s.resample("1D").quantile(0.99).shift(1)
day = pd.Series(pd.DatetimeIndex(tsv).floor("D"))
ev("calendar-day prev", day.map(d90).values, day.map(d99).values)

# 4) bezznakovaya tyazhest
sa = s.abs()
ev("unsigned |adv| shift1",
   sa.rolling("1D").quantile(0.90).shift(1).values, sa.rolling("1D").quantile(0.99).shift(1).values)
