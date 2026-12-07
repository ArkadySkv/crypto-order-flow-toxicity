#!/usr/bin/env python3
"""run_doge_pilot v2 (2026-12-04, decisions 166):
books/verify -> v1 -> v2 -> v2a per month -> walk-forward fold.
Idempotent skip-gates; loud abort on first gap. v1 invoked via CLI
(--months YYYY-MM) — module-constant override does NOT bind for v1
(argparse contract), that was the 165 failure."""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
PROCESSED = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"
SYMBOL, MONTHS = "DOGEUSDT", ["2023-10", "2023-10", "2023-11", "2023-12", "2024-01"]

def require(path, what):
    if not path.exists():
        raise SystemExit(f"[GATE-FAIL] {what}: {path} missing")
    print(f"  [GATE-OK] {what}")

def sh(cmd):
    print(f"  $ {' '.join(map(str, cmd))}")
    r = subprocess.run(list(map(str, cmd)), cwd=ROOT)
    if r.returncode != 0:
        raise SystemExit(f"[STEP-FAIL] rc={r.returncode}")

def stage_books(m):
    p = RAW / f"{SYMBOL}_book_{m}.parquet"
    if p.exists(): print(f"  [SKIP] book {m}"); return
    raise SystemExit(f"[GATE-FAIL] book {m}: not on disk, run rebuild_daily first")

def stage_v1(m):
    p = PROCESSED / f"{SYMBOL}_toxicity_features_{m}.parquet"
    if p.exists(): print(f"  [SKIP] v1 {m}"); return
    sh([sys.executable, "src/toxicity_features.py", SYMBOL, "--months", m])
    require(p, f"v1 {m}")

def stage_v2(m):
    p = PROCESSED / f"{SYMBOL}_toxicity_features_v2_{m}.parquet"
    if p.exists(): print(f"  [SKIP] v2 {m}"); return
    sys.argv = ["toxicity_features_v2.py", SYMBOL]
    import toxicity_features_v2 as t2
    t2.MONTHS = [m]; t2.main()          # v2 держит месяц константой (grep: line 37)
    require(p, f"v2 {m}")

def stage_v2a(m):
    import build_v2a
    build_v2a.build(SYMBOL, m)
    require(PROCESSED / f"{SYMBOL}_toxicity_features_v2a_{m}.parquet", f"v2a {m}")

if __name__ == "__main__":
    for m in MONTHS:
        print(f"=== {m} ===")
        stage_books(m); stage_v1(m); stage_v2(m); stage_v2a(m)
    print("=== walk-forward fold ===")
    sh([sys.executable, "src/walk_forward.py", SYMBOL,
        "--months", "2024-01", "--sample", 500_000, "--tag", "doge_pilot"])
