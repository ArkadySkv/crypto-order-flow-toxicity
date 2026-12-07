#!/usr/bin/env bash
# waits for trades-2024-02, then kills the book-2024-02 chain
while [ ! -f data/raw/DOGEUSDT_trades_2024-02.parquet ]; do sleep 20; done
sleep 5
pkill -f "rebuild_daily.*bookTicker.*2024-02" && echo "[killed book-2024-02 python]"
pkill -f "dl_month.sh DOGEUSDT bookTicker 2024-02" && echo "[killed book-2024-02 lane]"
echo "[chain stopped: trades-2024-02 complete]"
