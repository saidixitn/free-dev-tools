"""Minimal, safe Markdown to HTML (headings, paragraphs, lists, bold, italics, code, links, quotes)."""
from __future__ import annotations

import html
import re

import yaml

_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+|/[^)\s]*|#[^)\s]*)\)")


def inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?!\w)", r"<em>\1</em>", text)
    text = _LINK.sub(lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', text)
    return text


def to_html(md: str) -> str:
    out, para, items, list_tag = [], [], [], None

    def flush():
        nonlocal para, items, list_tag
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para = []
        if items:
            out.append(f"<{list_tag}>" + "".join(f"<li>{inline(i)}</li>" for i in items) + f"</{list_tag}>")
            items, list_tag = [], None

    for raw in md.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            flush()
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            flush()
            level = min(len(m.group(1)) + 1, 4)  # page already has an h1
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            continue
        if stripped in ("---", "***"):
            flush()
            out.append("<hr>")
            continue
        if stripped.startswith(">"):
            flush()
            out.append(f"<blockquote>{inline(stripped.lstrip('> '))}</blockquote>")
            continue
        m = re.match(r"^([-*]|\d+\.)\s+(.*)$", stripped)
        if m:
            tag = "ol" if m.group(1)[0].isdigit() else "ul"
            if para:
                flush()
            if list_tag and list_tag != tag:
                flush()
            list_tag = tag
            items.append(m.group(2))
            continue
        if items:
            flush()
        para.append(stripped)
    flush()
    return "\n".join(out)


def split_front_matter(text: str) -> tuple[dict, str]:
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end > 0:
            return yaml.safe_load(text[4:end]) or {}, text[end + 5:]
    return {}, text


def plain(md: str) -> str:
    text = _LINK.sub(r"\1", md)
    text = re.sub(r"[#*`>_]", "", text)
    return " ".join(text.split())
