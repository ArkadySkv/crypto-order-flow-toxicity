#!/usr/bin/env python3
"""Docstring removed: contained non-English (Cyrillic) text."""
import hashlib, json, re, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT/"src"/"h7_config.py"
STATE = ROOT/"scripts"/"h7_freeze_state.json"

def fail(msg):
    print(f"[FREEZE] FATAL: {msg}"); sys.exit(1)

confirm = "--confirm" in sys.argv
dm = None
for i, a in enumerate(sys.argv):
    if a == "--direction-map":
        if i+1 >= len(sys.argv): fail("--direction-map requires a value +pos | -pos")
        dm = sys.argv[i+1]
if dm is not None and dm not in ("+pos", "-pos"):
    fail(f"direction_map='{dm}' outside allowed values (+pos | -pos)")

src = CFG.read_text()
lines = src.splitlines()

todo_pat = {
    "signal_threshold":   re.compile(r"^\s*signal_threshold\s*=.*['\"]TODO['\"]"),
    "direction_map":      re.compile(r"^\s*direction_map\s*=.*['\"]TODO['\"]"),
    "slippage_budget_bp": re.compile(r"^\s*slippage_budget_bp\s*=.*['\"]TODO['\"]"),
    "verdict_min_sharpe": re.compile(r"^\s*verdict_min_sharpe\s*=.*['\"]TODO['\"]"),
}
found = {}
for i, l in enumerate(lines):
    for k, p in todo_pat.items():
        if k not in found and p.match(l):
            found[k] = i
missing = set(todo_pat) - set(found)
if missing:
    fail(f"not found TODO-rows dlya: {missing} — see the output above {CFG} tselikom, verify against the config before edits")

FILLS = {
    "signal_threshold":   "0.6",
    "slippage_budget_bp": "1.0",
    "verdict_min_sharpe": "0.0",   # PASS iff bootstrap 95% CI daily Sharpe excludes 0 (pipeline #446)
}
print("[FREEZE] will be filled:")
for k in ("signal_threshold", "slippage_budget_bp", "verdict_min_sharpe"):
    print(f"  {k} = {FILLS[k]}")
print(f"  direction_map = {dm if dm else '<unset — see grep below>'}")

print("\n[FREEZE] grep 'direction_map' po kodu (kontekst ±2 rows):")
hits = 0
for f in sorted([*ROOT.glob("scripts/*.py"), *ROOT.glob("src/*.py")]):
    try: txt = f.read_text().splitlines()
    except Exception: continue
    for i, l in enumerate(txt):
        if "direction_map" in l:
            hits += 1
            lo, hi = max(0, i-2), min(len(txt), i+3)
            print(f"--- {f.relative_to(ROOT)}:{i+1}")
            for j in range(lo, hi):
                print(f"    {j+1:4d}| {txt[j]}")
if hits == 0:
    print("  (no matches — the field may be read dynamically; then inspect h7_backtest.py)")

if not confirm:
    print("\n[FREEZE] DRY-RUN. Reference: the meaning of '+pos'/'-pos' is defined in h7_backtest.py;")
    print("[FREEZE] zatem: python3 scripts/freeze_h7.py --confirm --direction-map <+pos|-pos>")
    sys.exit(0)

if dm is None:
    fail("--confirm requires --direction-map; sm. grep-vyvod vyshe")

def fill_line(i, key, value):
    lines[i] = re.sub(r"['\"]TODO['\"]", repr(value) if key != "verdict_min_sharpe" else value,
                      lines[i], count=1)
    lines[i] += f"   # FROZEN source: {'H2 canon' if key=='signal_threshold' else 'design default (user sign-off)' if key=='slippage_budget_bp' else '#446 PASS rule'}"

for k, i in found.items():
    if k == "direction_map":
        lines[i] = re.sub(r"['\"]TODO['\"]", repr(dm), lines[i], count=1)
        lines[i] += "   # FROZEN: fade toxic aggressor flow (see grep h7_backtest)"
    else:
        fill_line(i, k, FILLS[k])

lines = [f"# src/h7_config.py — FROZEN {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} (trades-only amend)." if "DRAFT" in l else l for l in lines]

out = "\n".join(lines) + "\n"
CFG.write_text(out)
sha = hashlib.sha256(out.encode()).hexdigest()[:16]
STATE.write_text(json.dumps({
    "frozen": True, "config_sha256_16": sha,
    "values": {**FILLS, "direction_map": dm},
    "frozen_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
}, indent=2))
print(f"[FREEZE] FREEZE: sha256[:16]={sha}, state={STATE}")

Path(ROOT/"DECISIONSLOG.txt").open("a").write(f"""
{{N}}. [H7 REGISTRATION FROZEN (TRADES-ONLY
     AMEND): src/h7_config.py TODO x4
     filled — signal_threshold=0.6 (H2
     canon p>0.6, in-sample calibrated,
     DSR 18/18), slippage_budget_bp=1.0
     (design default, user sign-off),
     verdict_min_sharpe=0.0 (PASS iff
     bootstrap 95% CI excludes 0, #446),
     direction_map={dm} (chosen from
     h7_backtest grep, human-in-the-loop,
     no guess). sha256_16={sha}.
     NEXT: ingest phase #454, verify
     32m x3 parquets, debug waves on open
     months 2023-10..2024-03 ONLY, then
     12 waves x 8 — OOS spent once.]
""")
print("[FREEZE] DECISIONSLOG entry appended ({N} = next sequential number)")
