#!/usr/bin/env bash
# Monthly backfill pipeline. Usage:
#   bash scripts/dl_monthly.sh verify            # HEAD-check all URLs, print codes
#   bash scripts/dl_monthly.sh do DOGEUSDT      # download only DOGE files
#   bash scripts/dl_monthly.sh do SOLUSDT       # download only SOL files
set -u
R="$HOME/Documents/crypto-order-flow-toxicity"
RAW="$R/data/raw"; LOG="$R/logs/dl_monthly_run.log"
mkdir -p "$RAW" "$R/logs"; cd "$RAW"
URLS="$R/scripts/monthly_bookTicker_urls.txt"
mode="${1:-verify}"; sym="${2:-}"; fails=0

while IFS= read -r u; do
  case "$u" in https*) ;; *) continue ;; esac
  [ -n "$sym" ] && [[ "$u" != *"/$sym/"* ]] && continue
  b="$(basename "$u")"
  if [ "$mode" = verify ]; then
    code=$(curl -s -o /dev/null -w '%{http_code}' -I --max-time 20 "$u")
    echo "$code  $b"; [ "$code" = 200 ] || fails=$((fails+1))
  else
    echo "[get ] $b  $(date +%H:%M:%S)"
    if wget -c --tries=3 --timeout=60 "$u"; then
      wget -c --tries=2 --timeout=30 "$u.CHECKSUM" || true
      if [ -f "$b.CHECKSUM" ] && sha256sum -c "$b.CHECKSUM" >/dev/null 2>&1; then
        echo "[ ok ] $b (sha256 OK)"
      elif [ -f "$b.CHECKSUM" ]; then
        echo "[FAIL] $b (sha256 MISMATCH)"; fails=$((fails+1)); continue
      else
        echo "[ ok ] $b (no checksum published)"
      fi
    else
      echo "[FAIL] $b"; fails=$((fails+1))
    fi
  fi
done < "$URLS"

echo "[done] mode=$mode sym=${sym:-ALL} fails=$fails"
exit $(( fails > 0 ))
