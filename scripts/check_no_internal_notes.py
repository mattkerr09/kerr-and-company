#!/usr/bin/env python3
"""Check published text files for private references."""
import os
from pathlib import Path
import runpy
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
MARKERS = (
    b"~/ops", b"/Users/matthewkerr", b"kerr-ops", b"launch/ORG", b"HANDOFF", b"the CEO chat",
    b"ops/bin/", b"ops/search/", b"ops/lead-agent", b"ops/facts", b"ops/launch/", b"ops/qa/", b"ops/codex/",
)
TEXT_EXT = {".html", ".txt", ".xml", ".json", ".js", ".mjs", ".css", ".webmanifest", ".svg", ".csv"}


def main():
    # Use the same path filter as the staging step in .github/workflows/pages.yml.
    public = runpy.run_path(str(ROOT / "scripts" / "stage_public.py"))["public"]
    files = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"])
    found = False
    for raw_path in files.split(b"\0"):
        path = os.fsdecode(raw_path)
        file = Path(path)
        if not public(path) or (file.suffix.lower() not in TEXT_EXT and file.name != "CNAME"):
            continue
        with (ROOT / file).open("rb") as source:
            for number, line in enumerate(source, 1):
                if any(marker in line for marker in MARKERS):
                    print(f"{path}:{number}")
                    found = True
    return int(found)


if __name__ == "__main__":
    sys.exit(main())
