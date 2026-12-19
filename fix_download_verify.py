#!/usr/bin/env python3
"""fix_download_verify.py — patch src/data_loader.py (2026-12-03, hotfix 4).

Root cause of the recurring corruption class (truncated May monthly zip,
broken June daily zips, half-month May daily rebuild): download() wrote
the response straight to the destination with no integrity check, so a
connection drop or rate-limit truncation produced silently corrupt
archives.

Fix: stream to a .part file, verify Content-Length when reported, retry
with backoff, atomically move into place only on success.

Idempotent. Aborts without writing if the function anchor is ambiguous.
Creates a timestamped backup.
"""

import ast
import re
import shutil
import sys
import time
from pathlib import Path

SRC = Path("src/data_loader.py")

NEW_DOWNLOAD = '''def download(url, dest):
    """Verified streaming download.

    The previous implementation wrote the response straight to the
    destination with no integrity check: a connection drop or rate-limit
    truncation produced silently corrupt archives — the root cause of
    'broken zip' days and half-month gaps. Now: download to a .part
    file, verify Content-Length when the server reports it, retry with
    backoff, and atomically move into place only on success."""
    import urllib.request
    last_err = None
    for attempt in range(1, 4):
        tmp = Path(str(dest) + ".part")
        try:
            with urllib.request.urlopen(url, timeout=180) as resp:
                expected = resp.headers.get("Content-Length")
                with open(tmp, "wb") as f:
                    shutil.copyfileobj(resp, f, length=1 << 20)
            size = tmp.stat().st_size
            if expected is not None and size != int(expected):
                raise IOError(f"truncated download: {size} of {int(expected)} bytes")
            os.replace(tmp, dest)
            return
        except Exception as e:
            last_err = e
            tmp.unlink(missing_ok=True)
            if attempt < 3:
                time.sleep(10 * attempt)
    raise last_err
'''


def main():
    if not SRC.exists():
        sys.exit(f"ABORT: {SRC} not found (run from the project root).")
    text = SRC.read_text(encoding="utf-8")

    if "Verified streaming download" in text:
        print("Hotfix already applied — nothing to do.")
        return

    pat = re.compile(r"(?m)^def download\(.*?(?=^def |\Z)")
    matches = pat.findall(text)
    if len(matches) != 1:
        sys.exit(f"ABORT: download() matched {len(matches)} times (need exactly 1). "
                 "No changes written.")
    print("  [OK] download() located -> replacing with verified version")
    text = pat.sub(NEW_DOWNLOAD, text, count=1)

    for mod in ("os", "time"):
        if not re.search(rf"^import {mod}\b", text, flags=re.M):
            text = f"import {mod}\n" + text
            print(f"  [OK] added missing import: {mod}")

    try:
        ast.parse(text)
    except SyntaxError as e:
        sys.exit(f"ABORT: patched file does not parse ({e}). No changes written.")

    backup = SRC.with_suffix(f".py.bak-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.copy2(SRC, backup)
    SRC.write_text(text, encoding="utf-8")
    print(f"\nDone. Patched {SRC}, backup at {backup}")


if __name__ == "__main__":
    main()

