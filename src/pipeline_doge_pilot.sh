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
exec > >(tee -a "$LOG") 2>&1   # L4: ves vyvod - v log, tikhikh smertey net

log(){ echo "[$(date +%H:%M:%S)] $*"; }
mkdir -p "$RAW" logs

# ---------- [0/6] collect-once gate (L13) ----------
if [ -f "$MARK" ]; then
    log "[SKIP-VERIFIED] $SYMBOL $MONTH uzhe proveren cheksummoy — sbor ne povtoryaem (L13)."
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
            log "[L5-WARNING] server otdal 200 vmesto 206 — Range proignorirovan, restart s nulya, poteryano $size_before bayt. Fakt v kanon."
        else
            log "[OK] HTTP 200, polnyy fayl."
        fi ;;
    206) log "[OK] HTTP 206 — resume chestnyy, dolito $((size_after - size_before)) bayt." ;;
    404)
        log "[FACT] $SYMBOL $MONTH otsutstvuet u istochnika — kanon-fakt, NE retraim (L11)."
        rm -f "$PART"; exit 0 ;;
    429)
        log "[429] reyt-limit — backoff 60s, odin povtor (L11)."
        sleep 60
        set +e; code=$(curl -sL -C - -o "$PART" -w '%{http_code}' "$URL"); set -e
        [ "$code" = "200" ] || [ "$code" = "206" ] || { log "[FAIL] povtornyy $code — otlozhit"; exit 1; } ;;
    *)
        log "[FAIL] HTTP $code (rc=$rc) — vremennyy sboy, perezapustit pozzhe (L11: 5xx = ogranichennyy retray)."
        exit 1 ;;
esac

# ---------- [2/6] checksum gate (L6): fayl ≠ pravilnyy fayl ----------
log "[GATE] cheksumma protiv istochnika (L6)..."
curl -sL "${URL}.CHECKSUM" -o "$ZIP.CHECKSUM"
expected=$(awk '{print tolower($1)}' "$ZIP.CHECKSUM")
actual=$(sha256sum "$PART" | awk '{print tolower($1)}')
if [ "$expected" != "$actual" ]; then
    log "[FAIL] MD5 ne soshyolsya ($actual != $expected) — .part udalyon, zapusk povtorit zagruzku."
    rm -f "$PART"; exit 1
fi
mv "$PART" "$ZIP"
touch "$MARK"
log "[OK] cheksumma soshlas — raw-tir prinyal fayl kak neizmenyaemyy (zapis 82)."

# ---------- [3/6] unzip ----------
log "[UNZIP] raspakovka v $RAW"
unzip -o "$ZIP" -d "$RAW"
CSVFILE=$(ls "$RAW"/${SYMBOL}-aggTrades-${MONTH}*.csv | head -n1)

# ---------- [4/6] schema/dtype preflight (L14, dry-run 200k) ----------
log "[PREFLIGHT] skhema i dtypes DO lyubykh operatsiy (L14)..."
python3 - "$CSVFILE" <<'EOF'
import sys, pandas as pd
path = sys.argv[1]
probe = pd.read_csv(path, nrows=1, header=None)
has_header = not pd.to_numeric(probe.iloc[0, 0], errors="coerce").notna().all()
expected = ["agg_trade_id","price","quantity","first_trade_id","last_trade_id",
            "transact_time","is_buyer_maker"]
df = pd.read_csv(path, nrows=200000, header=0 if has_header else None)
if has_header:
    assert list(df.columns) == expected, f"skhema smestilas: {list(df.columns)}"
    df.columns = expected
else:
    assert df.shape[1] == len(expected), f"kolonok {df.shape[1]}, ozhidaetsya {len(expected)}"
    df.columns = expected
# dtypes BEFORE any math (L14): errors='raise' — tikhoe privedenie zapreshcheno
for c in ["price","quantity","transact_time"]:
    df[c] = pd.to_numeric(df[c], errors="raise")
assert (df["price"] > 0).all(),    "price <= 0"
assert (df["quantity"] > 0).all(), "quantity <= 0"
assert df["transact_time"].is_monotonic_increasing, "transact_time ne monotonen"
assert df["is_buyer_maker"].isin([True, False, "true", "false"]).all(), "flag storony: musor"
assert df.notna().all().all(), "NaN v syrykh kolonkakh"
print(f"[PREFLIGHT OK] {path}: {len(expected)} kolonok, dtypes chislovye, diapazony, monotonnost, bez NaN (200k dry-run)")
EOF

# ---------- [5/6] row count vs month (L7: chto geyt vidit) ----------
rows_total=$(wc -l < "$CSVFILE")
log "[INFO] strok v fayle: $rows_total — fakt v kanon; plotnost po dnyam etot geyt NE vidit (L7), test posle derivatsii."

# ---------- [6/6] serialization gate (#39) ----------
if pgrep -f "walk_forward.py|toxicity_features|run_night.sh" > /dev/null; then
    log "[STOP] tyazhyolyy dzhob rabotaet — derivatsiyu DOGE-fich NE stroim (#39)."
    log "[QUEUE] posle osvobozhdeniya: python3 src/toxicity_features_v2.py DOGEUSDT ${MONTH} (zapusk povtornym vyzovom etogo skripta)"
    exit 0
fi
log "[GO] mashina svobodna — konversiya CSV -> parquet (DuckDB, vne RAM, zstd)"
RAWPARQUET="${CSVFILE%.csv}.parquet"
python3 src/convert_csv_duckdb.py "$CSVFILE" "$RAWPARQUET"
log "[NEXT] derivatsiya fich DOGE — sverte interfeys s run_v2_batch.py (src/)"

