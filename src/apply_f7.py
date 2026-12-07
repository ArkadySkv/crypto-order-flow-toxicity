#!/usr/bin/env python3
"""F7 (2026-12-03): 4xx is permanent — one attempt, loud log, no retry/sleep.
Idempotent anchored patch to src/data_loader.py, one execution session.
Run:  python3 scripts/apply_f7.py
Verify (script prints these commands): py_compile + grep."""
import re, shutil, sys
from pathlib import Path

SRC   = Path("src/data_loader.py")
MARK  = "4xx: no retry"                      # idempotency marker
BAK   = SRC.with_suffix(".py.bak-f7")

text = SRC.read_text(encoding="utf-8")

if MARK in text:                              # already patched
    print("ALREADY PATCHED — nothing to do")
    sys.exit(0)

# --- import guard: HTTPError must be importable from what the module uses ---
if not re.search(r"^from urllib\.error import .*HTTPError", text, re.M) \
   and "HTTPError" not in re.sub(r"urllib", "", text):
    pass  # used below via final check
if "HTTPError" not in text:
    print("ABORT: module never references HTTPError — patch impossible blind")
    sys.exit(1)

# --- anchor: the daily-skip print inside rebuild_daily ---
anchor = 'print(f"    daily {stem} unavailable ({e}); skipped")'
if text.count(anchor) != 1:
    print(f"ABORT: anchor count = {text.count(anchor)} (expected 1) — manual review needed")
    sys.exit(1)

idx = text.index(anchor)
m = re.search(r"( *)(except Exception as e:\n)$", text[:idx])
if not m:
    print("ABORT: no 'except Exception as e:' directly above the anchor")
    sys.exit(1)

indent = m.group(1)
inner  = indent + "    "
old_block = m.group(2) + anchor
new_block = (
    f"{indent}except HTTPError as e:\n"
    f"{inner}if 400 <= e.code < 500:  # F7 (2026-12-03): 4xx = permanent, {MARK}\n"
    f"{inner}    print(f\"    daily {{stem}} unavailable ({{e}}); skipped\")\n"
    f"{inner}    continue\n"
    f"{inner}raise  # 5xx/network: retry as before\n"
    f"{indent}except Exception as e:\n"
    f"{inner}{anchor}"
)

patched = text.replace(old_block, new_block, 1)
if patched == text:
    print("ABORT: replacement produced no change"); sys.exit(1)

shutil.copy2(SRC, BAK)                        # one backup per session
SRC.write_text(patched, encoding="utf-8")

print(f"PATCHED  (backup: {BAK})")
print("VERIFY:")
print("  python3 -m py_compile src/data_loader.py && echo COMPILE_OK")
print(f"  grep -n '{MARK}' src/data_loader.py")

