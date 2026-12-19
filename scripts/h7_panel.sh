#!/bin/bash
done_n=$(ls results/h7_strategy_*_20*.csv 2>/dev/null | wc -l)
sum_n=$( [ -f results/h7_summary.csv ] && tail -n +2 results/h7_summary.csv | wc -l || echo 0 )
runs=$(ps -C python3 -o cmd= | grep -c h7_backtest || true)
ing=$(grep -h "\[DONE\]" logs/ingest_wave_*.log 2>/dev/null | wc -l)
ingf=$(grep -h "\[FAIL\]" logs/ingest_wave_*.log 2>/dev/null | wc -l)
ingr=$(ps -eo cmd= | grep -c "ingest_job\|data_loader\|toxicity_features\|build_v2" || true)
echo "H7: done=$done_n summary=$sum_n running=$runs | ingest: done=$ing running=$ingr fail=$ingf"
