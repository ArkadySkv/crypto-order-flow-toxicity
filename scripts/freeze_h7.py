#!/usr/bin/env python3
"""
freeze_h7.py — заполнить TODO в src/h7_config.py и поставить freeze-маркер.
Дисциплина: probe-first, fail-fast, human-in-the-loop для direction_map.

Запуск:
  python3 scripts/freeze_h7.py                        # dry: что будет заполнено + grep direction_map
  python3 scripts/freeze_h7.py --direction-map -pos   # выбрать mapping (после чтения grep-вывода)
  python3 scripts/freeze_h7.py --confirm --direction-map -pos   # заморозка + запись state
"""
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
        if i+1 >= len(sys.argv): fail("--direction-map требует значение +pos | -pos")
        dm = sys.argv[i+1]
if dm is not None and dm not in ("+pos", "-pos"):
    fail(f"direction_map='{dm}' вне допустимых (+pos | -pos)")

src = CFG.read_text()
lines = src.splitlines()

# ---- ЭТАП A: probe конфига — точные TODO-строки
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
    fail(f"не найдены TODO-строки для: {missing} — присылайте {CFG} целиком, правлю только по факту")

# ---- ЭТАП B: значения (каждое с provenance)
FILLS = {
    "signal_threshold":   "0.6",   # H2 canon econ-filter p>0.6, DSR 18/18 majors; = in-sample калибровка, как требует комментарий поля
    "slippage_budget_bp": "1.0",   # DESIGN DEFAULT — консервативно для trades-only; требует вашего знака
    "verdict_min_sharpe": "0.0",   # PASS iff bootstrap 95% CI daily Sharpe excludes 0 (pipeline #446)
}
print("[FREEZE] будет заполнено:")
for k in ("signal_threshold", "slippage_budget_bp", "verdict_min_sharpe"):
    print(f"  {k} = {FILLS[k]}")
print(f"  direction_map = {dm if dm else '<ТРЕБУЕТ ВЫБОРА — см. grep ниже>'}")

# ---- ЭТАП C: probe потребителя direction_map (НЕ угадываем — L2 flip history)
print("\n[FREEZE] grep 'direction_map' по коду (контекст ±2 строки):")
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
    print("  (совпадений нет — поле, возможно, читается динамически; тогда присылайте h7_backtest.py)")

# ---- ЭТАП D: применение (dry — только печать плана; confirm — правка)
if not confirm:
    print("\n[FREEZE] DRY-RUN. Изучите grep-вывод выше (смысл '+pos'/'-pos' в h7_backtest),")
    print("[FREEZE] затем: python3 scripts/freeze_h7.py --confirm --direction-map <+pos|-pos>")
    sys.exit(0)

if dm is None:
    fail("для --confirm обязателен --direction-map; см. grep-вывод выше")

# правка построчно, только найденные TODO-строки
def fill_line(i, key, value):
    lines[i] = re.sub(r"['\"]TODO['\"]", repr(value) if key != "verdict_min_sharpe" else value,
                      lines[i], count=1)
    lines[i] += f"   # FROZEN source: {'H2 canon' if key=='signal_threshold' else 'design default (user sign-off)' if key=='slippage_budget_bp' else '#446 PASS rule'}"

for k, i in found.items():
    if k == "direction_map":
        lines[i] = re.sub(r"['\"]TODO['\"]", repr(dm), lines[i], count=1)
        lines[i] += "   # FROZEN: fade toxic aggressor flow (см. grep h7_backtest)"
    else:
        fill_line(i, k, FILLS[k])

# шапка: DRAFT -> FROZEN (иначе freeze-gate навсегда блокирует запуск)
lines = [f"# src/h7_config.py — FROZEN {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} (trades-only amend)." if "DRAFT" in l else l for l in lines]

out = "\n".join(lines) + "\n"
CFG.write_text(out)
sha = hashlib.sha256(out.encode()).hexdigest()[:16]
STATE.write_text(json.dumps({
    "frozen": True, "config_sha256_16": sha,
    "values": {**FILLS, "direction_map": dm},
    "frozen_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
}, indent=2))
print(f"[FREEZE] ЗАМОРОЗКА: sha256[:16]={sha}, state={STATE}")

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
print("[FREEZE] запись в DECISIONSLOG добавлена — замените {N}")
