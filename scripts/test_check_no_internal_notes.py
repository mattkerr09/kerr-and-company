#!/usr/bin/env python3
"""Test the published text check without changing the site."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CHECK = Path("scripts/check_no_internal_notes.py")


def run_check(root):
    return subprocess.run(
        [sys.executable, "-I", str(root / CHECK)], capture_output=True, text=True,
    )


class CheckNoInternalNotesTest(unittest.TestCase):
    def test_marker_in_public_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            for path in (CHECK, Path("scripts/stage_public.py"), Path("index.html")):
                shutil.copy2(ROOT / path, root / path)
            (root / "_markproof.html").write_bytes(b"<!-- HANDOFF -->\n")
            with (root / "index.html").open("ab") as page:
                page.write(b"\n<!-- handoff -->\n")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "--", "index.html", "_markproof.html"], cwd=root, check=True)

            clean = run_check(root)
            self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)

            page = root / "index.html"
            line = page.read_bytes().count(b"\n") + 1
            with page.open("ab") as source:
                source.write(b"<!-- HANDOFF -->\n<!-- ops/search/example.json -->\n")
            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual(result.stdout.splitlines(), [f"index.html:{line}", f"index.html:{line + 1}"])

    def test_real_site(self):
        result = run_check(ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
