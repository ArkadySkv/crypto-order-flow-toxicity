# H7 — strategy-level test (pre-registered BEFORE any 2024-04..2026-11 viewing)

STATUS: FROZEN 2026-12-18 — final spec. One OOS pass; the verdict is read as written.

## Frozen spec
- Signal: theta = mean over j in {1,2,3} of the standardized SWT details (db4, 6 levels)
  of 1m-bar log returns; details causally shifted by (dec_len//2)*2^(j-1)
  (amendment 2026-12-18: removal of the centered-SWT look-ahead);
  standardization: rolling(z_win=1440) shifted by 1 bar (point-in-time);
  theta_s = 15-bar rolling mean. Entry threshold: |theta_s| > 0.6.
- Direction: +pos — AMENDED 2026-12-18 after the sign failed under the causal theta
  (medians k1/k5/k15 = 0.5105/0.5001/0.5018, PRIMARY margin = 0.0001 — a coin flip;
  direction is registered mechanically, no effect-strength claim).
  theta_s > 0 -> long; theta_s < 0 -> short.
- Entry: maker limit at the previous bar's close; unfilled-order timeout 60 s = 1 bar of 1m.
- Stop: max(1.0%, 1.0 x ATR(1h, 60 bars)); RR 1:1; same-bar conflict: stop first.
- Risk: $10 fixed; qty = 10 / (stop in $).
- Costs (as in the engine): entry leg = maker 2.0bp + taker 5.5bp, exit = taker 5.5bp,
  slippage budget 1.0bp x both sides of notional.
- Month skip: H6 rule — the month is dropped, base shrinks.

## Pass criterion (frozen before the run)
- mean_R > 0 (pooled monthly expectancy_R);
- sharpe_m >= 0.0;
- tot_trades >= 40;
- winrate_months >= p* + 3pp (p* ~= 0.565 at actual costs, floor stop 1%).

## Base
- 2024-04..2026-11 x {ETHUSDT, SOLUSDT, DOGEUSDT} — no month was opened before the run.
- BTC is outside the verdict pool (major, context only; BTC OOS cells are not run).
- No post-hoc exceptions; one pass; the verdict is read as written.

## Engine provenance
- config sha16 = 88ec0261228266ba; engine: h7_signal (causal theta) +
  h7_backtest (audit patches F1-F5 of 2026-12-18); in-sample calibration: 2023-10..2024-03.

## Verdict (executed 2026-12-18, single registered pass)
- Base: 2024-04..2026-11 x {ETH,SOL,DOGE}, 96 cells, all 96 executed
  (summary rebuilt from cell CSVs, 112/112 consistency 0 mismatches).
- Pooled: mean_R=-0.1469  sharpe_m=-0.211  winrate_months=0.382
  p*=0.565  trades_total=281 (>=40 — count gate passed).
- Zero-trade months dropped per dropna (registered behavior).
- VERDICT: NOT SUPPORTED — failed on mean_R, sharpe_m, winrate gate.
- No post-hoc exceptions; rule not amended after outcome.
