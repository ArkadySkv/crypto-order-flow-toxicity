# H7 — strategy-level test (pre-registered BEFORE any 2024-04..2026-11 viewing)

STATUS: FROZEN 2026-12-18 — финальная спека. Один прогон на OOS; вердикт читается как записан.

## Frozen spec
- Сигнал: theta = среднее по j∈{1,2,3} стандартизованных SWT-деталей (db4, 6 уровней)
  лог-доходностей 1m-баров; детали каузально сдвинуты на (dec_len//2)·2^(j-1)
  (аменд 2026-12-18: устранение look-ahead центрированного SWT);
  стандартизация rolling(z_win=1440) со сдвигом на 1 бар (point-in-time);
  theta_s = rolling mean 15 баров. Порог входа: |theta_s| > 0.6.
- Направление: +pos — AMENDED 2026-12-18 после провала знака под каузальным theta
  (медианы k1/k5/k15 = 0.5105/0.5001/0.5018, запас PRIMARY = 0.0001 — монетка;
  направление регистрируется механически, сила эффекта не утверждается).
  theta_s > 0 -> long; theta_s < 0 -> short.
- Вход: maker-лимит по close прошлого бара; таймаут неисполненного ордера 60 сек = 1 бар 1m.
- Стоп: max(1.0%, 1.0 × ATR(1h, 60 баров)); RR 1:1; same-bar конфликт: стоп первым.
- Риск: $10 fixed; qty = 10 / (стоп в $).
- Издержки (как в движке): вход leg = maker 2.0bp + taker 5.5bp, выход = taker 5.5bp,
  slippage budget 1.0bp × обе стороны нотционала.
- Пропуск месяца: правило H6 — месяц выбывает, base уменьшается.

## Pass criterion (заморожен до прогона)
- mean_R > 0 (pooled месячных expectancy_R);
- sharpe_m >= 0.0;
- tot_trades >= 40;
- winrate_months >= p* + 3pp (p* ≈ 0.565 при фактических издержках, floor-стоп 1%).

## Base
- 2024-04..2026-11 × {ETHUSDT, SOLUSDT, DOGEUSDT} — ни один месяц не открывался.
- BTC вне вердиктного пула (мажор для фона; OOS-ячейки BTC в прогоне не запускаются).
- Никаких пост-хок исключений; один прогон; вердикт читается как записан.

## Engine provenance
- config sha16 = 88ec0261228266ba; движок: h7_signal (каузальный theta) +
  h7_backtest (аудит-патчи F1-F5 от 2026-12-18); ин-семпл калибровки: 2023-10..2024-03.

## Verdict (executed 2026-12-18, single registered pass)
- Base: 2024-04..2026-11 x {ETH,SOL,DOGE}, 96 cells, all 96 executed
  (summary rebuilt from cell CSVs, 112/112 consistency 0 mismatches).
- Pooled: mean_R=-0.1469  sharpe_m=-0.211  winrate_months=0.382
  p*=0.565  trades_total=281 (>=40 — count gate passed).
- Zero-trade months dropped per dropna (registered behavior).
- VERDICT: NOT SUPPORTED — failed on mean_R, sharpe_m, winrate gate.
- No post-hoc exceptions; rule not amended after outcome.
