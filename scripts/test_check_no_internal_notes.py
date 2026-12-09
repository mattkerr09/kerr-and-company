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

    def test_markers_in_published_comments_and_text(self):
        markers = (
            "RULES 77", "CEO", "work order", "fix 42", 'Matthew: "Move this."',
            'Matthew, "Move this."', 'Matthew ("Move this.")', "Matthew, 2026-12-07",
            "Matthew (7 Dec 2026)", "Matthew 2026-12-07", "Article Studio", "Quality Desk",
            "Conversion Desk", "Growth Guard", "Merge Desk", "Ad Studio", "Saban",
            "Listings and Outreach", "the Layout Review chat", "Opus", "Sonnet", "Codex",
            "launch/plan", "ops/review", "~/draft", "/Users/someone", "HANDOFF",
            "SITE-BLUEPRINT", "MATTHEW-SAID", "codex/jobs",
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            for path in (CHECK, Path("scripts/stage_public.py")):
                shutil.copy2(ROOT / path, root / path)
            files = {
                "index.html": "\n".join(f"<!-- {marker} -->" for marker in markers),
                "style.css": "/*\n" + "\n".join(markers) + "\n*/",
                "script.js": "\n".join(f"// {marker}" for marker in markers),
                "module.mjs": "\n".join(f"/* {marker} */" for marker in markers),
                "llms.txt": "\n".join(markers),
                "robots.txt": "\n".join(markers),
                "visible.html": "\n".join(f"<p>{marker}</p>" for marker in markers),
            }
            for name, source in files.items():
                (root / name).write_text(source + "\n", encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "--", *files], cwd=root, check=True)

            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            expected = [
                f"{name}:{line}"
                for name in sorted(files)
                for line in range(2 if name == "style.css" else 1,
                                  len(markers) + (2 if name == "style.css" else 1))
            ]
            self.assertEqual(result.stdout.splitlines(), expected)

    def test_inline_code_and_html_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            for path in (CHECK, Path("scripts/stage_public.py")):
                shutil.copy2(ROOT / path, root / path)
            page = root / "index.html"
            page.write_text(
                '<meta name="author" content="Matthew Kerr">\n'
                '<p>Ask for Matthew, within one business day.</p>\n'
                '<p>We filled the chat transcript.</p>\n'
                '<p>Matthew Kerr wrote about the site.</p>\n'
                '<div title="<!-- CEO -->">Ordinary text</div>\n'
                '<style>p { content: "/* CODEX */"; } /* Quality Desk */</style>\n'
                '<script type="application/ld+json">{"name": "// CEO"}</script>\n'
                '<script>\n'
                'const a = "https://example.com/CEO";\n'
                'const b = `/* CEO */ ${1 /* fix 15 */}`;\n'
                r'const pattern = /[/*]CEO[*/]/;' '\n'
                'const ratio = 8 / 2; // Growth Guard\n'
                '</script>\n'
                '<p>C<span>&#69;</span>O</p>\n'
                '<p>RULES</p><p>77 pages</p>\n'
                '<div style="color: red; /* Ad Studio */"></div>\n'
                '<button onclick="go(); /* Merge Desk */">Go</button>\n',
                encoding="utf-8",
            )
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "add", "--", "index.html"], cwd=root, check=True)

            result = run_check(root)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertEqual(
                result.stdout.splitlines(),
                [f"index.html:{line}" for line in (6, 10, 12, 14, 16, 17)],
            )

    def test_real_site(self):
        result = run_check(ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
