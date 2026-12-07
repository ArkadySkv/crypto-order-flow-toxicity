#!/usr/bin/env bash
# src/pipeline_doge_pilot.sh — DOGE pilot month (2024-01), project layout
# Discipline: L4 loud actions | L5 206-verify | L6 checksum gate |
# L11 status semantics | L13 collect-once | L14 dtype preflight | #39 serial
set -euo pipefail

SYMBOL=DOGEUSDT
MONTH=2024-01
RAW=data/raw/aggTrades/${SYMBOL}
URL="https://data.binance.vision/data/spot/monthly/aggTrades/${SYMBOL}/${SYMBOL}-aggTrades-${MONTH}.zip"
ZIP="$RAW/${SYMBOL}-aggTrades-${MONTH}.zip"
PART="$ZIP.part"
MARK="$ZIP.verified"
OUT="data/${SYMBOL}_toxicity_features_v2_${MONTH}.parquet"
LOG="logs/dl_doge_pilot.log"
exec > >(tee -a "$LOG") 2>&1   # L4: весь вывод - в лог, тихих смертей нет

log(){ echo "[$(date +%H:%M:%S)] $*"; }
mkdir -p "$RAW" logs

# ---------- [0/6] collect-once gate (L13) ----------
if [ -f "$MARK" ]; then
    log "[SKIP-VERIFIED] $SYMBOL $MONTH уже проверен чексуммой — сбор не повторяем (L13)."
    exit 0
fi

# ---------- [1/6] download with honest resume (L5, L11) ----------
size_before=0; [ -f "$PART" ] && size_before=$(stat -c%s "$PART")
set +e
code=$(curl -sL -C - -o "$PART" -w '%{http_code}' "$URL"); rc=$?
set -e
size_after=$(stat -c%s "$PART" 2>/dev/null || echo 0)

case "$code" in
    200)
        if [ "$size_before" -gt 0 ]; then
            log "[L5-WARNING] сервер отдал 200 вместо 206 — Range проигнорирован, рестарт с нуля, потеряно $size_before байт. Факт в канон."
        else
            log "[OK] HTTP 200, полный файл."
        fi ;;
    206) log "[OK] HTTP 206 — resume честный, долито $((size_after - size_before)) байт." ;;
    404)
        log "[FACT] $SYMBOL $MONTH отсутствует у источника — канон-факт, НЕ ретраим (L11)."
        rm -f "$PART"; exit 0 ;;
    429)
        log "[429] рейт-лимит — backoff 60с, один повтор (L11)."
        sleep 60
        set +e; code=$(curl -sL -C - -o "$PART" -w '%{http_code}' "$URL"); set -e
        [ "$code" = "200" ] || [ "$code" = "206" ] || { log "[FAIL] повторный $code — отложить"; exit 1; } ;;
    *)
        log "[FAIL] HTTP $code (rc=$rc) — временный сбой, перезапустить позже (L11: 5xx = ограниченный ретрай)."
        exit 1 ;;
esac

# ---------- [2/6] checksum gate (L6): файл ≠ правильный файл ----------
log "[GATE] чексумма против источника (L6)..."
curl -sL "${URL}.CHECKSUM" -o "$ZIP.CHECKSUM"
expected=$(awk '{print tolower($1)}' "$ZIP.CHECKSUM")
actual=$(sha256sum "$PART" | awk '{print tolower($1)}')
if [ "$expected" != "$actual" ]; then
    log "[FAIL] MD5 не сошёлся ($actual != $expected) — .part удалён, запуск повторит загрузку."
    rm -f "$PART"; exit 1
fi
mv "$PART" "$ZIP"
touch "$MARK"
log "[OK] чексумма сошлась — raw-тир принял файл как неизменяемый (запись 82)."

# ---------- [3/6] unzip ----------
log "[UNZIP] распаковка в $RAW"
unzip -o "$ZIP" -d "$RAW"
CSVFILE=$(ls "$RAW"/${SYMBOL}-aggTrades-${MONTH}*.csv | head -n1)

# ---------- [4/6] schema/dtype preflight (L14, dry-run 200k) ----------
log "[PREFLIGHT] схема и dtypes ДО любых операций (L14)..."
python3 - "$CSVFILE" <<'EOF'
import sys, pandas as pd
path = sys.argv[1]
probe = pd.read_csv(path, nrows=1, header=None)
has_header = not pd.to_numeric(probe.iloc[0, 0], errors="coerce").notna().all()
expected = ["agg_trade_id","price","quantity","first_trade_id","last_trade_id",
            "transact_time","is_buyer_maker"]
df = pd.read_csv(path, nrows=200000, header=0 if has_header else None)
if has_header:
    assert list(df.columns) == expected, f"схема сместилась: {list(df.columns)}"
    df.columns = expected
else:
    assert df.shape[1] == len(expected), f"колонок {df.shape[1]}, ожидается {len(expected)}"
    df.columns = expected
# dtypes BEFORE any math (L14): errors='raise' — тихое приведение запрещено
for c in ["price","quantity","transact_time"]:
    df[c] = pd.to_numeric(df[c], errors="raise")
assert (df["price"] > 0).all(),    "price <= 0"
assert (df["quantity"] > 0).all(), "quantity <= 0"
assert df["transact_time"].is_monotonic_increasing, "transact_time не монотонен"
assert df["is_buyer_maker"].isin([True, False, "true", "false"]).all(), "флаг стороны: мусор"
assert df.notna().all().all(), "NaN в сырых колонках"
print(f"[PREFLIGHT OK] {path}: {len(expected)} колонок, dtypes числовые, диапазоны, монотонность, без NaN (200k dry-run)")
EOF

# ---------- [5/6] row count vs month (L7: что гейт видит) ----------
rows_total=$(wc -l < "$CSVFILE")
log "[INFO] строк в файле: $rows_total — факт в канон; плотность по дням этот гейт НЕ видит (L7), тест после деривации."

# ---------- [6/6] serialization gate (#39) ----------
if pgrep -f "walk_forward.py|toxicity_features|run_night.sh" > /dev/null; then
    log "[STOP] тяжёлый джоб работает — деривацию DOGE-фич НЕ строим (#39)."
    log "[QUEUE] после освобождения: python3 src/toxicity_features_v2.py DOGEUSDT ${MONTH} (запуск повторным вызовом этого скрипта)"
    exit 0
fi
log "[GO] машина свободна — конверсия CSV -> parquet (DuckDB, вне RAM, zstd)"
RAWPARQUET="${CSVFILE%.csv}.parquet"
python3 src/convert_csv_duckdb.py "$CSVFILE" "$RAWPARQUET"
log "[NEXT] деривация фич DOGE — сверьте интерфейс с run_v2_batch.py (src/)"

