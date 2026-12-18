#!/usr/bin/env python3
# src/h7_signal.py — theta-ряд H7: SWT-детали лог-доходностей 1m-баров,
# стандартизация скользящим окном, агрегация по масштабам j.
# Детерминирован: вход = кеш баров (data_paths), параметры = h7_config.
import sys
import numpy as np
import pandas as pd
import pywt

sys.path.insert(0, "src")
import h7_config as C
from data_paths import load_bars

def theta_series(sym, mon, level="1m"):
    """pd.Series theta (индекс = ts баров). Знак: >0 — давление вверх;
    направление сделки решает direction_map, калибровка знака — на in-sample."""
    bars = load_bars(sym, mon)
    if len(bars) < 1000:
        raise ValueError(f"bars подозрительно короткие для {sym} {mon}: {len(bars)} "
                         f"(<1000) — это баг данных, а не параметров; запустите diag_bars")
    r = np.log(bars.close).diff().fillna(0.0).to_numpy()
    L = int(C.P["swt_levels"])
    per = 2 ** L
    pad = (per - len(r) % per) % per          # 0..per-1 нулей слева до кратности 2^L
    if pad:
        r = np.concatenate([np.zeros(pad, dtype=r.dtype), r])
    sw = pywt.swt(r, C.P["wavelet"], level=L)  # [(cA_L,cD_L), ..., (cA_1,cD_1)]
    z_win = int(C.P["z_win"])
    w = pywt.Wavelet(C.P["wavelet"])           # db4: dec_len=8
    zs = []
    for j in C.P["j_agg"]:
        d = pd.Series(sw[L - int(j)][1])
        shift = (w.dec_len // 2) * (2 ** (int(j) - 1))  # отсечка будущей полуподдержки
        d = d.shift(shift)                     # theta[t] не видит будущее (F1)
        m = d.rolling(z_win).mean().shift(1)   # стандартизация строго по прошлому
        sd = d.rolling(z_win).std(ddof=0).shift(1)
        zs.append((d - m) / sd.replace(0, np.nan))
    theta = pd.concat(zs, axis=1).mean(axis=1).iloc[pad:]   # срезаем тёплую зону pad
    theta.index = bars.index
    return theta
