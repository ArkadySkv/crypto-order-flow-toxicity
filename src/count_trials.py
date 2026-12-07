#!/usr/bin/env python3
"""Count distinct strategy configurations tried (DSR N) — bill of trials.

Counts: (a) WF artifacts = every (symbol, tag, reject_frac) ever evaluated,
        .legacy files counted separately (different feature version);
        (b) sensitivity grid via psr_dsr.count_grid() (=105);
        (c) MANUAL dead ends not present in artifacts — EDIT truthfully.
Fold evaluations within one config are measurements, not trials.
"""
import re
import sys
from pathlib import Path

import pandas as pd

PROCESSED = Path(__file__).resolve().parent.parent / "data" / "processed"
WF_RE = re.compile(
    r"^walk_forward_(?P<sym>[A-Z]+USDT?)(?:_(?P<tag>.+?))?\.csv(?P<legacy>\.legacy)?$"
)

# ---- (c) MANUAL: dead ends invisible to artifacts. EDIT from decisions log. ----
MANUAL = {
    "feature-builder iterations before v2 (v1 et al.)": 0,  # e.g. drafts you ran & discarded
    "sign-audit / convention variants peeked at": 0,
    "threshold/lag prototypes without saved CSV": 0,
}

def try_import_count_grid():
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from psr_dsr import count_grid
        return int(count_grid())
    except Exception:
        return 105  # documented fallback; keep in sync with psr_dsr.py

def main():
    families = {}
    for f in sorted(PROCESSED.glob("walk_forward_*.csv*")):
        m = WF_RE.match(f.name)
        if not m:
            continue
        sym = m["sym"]
        tag = m["tag"] or ""
        if m["legacy"]:
            tag = (tag + "+legacy" if tag else "legacy")
        df = pd.read_csv(f)
        fracs = sorted(df["reject_frac"].unique())
        fams = (sym, tag)
        families.setdefault(fams, []).extend(fracs)

    wf_total = 0
    print("=== WF artifact trials ===")
    for (sym, tag), fracs in sorted(families.items()):
        uniq = sorted(set(fracs))
        wf_total += len(uniq)
        print(f"  {sym:<10} tag='{tag:<14}' fracs={len(uniq)}  ({', '.join(map(str, uniq))})")
     

    sens = try_import_count_grid()
    manual_total = sum(MANUAL.values())

    print(f"\nWF configs (sym x tag x frac): {wf_total}")
    print(f"Sensitivity grid (count_grid): {sens}")
    print("Manual dead ends:")
    for k, v in MANUAL.items():
        print(f"  {k}: {v}")
    print(f"MANUAL total: {manual_total}")
    N = wf_total + sens + manual_total
    print(f"\n=> N (n-trials) = {N}")
    print(f'suggested: python3 src/psr_dsr.py --input <pnl.npz> --n-trials {N}')

if __name__ == "__main__":
    main()

