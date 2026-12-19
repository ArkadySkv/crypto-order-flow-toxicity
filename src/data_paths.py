import os
import pandas as pd

FEATURE_PATTERN = "data/processed/{sym}_toxicity_features_v2a_{mon}.parquet"
BAR_CACHE       = "data/bars1m/{sym}_{mon}_1m.parquet"

def resolve_features(sym, mon):
    path = FEATURE_PATTERN.format(sym=sym, mon=mon)
    if not os.path.exists(path):
        raise FileNotFoundError(f"net v2a-feature(s): {path} — month(s) trebuet inzhesta do H7-progona")
    return path

def _read_features(sym, mon, columns=None):
    return pd.read_parquet(resolve_features(sym, mon), columns=columns)

def month_volume(sym, mon):
    return float(_read_features(sym, mon, columns=["quantity"])["quantity"].sum())

def load_bars(sym, mon):
    cache = BAR_CACHE.format(sym=sym, mon=mon)
    if os.path.exists(cache):
        return pd.read_parquet(cache).set_index("ts")
    df = _read_features(sym, mon, columns=["transact_time", "price", "quantity"])
    if df.empty:
        raise ValueError(f"pustoy file(s) feature(s): {sym} {mon}")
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
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    bars = bars.reset_index()
    bars.to_parquet(cache, index=False)
    return bars.set_index("ts")

def load_barfile(sym, mon):
    return load_bars(sym, mon)
