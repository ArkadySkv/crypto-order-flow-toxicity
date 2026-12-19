#!/bin/bash
d=$(grep -h "\[DONE\]" logs/raw_wave_*.log 2>/dev/null | wc -l)
f=$(grep -h "\[FAIL\]" logs/raw_wave_*.log 2>/dev/null | wc -l)
r=$(ps -eo cmd= | grep -c "data_loader" || true)
echo "RAW: done=$d running=$r fail=$f of 98"
