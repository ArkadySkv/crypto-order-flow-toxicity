# src/h7_config.py — FROZEN 2026-12-18T07:59:24Z (trades-only amend).
P = dict(
    wavelet            = "db4",
    swt_levels         = 6,
    j_agg              = (1, 2, 3),
    z_win              = 1440,
    signal_window      = 15,
    signal_threshold   = '0.6',
    direction_map      = '+pos',
    maker_entry        = True,
    maker_timeout_sec  = 60,
    taker_fee_bp       = 5.5,
    maker_fee_bp       = 2.0,
    slippage_budget_bp = '1.0',   # FROZEN source: design default (user sign-off)
    risk_usd           = 10.0,
    rr                 = 1.0,
    atr_len_1h         = 60,
    stop_atr_mult      = 1.0,
    stop_floor_pct     = 0.010,
    same_bar_conflict  = "stop",
    verdict_min_sharpe = 0.0,   # FROZEN source: #446 PASS rule
    verdict_min_trades = 40,
    verdict_margin_pp  = 3.0,
)
