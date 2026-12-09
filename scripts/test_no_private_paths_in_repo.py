#!/usr/bin/env python3
"""Check tracked text files for private path markers."""
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
MARKERS = ('/Users/', '~/ops', 'kerr-ops', 'launch/ORG')

# Match whole lines. Escape marker prefixes here so only the definitions and
# fixtures themselves contain the literal markers.
ALLOWED_LINES = {
    "scripts/check_no_internal_notes.py": {
        '    b"\x7e/ops", b"\x2fUsers/matthewkerr", b"\x6berr-ops", b"\x6caunch/ORG", b"HANDOFF", b"the CEO chat",',
        r'    r"\b(?:launch|ops)/|~/|' '\x2fUsers/' r'|\b(?:SITE-BLUEPRINT|MATTHEW-SAID)\b|"',
    },
    "scripts/test_check_no_internal_notes.py": {
        '            "launch/plan", "ops/review", "~/draft", "\x2fUsers/someone", "HANDOFF",',
    },
    "scripts/test_no_private_paths_in_repo.py": {f"MARKERS = {MARKERS!r}"},
}


def main():
    tracked = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "-z"])
    failures = 0
    unreadable = 0
    for raw_path in tracked.split(b"\0")[:-1]:
        path = os.fsdecode(raw_path)
        file = ROOT / path
        try:
            if file.is_symlink():
                source = os.readlink(file)
            else:
                source = file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        except OSError:
            unreadable += 1
            continue
        if "\0" in source:
            continue

        allowed = ALLOWED_LINES.get(path, ())
        for number, line in enumerate(source.split("\n"), 1):
            if line not in allowed and any(marker in line for marker in MARKERS):
                print(f"{path}:{number}")
                failures += 1
    skipped = f", {unreadable} unreadable files skipped" if unreadable else ""
    print(f"Private path check: {failures} matching lines{skipped}")
    return int(failures > 0)


if __name__ == "__main__":
    sys.exit(main())
