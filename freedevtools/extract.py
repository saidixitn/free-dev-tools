"""Turn HTML into text and keep only the lines that describe pricing and limits."""
from __future__ import annotations

import hashlib
import html
import re
from html.parser import HTMLParser

SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "head", "iframe", "canvas"}
BLOCK_TAGS = {"p", "div", "li", "ul", "ol", "tr", "td", "th", "table", "section", "article", "h1", "h2",
              "h3", "h4", "h5", "h6", "br", "header", "footer", "main", "nav", "aside", "dd", "dt"}

PRICING_WORDS = re.compile(
    r"(free|\$|€|£|₹|per month|/mo\b|/month|monthly|per day|/day|daily|\bGB\b|\bMB\b|\bTB\b|GiB|"
    r"requests?|\breq\b|invocations|executions|\bMAU\b|active users|credits?|hours?|minutes|"
    r"limit|unlimited|seats?|projects?|bandwidth|storage|builds?|trial|hobby|starter|"
    r"no credit card|card required|pay as you go|usage-based|tokens?|events|emails?)",
    re.IGNORECASE)

# Things that change on every page load and are not pricing: dates, times, years, counters.
NOISE = [
    (re.compile(r"\b\d{1,2}:\d{2}(:\d{2})?\s?(am|pm|utc)?\b", re.I), " "),
    (re.compile(r"\b(19|20)\d{2}-\d{2}-\d{2}\b"), " "),
    (re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.? \d{1,2},? (19|20)\d{2}\b", re.I), " "),
    (re.compile(r"©.*$"), " "),
    (re.compile(r"\s+"), " "),
]


class _TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip += 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS and self.skip:
            self.skip -= 1
        elif tag in BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(markup: str) -> str:
    if "<" not in markup[:2000]:
        return markup  # already plain text (e.g. from the rendering fallback)
    parser = _TextParser()
    try:
        parser.feed(markup)
        parser.close()
    except Exception:  # malformed HTML: fall back to a crude tag strip
        return html.unescape(re.sub(r"<[^>]+>", "\n", markup))
    return "".join(parser.parts)


def clean_line(line: str) -> str:
    for pattern, repl in NOISE:
        line = pattern.sub(repl, line)
    return line.strip(" \t-•·|*#>")


def pricing_lines(text: str, max_lines: int = 300) -> list[str]:
    """Keep short lines that mention prices or limits, de-duplicated, in page order."""
    out, seen = [], set()
    for raw in text.splitlines():
        line = clean_line(raw)
        if not (3 <= len(line) <= 280):
            continue
        if not PRICING_WORDS.search(line):
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(line)
        if len(out) >= max_lines:
            break
    return out


def fingerprint(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


def diff_lines(old: list[str], new: list[str]) -> tuple[list[str], list[str]]:
    old_set, new_set = set(old), set(new)
    return [l for l in old if l not in new_set], [l for l in new if l not in old_set]


def normalize_for_match(text: str) -> str:
    text = text.lower().replace(" ", " ")
    text = re.sub(r"[“”\"'’`]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def evidence_in(evidence: str, lines: list[str]) -> bool:
    """True if the AI's quoted evidence really appears in the page text (grounding check)."""
    ev = normalize_for_match(evidence or "")
    if len(ev) < 8:
        return False
    haystack = normalize_for_match(" ".join(lines))
    return ev in haystack
