#!/usr/bin/env python3
"""
h7_sign_calib.py v2 — in-sample sign calibration для direction_map (pre-freeze).
Fix v2: theta и close выравниваются по epoch-ms ts баров, а не по индексам
(v1 сравнивала эпоху с RangeIndex — пересечение всегда пустое, ноль ячеек).
Каждый SKIP получает причину. In-sample 2023-10..2024-03 только.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import numpy as np
import pandas as pd

import h7_signal

BARS = ROOT / "data" / "bars1m"
IN_SAMPLE = ["2023-10", "2023-11", "2023-12", "2024-01", "2024-02", "2024-03"]
SYMBOLS = ["ETHUSDT", "SOLUSDT", "DOGEUSDT", "BTCUSDT"]
HORIZONS = {"k1": 1, "k5": 5, "k15": 15}
CLOSE_CANDIDATES = ["close", "c", "price_close", "last_price", "close_price"]
TIME_CANDIDATES = ["ts", "transact_time", "open_time", "timestamp", "time", "t", "close_time"]

def fail(msg):
    print(f"[CALIB] FATAL: {msg}"); sys.exit(1)

def to_ms(idx):
    """Любой индекс -> epoch-ms int64. Масштаб детектим: <1e11 = секунды."""
    if isinstance(idx, pd.DatetimeIndex):
        return pd.Index(idx.asi8 // 1_000_000)
    arr = pd.Index(idx)
    if not np.issubdtype(arr.dtype, np.number):
        return pd.Index(pd.to_datetime(arr, utc=True).asi8 // 1_000_000)
    arr = arr.astype("int64")
    if len(arr) and arr.max() < 10**11:      # секунды -> мс
        arr = arr * 1000
    return pd.Index(arr)

def load_close(sym, mon):
    p = BARS / f"{sym}_{mon}_1m.parquet"
    if not p.exists():
        return None, f"нет файла {p.name}"
    df = pd.read_parquet(p)
    ccol = next((c for c in df.columns if c.lower() in CLOSE_CANDIDATES), None)
    if ccol is None:
        return None, f"нет close-колонки; columns={list(df.columns)[:8]}..."
    if isinstance(df.index, pd.DatetimeIndex):
        s = pd.Series(df[ccol].astype("float64").values, index=to_ms(df.index))
    else:
        tcol = next((c for c in df.columns if c.lower() in TIME_CANDIDATES), None)
        if tcol is None:
            return None, f"нет time-колонки; columns={list(df.columns)[:8]}..."
        s = pd.Series(df[ccol].astype("float64").values, index=to_ms(df[tcol]))
    return s.sort_index(), None

def main():
    print("[CALIB v3] выравнивание theta<->close по epoch-ms")
    rows, skip_hist, probed = [], {}, False
    for sym in SYMBOLS:
        for mon in IN_SAMPLE:
            try:
                th = h7_signal.theta_series(sym, mon, level="1m").dropna()
                th.index = to_ms(th.index)          # FIX v3: обе стороны в epoch-ms
            except Exception as e:
                skip_hist[f"theta:{type(e).__name__}"] = skip_hist.get(f"theta:{type(e).__name__}", 0) + 1
                continue
            close, why = load_close(sym, mon)
            if close is None:
                skip_hist[why.split(";")[0][:40]] = skip_hist.get(why.split(";")[0][:40], 0) + 1
                print(f"  [SKIP] {sym} {mon}: {why}")
                continue
            if not probed:   # одноразовый probe выравнивания — видно глазами
                print(f"  [PROBE] {sym} {mon}: theta[:3]={list(th.index[:3])} "
                      f"close[:3]={list(close.index[:3])}")
                probed = True
            th = th[th != 0]
            if len(th) < 1000:
                skip_hist["theta<1000"] = skip_hist.get("theta<1000", 0) + 1
                continue
            for kname, k in HORIZONS.items():
                fwd = close.shift(-k) - close
                idx = th.index.intersection(fwd.dropna().index)
                if len(idx) < 1000:
                    skip_hist[f"overlap<1000@{kname}"] = skip_hist.get(f"overlap<1000@{kname}", 0) + 1
                    continue
                s_t, s_r = np.sign(th.loc[idx].values), np.sign(fwd.loc[idx].values)
                rows.append((sym, mon, kname, len(idx), float((s_t == s_r).mean())))
            print(f"  {sym} {mon}: matched n={len(idx):,}")

    if not rows:
        print(f"\n[CALIB] skip-гистограмма: {skip_hist}")
        fail("ни одной ячейки — см. гистограмму причин выше")

    df = pd.DataFrame(rows, columns=["sym", "mon", "k", "n", "hit"])
    if skip_hist:
        print(f"\n[CALIB] skip-гистограмма: {skip_hist}")
    print("\n[CALIB] помесячные hit-rate:")
    print(df.pivot_table(index=["sym", "mon"], columns="k", values="hit").round(4).to_string())

    print("\n[CALIB] вердикты (медиана, правило >0.5):")
    chosen = {}
    for k in HORIZONS:
        med = float(df.loc[df["k"] == k, "hit"].median())
        chosen[k] = "+pos" if med > 0.5 else "-pos" if med < 0.5 else "TIE"
        print(f"  {k}: median={med:.4f} -> {chosen[k]}" + ("  (PRIMARY)" if k == "k5" else ""))
    rec = chosen["k5"]
    consistent = chosen["k1"] == rec == chosen["k15"]
    print(f"\n[CALIB] РЕКОМЕНДАЦИЯ: direction_map = '{rec}' "
          f"(sensitivity k1/k15: {chosen['k1']}/{chosen['k15']} — "
          f"{'согласовано' if consistent else 'РАСХОЖДЕНИЕ — решаете вы'})")
    if rec != "TIE":
        print(f"\n  python3 scripts/freeze_h7.py --confirm --direction-map {rec}"
              f"\n  git add src/h7_config.py scripts/h7_freeze_state.json scripts/freeze_h7.py scripts/h7_sign_calib.py"
              f"\n  git commit -m 'H7 registration freeze: trades-only amend, in-sample sign calibration'")

if __name__ == "__main__":
    main()
