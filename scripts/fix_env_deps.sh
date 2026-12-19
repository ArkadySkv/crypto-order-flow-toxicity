#!/bin/bash
# fix_env_deps.sh — fix the environment: NumPy 2.x + ABI-pereustanovka
# steka pod pyarrow 26.0.1 (probe-first, fail-fast, idempotent).
set -euo pipefail

LOG=~/Documents/crypto-order-flow-toxicity/logs/fix_env_deps.log
log() { echo "[ENV-FIX] $*" | tee -a "$LOG"; }
fail() { log "FATAL: $*"; exit 1; }
mkdir -p logs

# ---- gate 0: virtual environment
[ -n "${VIRTUAL_ENV:-}" ] || fail "run inside the virtualenv (source ~/Documents/virtenv/bin/activate)"
log "python: $(command -v python3)"

# ---- ETAP A: probe — current versions (printed before any change)
log "== ETAP A: tekuschie version =="
python3 - <<'PY' | tee -a "$LOG" || true
import importlib
for m in ("numpy", "pandas", "pyarrow", "duckdb", "scipy",
          "sklearn", "lightgbm", "xgboost", "statsmodels"):
    try:
        mod = importlib.import_module(m)
        print(f"  {m:12s} {getattr(mod, '__version__', '???')}")
    except Exception as e:
        print(f"  {m:12s} IMPORT-FAIL: {type(e).__name__}: {e}")
PY

# ---- ETAP B: numpy >= 2.0 (requirements.txt requirement)
log "== ETAP B: upgrade numpy =="
python3 -m pip install --upgrade "numpy>=2.0,<3" | tee -a "$LOG"

# ---- ETAP C: ABI-sensitive reinstall (wheels only)
#      bez kompilyatsii iz ishodnikov --only-binary)
log "== ETAP C: ABI-sensitive reinstall (wheels only)
python3 -m pip install --upgrade --only-binary=:all: \
    pandas scipy pyarrow scikit-learn lightgbm xgboost \
    statsmodels matplotlib seaborn | tee -a "$LOG"

# ---- gate: numpy must not be downgraded by the resolver
NV=$(python3 -c "import numpy; print(numpy.__version__.split('.')[:2])" | tr -d "[] '\"" | tr ',' '.')
case "$NV" in
  2.*|3.*) log "numpy posle step C: $NV — OK" ;;
  *) fail "resolver downgraded numpy to $NV — force-reinstall numpy needed; aborted" ;;
esac

# ---- ETAP D: pip check — dependency consistency
log "== ETAP D: pip check =="
python3 -m pip check | tee -a "$LOG" || fail "pip check found conflicts — sm. vyvod vyshe"

# ---- ETAP E: smoke-test rovno togo, chto needed finish_doge_book.py
log "== ETAP E: smoke-test parquet-steka =="
python3 - <<'PY'
import sys, tempfile, os
import numpy as np, pandas as pd, pyarrow.parquet as pq, duckdb

df = pd.DataFrame({"ts": np.array([1711929600000, 1711929601000], dtype="int64"),
                   "v": np.array([1.0, 2.0], dtype="float64")})
tmp = os.path.join(tempfile.mkdtemp(), "smoke.parquet")
df.to_parquet(tmp)
assert pq.read_schema(tmp).names == ["ts", "v"], "pyarrow roundtrip failed"
got = duckdb.execute(f"SELECT count(*), max(ts) FROM read_parquet('{tmp}')").fetchone()
assert got == (2, 1711929601000), f"duckdb read failed: {got}"
print("  [SMOKE] numpy/pandas/pyarrow/duckdb: OK roundtrip + duckdb query")
print(f"  [SMOKE] versions: numpy={np.__version__} pandas={pd.__version__} "
      f"pyarrow={pq.__version__} duckdb={duckdb.__version__}")
PY
log "== ENV FIX COMPLETE — Restart: python3 scripts/finish_doge_book.py =="

# ---- ETAP F: record(s) v decisions log (canon)
cat >> ~/Documents/crypto-order-flow-toxicity/DECISIONSLOG.txt <<'TXT'

{N}. [ENV BROKEN ROOT-CAUSED: pyarrow
     26.0.1 needs numpy>=2.0, virtenv had
     1.26.4 (requirements updated, env not).
     Fix: numpy>=2.0,<3 + ABI reinstall of
     pandas/scipy/sklearn/lightgbm/xgboost/
     statsmodels (--only-binary, no source
     builds). Gates: pip check + parquet
     roundtrip smoke (pandas->pyarrow->
     duckdb). File: scripts/fix_env_deps.sh,
     log: logs/fix_env_deps.log]
TXT
echo "[ENV-FIX] decisions entry appended — entry numbering: next sequential DECISIONSLOG number"
