#!/usr/bin/env python3
# src/h7_backtest.py — H7 engine. Детерминированный. Параметры — только из h7_config.
import sys, os
import numpy as np, pandas as pd

sys.path.insert(0, "src")
import h7_config as C
from data_paths import load_barfile

def die(msg):
    print(f"FATAL: {msg}"); sys.exit(2)

bad = [k for k, v in C.P.items() if v == "TODO"]
if bad:
    die(f"registration not frozen (h7_config): {','.join(bad)}")

SYM, MON = sys.argv[1], sys.argv[2]

try:
    from h7_signal import theta_series
except ImportError:
    die("h7_signal.theta_series недоступен — проверьте src/h7_signal.py")

df = load_barfile(SYM, MON)
for c in ["open", "high", "low", "close"]:
    if c not in df.columns:
        die(f"нет колонки {c}; columns={df.columns.tolist()}")

th = theta_series(SYM, MON, level="1m").reindex(df.index)
th_sig = th.rolling(int(C.P["signal_window"])).mean()

tr = np.maximum(df.high - df.low,
     np.maximum((df.high - df.close.shift()).abs(),
                (df.low  - df.close.shift()).abs()))
atr = tr.rolling(int(C.P["atr_len_1h"])).mean()

taker = float(C.P["taker_fee_bp"]) / 1e4
maker = float(C.P["maker_fee_bp"]) / 1e4
slip  = float(C.P["slippage_budget_bp"]) / 1e4
risk, rr = float(C.P["risk_usd"]), float(C.P["rr"])
thr, dmap = float(C.P["signal_threshold"]), C.P["direction_map"]
timeout = int(C.P["maker_timeout_sec"])
floor_pct, atr_mult = float(C.P["stop_floor_pct"]), float(C.P["stop_atr_mult"])

trades, n = [], len(df)
i = 1
while i < n:
    s, a = th_sig.iloc[i - 1], atr.iloc[i - 1]
    if np.isnan(s) or np.isnan(a) or abs(s) < thr:
        i += 1; continue
    long_side = (s > 0) if dmap == "+pos" else (s < 0)
    limit = df.close.iloc[i - 1]
    stop_dist = max(floor_pct * limit, atr_mult * a)
    qty = risk / stop_dist
    fill_k = None
    fill_bars = max(1, timeout // 60)          # 60s == 1 бар на 1m-сетке (F2)
    for k in range(i, min(i + fill_bars, n)):
        if (long_side and df.low.iloc[k] <= limit) or \
           (not long_side and df.high.iloc[k] >= limit):
            fill_k = k; break
    if fill_k is None:
        i += 1; continue
    entry = limit
    stop  = entry - stop_dist if long_side else entry + stop_dist
    take  = entry + rr * stop_dist if long_side else entry - rr * stop_dist
    exit_p = exit_k = result = None
    for k in range(fill_k, n):   # бар входа включительно: same-bar -> stop-first (F3)
        hit_stop = df.low.iloc[k] <= stop if long_side else df.high.iloc[k] >= stop
        hit_take = df.high.iloc[k] >= take if long_side else df.low.iloc[k] <= take
        if hit_stop:
            exit_p, exit_k, result = stop, k, "loss"; break
        if hit_take:
            exit_p, exit_k, result = take, k, "win"; break
    if exit_p is None:
        exit_p, exit_k, result = df.close.iloc[-1], n - 1, "eom"
    fees = (maker + taker) * qty * entry + taker * qty * exit_p
    slip_usd = slip * qty * (entry + exit_p)
    gross = qty * (exit_p - entry) * (1 if long_side else -1)
    trades.append(dict(symbol=SYM, month=MON, side="long" if long_side else "short",
        entry_ts=str(df.index[fill_k]), exit_ts=str(df.index[exit_k]),
        entry=entry, exit=exit_p, qty=qty, stop=stop, take=take, result=result,
        pnl_usd=gross - fees - slip_usd, pnl_R=(gross - fees - slip_usd) / risk,
        costs_usd=fees + slip_usd))
    i = exit_k + 1

T = pd.DataFrame(trades)
out = f"results/h7_strategy_{SYM}_{MON}.csv"
T.to_csv(out, index=False)

if len(T) == 0:
    s = dict(symbol=SYM, month=MON, trades=0, winrate=None, expectancy_R=None,
             sharpe_tr=None, max_dd_R=0.0, file=out)
    pd.DataFrame([s]).to_csv("results/h7_summary.csv", mode="a",
                             header=not os.path.exists("results/h7_summary.csv"), index=False)
    print(f"[H7 {SYM} {MON}] trades=0 (valid zero-trade month)")
    sys.exit(0)
R = T.pnl_R.values
s = dict(symbol=SYM, month=MON, trades=len(T),
         winrate=round(float((R > 0).mean()), 4) if len(R) else None,
         expectancy_R=round(float(R.mean()), 4) if len(R) else None,
         sharpe_tr=round(float(R.mean() / R.std(ddof=1)), 3) if len(R) > 1 else None,
         max_dd_R=round(float((np.cumsum(R) - np.minimum.accumulate(np.cumsum(R))).max()), 3) if len(R) else 0.0,
         file=out)
sf = "results/h7_summary.csv"
import fcntl
lockf = open(sf + ".lock", "w")
fcntl.flock(lockf, fcntl.LOCK_EX)   # сериализация RMW: не терять строки при P>1
try:
    if os.path.exists(sf) and os.path.getsize(sf) > 0:
        hist = pd.read_csv(sf)
        hist = hist[~((hist["symbol"] == SYM) & (hist["month"] == MON))]
        pd.concat([hist, pd.DataFrame([s])], ignore_index=True).to_csv(sf, index=False)
    else:
        pd.DataFrame([s]).to_csv(sf, index=False)
finally:
    fcntl.flock(lockf, fcntl.LOCK_UN)
print(f"[H7 {SYM} {MON}] trades={len(T)} winrate={s['winrate']} "
      f"E_R={s['expectancy_R']} sharpe={s['sharpe_tr']}")
