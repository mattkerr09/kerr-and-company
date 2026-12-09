#!/usr/bin/env python3
"""Check published text files for private references."""
from bisect import bisect_right
from html import unescape
from html.parser import HTMLParser
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
MARKERS = (
    b"~/ops", b"/Users/matthewkerr", b"kerr-ops", b"launch/ORG", b"HANDOFF", b"the CEO chat",
    b"ops/bin/", b"ops/search/", b"ops/lead-agent", b"ops/facts", b"ops/launch/", b"ops/qa/", b"ops/codex/",
)
TEXT_EXT = {".html", ".txt", ".xml", ".json", ".js", ".mjs", ".css", ".webmanifest", ".svg", ".csv"}

DATE = (
    r"(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|"
    r"\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{4}|[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+\d{4})"
)
INTERNAL = re.compile(
    r"(?i:\b(?:RULES|fix)\s+\d+\b|\bCEO\b|\bwork\s+order\b|"
    r"\b(?:Article\s+Studio|Quality\s+Desk|Conversion\s+Desk|Growth\s+Guard|"
    r"Merge\s+Desk|Ad\s+Studio|Listings\s+and\s+Outreach|Saban|Opus|Sonnet|Codex)\b|"
    r"\b(?:launch|ops)/|~/|/Users/|\b(?:SITE-BLUEPRINT|MATTHEW-SAID)\b|"
    r"\bMatthew\s*:|\bMatthew(?:\s*[(,]\s*|\s+)" + DATE + r"|"
    r"\bMatthew\s*[(,](?:[ \t]*[\"“‘']|[^\n\")“]{1,60}:[^\"“)]{0,150}[\"“]))|"
    r"\bthe\s+(?:[A-Z][\w-]*\s+)+(?i:chat)\b"
)
ATTRIBUTION = re.compile(
    r"\bMatthew(?:\s+(?:asked|approved|chose|confirms|found|included|kept reporting|made|"
    r"means|moved|named|pointed|reported|scrolled|set)\b|['’]s\s+(?:instruction|own words|ruling|feedback)\b|['’]s,\s+on the call\b)"
)

BLOCK_COMMENT = r"/\*[\s\S]*?(?:\*/|\Z)"
QUOTED = r"""(?:"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*')"""
CSS = re.compile(
    rf"(?P<comment>{BLOCK_COMMENT})|{QUOTED}|(?i:\burl\(\s*(?:{QUOTED}|(?:\\.|[^)'\"])*?)\s*\))"
)
JS = re.compile(
    rf"(?P<comment>{BLOCK_COMMENT}|//[^\r\n\u2028\u2029]*)|{QUOTED}|"
    r"(?P<word>[\w$]+)|(?P<symbol>=>|\+\+|--|[^\s])"
)
JS_REGEX = re.compile(r"/(?:\\[^\n\r]|\[(?:\\[^\n\r]|[^\]\\\n\r])*\]|[^/\\[\n\r])+/[a-z]*")
TEMPLATE = re.compile(r"\\[\s\S]|\x60|\$\{")
REGEX_AFTER_WORD = {"case", "delete", "do", "else", "in", "instanceof", "of", "return", "throw", "typeof", "void", "yield", "await"}
CONTROL = {"if", "while", "for", "with", "switch", "catch"}


def code_comments(source, start_line, javascript=False):
    if not javascript:
        for token in CSS.finditer(source):
            if token.group("comment"):
                yield start_line + source.count("\n", 0, token.start()), token[0]
        return

    # Scan template text separately, resuming JavaScript in each interpolation.
    interpolations = []
    parens = []
    template = False
    regex_allowed = True
    previous = ""
    position = 0
    while position < len(source):
        if template:
            token = TEMPLATE.search(source, position)
            if token is None:
                break
            position = token.end()
            if token[0] == "${":
                interpolations.append(0)
                template = False
                regex_allowed = True
            elif token[0] == "`":
                template = False
                regex_allowed = False
            continue

        token = JS.search(source, position)
        if token is None:
            break
        position = token.end()
        symbol = token.group("symbol")
        if token.group("comment"):
            yield start_line + source.count("\n", 0, token.start()), token[0]
            continue
        if symbol == "/" and regex_allowed:
            literal = JS_REGEX.match(source, token.start())
            if literal:
                position = literal.end()
                regex_allowed = False
                previous = "/"
                continue
        if symbol == "`":
            template = True
        elif symbol == "{" and interpolations:
            interpolations[-1] += 1
        elif symbol == "}" and interpolations:
            if interpolations[-1] == 0:
                interpolations.pop()
                template = True
            else:
                interpolations[-1] -= 1

        if symbol == "(":
            parens.append(previous in CONTROL)
        if symbol == ")" and parens:
            regex_allowed = parens.pop()
        else:
            regex_allowed = token.group("word") in REGEX_AFTER_WORD or (
                symbol is not None and symbol not in {")", "]", ".", "++", "--"}
            )
        previous = token[0]


TEXT_BREAKS = {
    "address", "article", "aside", "blockquote", "br", "caption", "dd", "details", "div",
    "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3",
    "h4", "h5", "h6", "head", "header", "hr", "li", "main", "nav", "ol", "p", "pre",
    "section", "summary", "table", "td", "th", "title", "tr", "ul",
}
ATTRIBUTE = re.compile(r"""([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?""")


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.comments = []
        self.visible = []
        self.text = []
        self.raw = None
        self.template_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in TEXT_BREAKS:
            self.flush_text()
        raw_tag = self.get_starttag_text()
        for attribute in ATTRIBUTE.finditer(raw_tag, len(tag) + 1):
            name = attribute[1].lower()
            for group in (2, 3, 4):
                if attribute[group] is not None:
                    value = unescape(attribute[group])
                    line = self.getpos()[0] + raw_tag.count("\n", 0, attribute.start(group))
                    if name == "style" or name.startswith("on"):
                        self.comments.extend(code_comments(value, line, javascript=name != "style"))
                    break
        if tag == "script":
            script_type = (dict(attrs).get("type") or "").strip().lower()
            javascript = (
                not script_type or script_type == "module"
                or "javascript" in script_type or "ecmascript" in script_type
            )
            self.raw = "script" if javascript else "data"
        elif tag == "style":
            self.raw = tag
        elif tag == "template":
            self.template_depth += 1

    def handle_endtag(self, tag):
        if tag in TEXT_BREAKS:
            self.flush_text()
        if tag in {"script", "style"}:
            self.raw = None
        elif tag == "template" and self.template_depth:
            self.template_depth -= 1

    def handle_comment(self, data):
        self.comments.append((self.getpos()[0], data))

    def handle_data(self, data):
        line = self.getpos()[0]
        if self.raw in {"script", "style"}:
            self.comments.extend(code_comments(data, line, javascript=self.raw == "script"))
        elif self.raw is None and not self.template_depth:
            self.text.append((line, data))

    def handle_entityref(self, name):
        self.handle_data(unescape(f"&{name};"))

    def handle_charref(self, name):
        self.handle_entityref(f"#{name}")

    def flush_text(self):
        if not self.text:
            return
        starts = []
        length = 0
        for line, part in self.text:
            starts.append(length)
            length += len(part)
        visible = "".join(part for _, part in self.text)
        for match in INTERNAL.finditer(visible):
            index = bisect_right(starts, match.start()) - 1
            line, part = self.text[index]
            number = line + part.count("\n", 0, match.start() - starts[index])
            self.visible.append((number, match[0]))
        self.text.clear()


def collect(findings, regions, pattern):
    for line, source in regions:
        for match in pattern.finditer(source):
            number = line + source.count("\n", 0, match.start())
            findings.setdefault(number, set()).add(match[0])


def marker_lines(file, data):
    findings = {}
    for line, raw in enumerate(data.split(b"\n"), 1):
        for marker in MARKERS:
            if marker in raw:
                findings.setdefault(line, set()).add(marker.decode("ascii"))

    source = data.decode("utf-8", errors="replace")
    ext = file.suffix.lower()
    comments = []
    visible = []
    if ext == ".html":
        page = Page()
        page.feed(source)
        page.close()
        page.flush_text()
        comments = page.comments
        for line, marker in page.visible:
            findings.setdefault(line, set()).add(marker)
    elif ext in {".css", ".js", ".mjs"}:
        comments = list(code_comments(source, 1, javascript=ext != ".css"))
    elif file.name in {"llms.txt", "robots.txt"}:
        visible = [(1, source)]
    collect(findings, comments, ATTRIBUTION)
    collect(findings, comments, INTERNAL)
    collect(findings, visible, INTERNAL)
    return findings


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
        for number in sorted(marker_lines(file, (ROOT / file).read_bytes())):
            print(f"{path}:{number}")
            found = True
    return int(found)


if __name__ == "__main__":
    sys.exit(main())
