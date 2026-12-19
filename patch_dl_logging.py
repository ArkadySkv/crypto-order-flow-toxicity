#!/usr/bin/env python3
"""Patch download() logging in src/data_loader.py (fail-safe).

Adds two loud log lines:
  1. WARNING when the server ignores the Range header (status 200
     with pos > 0) — progress was silently lost before.
  2. A per-attempt failure line before the retry sleep — retries
     were invisible before.

Design: exact-string anchors, no regex (lesson of patch-script v1:
missing DOTALL aborted the whole morning). Each anchor must occur
EXACTLY once or the script aborts without writing. Idempotent:
skips if already patched. Original file backed up; py_compile check
after writing; on any failure the original is restored.
"""
import py_compile
import shutil
import sys
from pathlib import Path

SRC = Path("src/data_loader.py")
BAK = Path("src/data_loader.py.bak-patch-dllog")

# Anchor 1: the 200-branch of download() (16-space indent, body 20).
A1 = (
    "                if resp.status == 200:\n"
    "                    tmp.unlink(missing_ok=True)\n"
)
P1 = (
    "                if resp.status == 200:\n"
    "                    if pos:  # server ignored our Range header\n"
    "                        print(f\"    WARNING: {Path(dest).name}: server \"\n"
    "                              f\"ignored Range, lost {pos:,} bytes \"\n"
    "                              f\"(restart from 0, attempt {attempt})\")\n"
    "                    tmp.unlink(missing_ok=True)\n"
)

# Anchor 2: the retry-sleep tail (8-space indent).
A2 = (
    "        if attempt < max_attempts:\n"
    "            time.sleep(min(5 * attempt, 30))\n"
)
P2 = (
    "        print(f\"    attempt {attempt} failed: \"\n"
    "              f\"{type(last_err).__name__}: {last_err}\")\n"
) + A2

MARKER = "server ignored our Range header"


def count_once(text: str, anchor: str, label: str) -> int:
    n = text.count(anchor)
    if n != 1:
        sys.exit(
            f"FATAL: anchor {label} occurs {n}x (expected exactly 1) "
            f"— file NOT modified. Inspect download() manually."
        )
    return n


def main() -> None:
    text = SRC.read_text(encoding="utf-8")

    if MARKER in text:
        print("Already patched — nothing to do.")
        return

    count_once(text, A1, "A1 (200-branch)")
    count_once(text, A2, "A2 (retry tail)")

    shutil.copy2(SRC, BAK)
    patched = text.replace(A1, P1).replace(A2, P2)

    # Post-write sanity: markers present, file length grew plausibly.
    for m in (P1, P2):
        if patched.count(m) != 1:
            sys.exit("FATAL: patched block missing/duplicated — restoring.")
    SRC.write_text(patched, encoding="utf-8")

    try:
        py_compile.compile(str(SRC), doraise=True)
    except Exception as e:
        shutil.copy2(BAK, SRC)
        sys.exit(f"FATAL: patched file does not compile: {e} — restored.")

    print(f"OK: patched {SRC} (backup: {BAK}); "
          f"+{len(patched) - len(text)} bytes; py_compile passed.")
    print("NOTE: the RUNNING downloader keeps the old code in memory; "
          "the patch takes effect on its NEXT launch.")


if __name__ == "__main__":
    main()
