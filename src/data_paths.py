# src/data_paths.py — резолвер v2a-фич, объём-прокси, агрегация тиков в 1m-бары (с кешем)
import os, glob
import numpy as np
import pandas as pd

FEATURE_PATTERN = "data/processed/{sym}_toxicity_features_v2a_{mon}.parquet"
BAR_CACHE       = "data/bars1m/{sym}_{mon}_1m.parquet"

def resolve_features(sym, mon):
    path = FEATURE_PATTERN.format(sym=sym, mon=mon)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"нет v2a-фич: {path} — месяц требует инжеста/сборки фич до H7-прогона")
    return path

def _read_features(sym, mon, columns=None):
    return pd.read_parquet(resolve_features(sym, mon), columns=columns)

def month_volume(sym, mon):
    df = _read_features(sym, mon, columns=["quantity"])
    return float(df["quantity"].sum())

def load_bars(sym, mon):
    """1m-бары с кешем. Датасет — тики; агрегируем один раз, далее читаем кеш."""
    cache = BAR_CACHE.format(sym=sym, mon=mon)
    if os.path.exists(cache):
        return pd.read_parquet(cache).set_index("ts")
    df = _read_features(sym, mon, columns=["transact_time", "price", "quantity"])
    if df.empty:
        raise ValueError(f"пустой файл фич: {sym} {mon}")
    df["ts"] = pd.to_datetime(df["transact_time"], unit="ms").dt.floor("1min")
    g = df.groupby("ts")
    bars = pd.DataFrame({
        "open":   g["price"].first(),
        "high":   g["price"].max(),
        "low":    g["price"].min(),
        "close":  g["price"].last(),
        "volume": g["quantity"].sum(),
        "nticks": g["price"].size(),
    })
    # «дырявые» минуты с малым числом тиков оставляем как есть — ATR и так отбракует NaN-период
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    bars.reset_index().to_parquet(cache, index=False)
    return bars.set_index("time_stamp")

def load_barfile(sym, mon):
    return load_bars(sym, mon)

