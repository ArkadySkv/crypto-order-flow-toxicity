# src/h7_config.py — FROZEN 2026-12-18T07:59:24Z (trades-only amend).
P = dict(
    # --- сигнальный слой (h7_signal) ---
    wavelet            = "db4",
    swt_levels         = 6,
    j_agg              = (1, 2, 3),   # масштабы ~2-8 минут на 1m-барах
    z_win              = 1440,        # сутки на стандартизацию
    signal_window      = 15,          # баров сглаживания theta
    signal_threshold   = '0.6',      # калибруется на in-sample 2023-10..2024-03   # FROZEN source: H2 canon
    direction_map      = '+pos',  # AMENDED 2026-12-18: causal sign-calib (see log)      # "+pos" | "-pos"   # FROZEN: fade toxic aggressor flow (см. grep h7_backtest)
    # --- исполнение ---
    maker_entry        = True,
    maker_timeout_sec  = 60,
    taker_fee_bp       = 5.5,         # сверить свой тир Bybit
    maker_fee_bp       = 2.0,
    slippage_budget_bp = '1.0',   # FROZEN source: design default (user sign-off)
    # --- риск (скелет пользователя) ---
    risk_usd           = 10.0,
    rr                 = 1.0,
    atr_len_1h         = 60,
    stop_atr_mult      = 1.0,
    stop_floor_pct     = 0.010,
    same_bar_conflict  = "stop",
    # --- вердиктные пороги ---
    verdict_min_sharpe = 0.0,   # FROZEN source: #446 PASS rule
    verdict_min_trades = 40,
    verdict_margin_pp  = 3.0,
)
