#!/usr/bin/env python3
import sys
import numpy as np
import pandas as pd
import pywt

sys.path.insert(0, "src")
import h7_config as C
from data_paths import load_bars

def theta_series(sym, mon, level="1m"):
    bars = load_bars(sym, mon)
    if len(bars) < 1000:
        raise ValueError(f"bars podozritelno korotkie dlya {sym} {mon}: {len(bars)} "
                         f"(<1000) — eto bag dannyh, a ne parametrov; zapustite diag_bars")
    r = np.log(bars.close).diff().fillna(0.0).to_numpy()
    L = int(C.P["swt_levels"])
    per = 2 ** L
    pad = (per - len(r) % per) % per
    if pad:
        r = np.concatenate([np.zeros(pad, dtype=r.dtype), r])
    sw = pywt.swt(r, C.P["wavelet"], level=L)  # [(cA_L,cD_L), ..., (cA_1,cD_1)]
    z_win = int(C.P["z_win"])
    w = pywt.Wavelet(C.P["wavelet"])           # db4: dec_len=8
    zs = []
    for j in C.P["j_agg"]:
        d = pd.Series(sw[L - int(j)][1])
        shift = (w.dec_len // 2) * (2 ** (int(j) - 1))
        d = d.shift(shift)
        m = d.rolling(z_win).mean().shift(1)
        sd = d.rolling(z_win).std(ddof=0).shift(1)
        zs.append((d - m) / sd.replace(0, np.nan))
    theta = pd.concat(zs, axis=1).mean(axis=1).iloc[pad:]
    theta.index = bars.index
    return theta
