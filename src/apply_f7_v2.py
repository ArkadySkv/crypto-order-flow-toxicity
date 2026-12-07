#!/usr/bin/env python3
"""F7 v2 (2026-12-03): 4xx is permanent — raise immediately from
download()'s HTTPError handler (after the special-cased 416).
Idempotent anchored patch, one execution session.
Run:  python3 src/apply_f7_v2.py"""
import shutil, sys
from pathlib import Path

SRC   = Path("src/data_loader.py")
MARK  = "4xx is permanent"
BAK   = SRC.with_suffix(".py.bak-f7v2")

text = SRC.read_text(encoding="utf-8")
if MARK in text:
    print("ALREADY PATCHED — nothing to do"); sys.exit(0)

# Unique anchor: the end of the 416 special case + the fallthrough.
# "last_err = e" alone appears twice — the PAIR with 'return' is unique.
anchor = "                return\n            last_err = e"
if text.count(anchor) != 1:
    print(f"ABORT: anchor count = {text.count(anchor)} (expected 1)")
    sys.exit(1)

replacement = (
    "                return\n"
    "            if 400 <= e.code < 500:  # F7 (2026-12-03): "
    "4xx is permanent — raise, no retry\n"
    "                raise\n"
    "            last_err = e"
)

shutil.copy2(SRC, BAK)
SRC.write_text(text.replace(anchor, replacement, 1), encoding="utf-8")

print(f"PATCHED  (backup: {BAK})")
print("VERIFY:")
print("  python3 -m py_compile src/data_loader.py && echo COMPILE_OK")
print("  grep -n '4xx is permanent' src/data_loader.py")

