#!/usr/bin/env bash
# usage: dl_month.sh <symbol> <dataType> <month> <out.parquet>
set -eu
python3 -c "import sys; sys.path.insert(0,'src'); from data_loader import rebuild_daily; rebuild_daily(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4])" "$1" "$2" "$3" "$4"
echo "[done] $1 $2 $3"
