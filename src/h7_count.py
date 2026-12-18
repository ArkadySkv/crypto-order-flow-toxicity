#!/usr/bin/env python3
# src/h7_count.py — ОДИН прогон на полном наборе. Гейт: конфиг без TODO.
import sys
import numpy as np, pandas as pd
sys.path.insert(0, "src")
import h7_config as C

bad = [k for k, v in C.P.items() if v == "TODO"]
if bad:
    print(f"REFUSED: registration not frozen: {','.join(bad)}"); sys.exit(2)

S = pd.read_csv("results/h7_summary.csv")
syms = ["ETHUSDT", "SOLUSDT", "DOGEUSDT"]
months, y, m = [], 2024, 4
while (y, m) <= (2026, 11):
    months.append(f"{y}-{m:02d}"); m += 1
    if m == 13: y, m = y + 1, 1
have = {(r.symbol, r.month) for r in S.itertuples()}
missing = [(s, mo) for s in syms for mo in months if (s, mo) not in have]
print(f"=== H7 base: {len(have)}/{len(months)*3} runs ===")
if missing:
    print("MISSING (rule: FATAL-months excluded per pre-registered rule):")
    for s, mo in missing: print(f"  {s} {mo}")

T = S.dropna(subset=["expectancy_R"])
T = T[T["month"].isin(months) & T["symbol"].isin(syms)]  # пул = зарегистрированная база
R_all = T.expectancy_R  # месячные агрегаты — вердикт по пулу ниже
tot_trades = int(T.trades.sum())
mean_R, sd_R = float(T.expectancy_R.mean()), float(T.expectancy_R.std(ddof=1))
sharpe_m = mean_R / sd_R if sd_R > 0 else float("nan")
wr = float((T.expectancy_R > 0).mean())
cost_bp = 2*float(C.P["taker_fee_bp"]) + 2*float(C.P["slippage_budget_bp"])
stop_bp = 100.0  # консервативно: floor 1% как минимальный стоп
p_star = 0.5 + (cost_bp/stop_bp)/2
min_sharpe = float(C.P["verdict_min_sharpe"]); margin = float(C.P["verdict_margin_pp"])/100

print(f"pooled expectancy_R/month: {mean_R:.4f}  sharpe_m: {sharpe_m:.3f}")
print(f"winrate_months: {wr:.3f}  p*(floor-stop): {p_star:.3f}  trades_total: {tot_trades}")
ok = (mean_R > 0) and (sharpe_m >= min_sharpe) and (tot_trades >= int(C.P["verdict_min_trades"])) \
     and (wr >= p_star + margin)
verdict = "SUPPORTED" if ok else "NOT SUPPORTED"
print(f"=== H7 verdict: {verdict} ===")
with open(f"results/h7_verdict_{pd.Timestamp.now().strftime('%Y%m%d')}.txt", "w") as f:
    f.write(f"base {len(have)}/{len(months)*3}; missing {missing}\n"
            f"mean_R={mean_R:.4f} sharpe_m={sharpe_m:.3f} wr={wr:.3f} p*={p_star:.3f} "
            f"trades={tot_trades}\nverdict={verdict}\n")
