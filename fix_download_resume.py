#!/usr/bin/env python3
"""fix_download_resume.py — patch src/data_loader.py (2026-12-03, hotfix 5, FINAL).

Supersedes hotfix 4 entirely (safe to skip 4): replaces download()
wholesale, works over the original code too.

Evidence that motivated it:
  - the ~2.3 GB May-2023 monthly bookTicker zip kept getting truncated
    mid-download (best surviving attempt: 718 MB);
  - daily bookTicker for BTCUSDT exists only from 2023-05-16
    (days 01-15 return 404), so May can ONLY come from the monthly zip;
  - BTCUSDT-bookTicker-2023-05-16.zip: valid zip, right name, WRONG
    content (CSV 425 MB vs ~1 GB for a real day, internal mtime
    2023-06-19) — silently converted into a merge, caught only by the
    coverage gate.

Fix: resumable download (Range), Content-Length verification, MD5
verification against the server-side .CHECKSUM file, atomic rename.
"""

import ast
import re
import shutil
import sys
import time
from pathlib import Path

SRC = Path("src/data_loader.py")

NEW_DOWNLOAD = '''def download(url, dest, max_attempts=30):
    """Resumable, verified download.

    Streams to a .part file and resumes via the Range header after
    dropped connections (up to max_attempts with backoff). An existing
    destination file is adopted as the resume base. On success the file
    is verified: against Content-Length and — when the server publishes
    one — against the MD5 in <url>.CHECKSUM. Renamed into place only on
    success."""
    import hashlib
    import urllib.request
    from urllib.error import HTTPError

    print(f"    downloading {Path(dest).name} ...")
    dest = Path(dest)
    tmp = Path(str(dest) + ".part")
    if not tmp.exists() and dest.exists():
        dest.rename(tmp)  # adopt existing file as resume base
    last_err = None
    for attempt in range(1, max_attempts + 1):
        pos = tmp.stat().st_size if tmp.exists() else 0
        req = urllib.request.Request(url)
        if pos:
            req.add_header("Range", f"bytes={pos}-")
            print(f"    resuming {Path(dest).name} at {pos:,} bytes (attempt {attempt})")
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                cl = resp.headers.get("Content-Length")
                if resp.status == 200:
                    tmp.unlink(missing_ok=True)
                    pos, mode = 0, "wb"
                    expected = int(cl) if cl else None
                else:  # 206 Partial Content
                    mode = "ab"
                    expected = pos + int(cl) if cl else None
                with open(tmp, mode) as f:
                    shutil.copyfileobj(resp, f, length=1 << 20)
            size = tmp.stat().st_size
            if expected is not None and size != expected:
                raise IOError(f"truncated: {size} of {expected} bytes")
            try:
                with urllib.request.urlopen(url + ".CHECKSUM", timeout=60) as r:
                    md5_want = r.read().decode().split()[0].strip().lower()
            except Exception:
                print(f"    no .CHECKSUM for {dest.name}; size check only")
            else:
                h = hashlib.md5()
                with open(tmp, "rb") as f:
                    for chunk in iter(lambda: f.read(1 << 22), b""):
                        h.update(chunk)
                if h.hexdigest() != md5_want:
                    tmp.unlink(missing_ok=True)  # wrong content: start over
                    raise IOError(f"checksum mismatch: {h.hexdigest()} != {md5_want}")
                print(f"    checksum ok: {dest.name}")
            os.replace(tmp, dest)
            return
        except HTTPError as e:
            if e.code == 416 and tmp.exists():
                os.replace(tmp, dest)  # already complete
                return
            last_err = e
        except Exception as e:
            last_err = e
        if attempt < max_attempts:
            time.sleep(min(5 * attempt, 30))
    raise last_err
'''


def main():
    if not SRC.exists():
        sys.exit(f"ABORT: {SRC} not found (run from the project root).")
    text = SRC.read_text(encoding="utf-8")

    if "Resumable, verified download" in text:
        print("Hotfix already applied — nothing to do.")
        return

    # (?ms): DOTALL required — download() spans multiple lines, the (?m)
    # -only regex in the first draft matched 0 functions and aborted safely.
    pat = re.compile(r"(?ms)^def download\(.*?(?=^def |\Z)")
    matches = pat.findall(text)
    if len(matches) != 1:
        sys.exit(f"ABORT: download() matched {len(matches)} times (need exactly 1). "
                 "No changes written.")
    print("  [OK] download() located -> replacing with resumable+checksummed version")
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
