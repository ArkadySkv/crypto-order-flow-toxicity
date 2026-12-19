#!/bin/bash
cd ~/Documents/crypto-order-flow-toxicity
echo "[$(date '+%F %T')] runner started: book rebuild 2023-05 + 2024-04" >> logs/today_pull.log
python3 src/data_loader.py DOGEUSDT --months 2023-05,2024-04 >> logs/today_pull.log 2>&1
echo "[$(date '+%F %T')] runner exited, code $?" >> logs/today_pull.log
