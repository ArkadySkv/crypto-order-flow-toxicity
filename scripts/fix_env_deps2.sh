#!/bin/bash
# fix_env_deps2.sh — finish the environment after the first pass:
# 1) pandas 3.x -> 2.x (pipeline canon, API compatibility)
# 2) nuscenes-devkit document the conflict as a known exception
# 3) pip check + smoke-test parquet-steka
set -euo pipefail

LOG=~/Documents/crypto-order-flow-toxicity/logs/fix_env_deps.log
log() { echo "[ENV-FIX-2] DECISIONSLOG entry appended ({N} = next sequential number)"
fail() { log "FATAL: $*"; exit 1; }

# ---- ETAP A: pandas rollback to 2.x (2.2.3+ = first release, ABI with numpy 2)
log "== ETAP A: pandas 3.x -> 2.x =="
python3 -m pip install "pandas>=2.2.3,<3" | tee -a "$LOG"

PV=$(python3 -c "import pandas; print(pandas.__version__)")
case "$PV" in
  2.*) log "pandas after rollback: $PV — OK" ;;
  *) fail "pandas ostalsya $PV — prervano, see the output above vyvod" ;;
esac

# ---- ETAP B: numpy in place?
NV=$(python3 -c "import numpy; print(numpy.__version__)")
log "numpy: $NV"
case "$NV" in
  2.*) log "numpy OK" ;;
  *) fail "numpy drifted to $NV — prervano" ;;
esac

# ---- ETAP C: pip check with a known exception
log "== ETAP C: pip check (nuscenes-devkit = izvestnoe isklyuchenie) =="
if python3 -m pip check > /tmp/pipcheck.txt 2>&1; then
  log "pip check: clean"
else
  # filter ONLY nuscenes-devkit; any other conflict = FATAL
  OTHERS=$(grep -v "nuscenes-devkit" /tmp/pipcheck.txt || true)
  log "pip check soobschit o nuscenes-devkit (requires numpy<2.0) —"
  log "isklyuchenie zadokumentirovano: paket ne vhodit v payplayn"
  log "proekta (nuScenes-reserch), k nemu obraschatsya ne budet."
  if [ -n "$OTHERS" ]; then
    fail "there are OTHER conflicts: $OTHERS"
  fi
fi

# ---- ETAP D: smoke-test parquet-steka (tot zhe Path, chto u finish_doge_book.py)
log "== ETAP D: smoke-test =="
python3 - <<'PY'
import tempfile, os
import numpy as np, pandas as pd, pyarrow.parquet as pq, pyarrow as pa, duckdb

df = pd.DataFrame({"ts": np.array([1711929600000, 1711929601000], dtype="int64"),
                   "v": np.array([1.0, 2.0], dtype="float64")})
tmp = os.path.join(tempfile.mkdtemp(), "smoke.parquet")
df.to_parquet(tmp)
assert pq.read_schema(tmp).names == ["ts", "v"], "pyarrow roundtrip failed"
got = duckdb.execute(f"SELECT count(*), max(ts) FROM read_parquet('{tmp}')").fetchone()
assert got == (2, 1711929601000), f"duckdb read failed: {got}"
print(f"  [SMOKE] OK | numpy={np.__version__} pandas={pd.__version__} "
      f"pyarrow={pa.__version__} duckdb={duckdb.__version__}")
PY

log "== ENV FIX 2 COMPLETE =="
echo "[ENV-FIX-2] DECISIONSLOG entry appended ({N} = next sequential number)"

# ---- ETAP E: punkt v decisions log
cat >> ~/Documents/crypto-order-flow-toxicity/DECISIONSLOG.txt <<'TXT'

{N}. [ENV FIX PART 2: pandas silently
     bumped to 3.1.2 by resolver -> rolled
     back to 2.x (>=2.2.3,<3; first ABI-
     compatible with numpy 2, zero API
     drift for canon pipeline). nuscenes-
     devkit numpy<2.0 conflict = documented
     exception, foreign to this pipeline;
     if nuScenes work resumes here ->
     separate venv, do not downgrade numpy.
     Gates: pip check (nuscenes-only
     tolerated) + parquet roundtrip smoke.
     File: scripts/fix_env_deps2.sh]
TXT
echo "[ENV-FIX-2] DECISIONSLOG entry appended ({N} = next sequential number)"
