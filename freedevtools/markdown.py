"""Minimal, safe Markdown to HTML (headings, paragraphs, lists, tables, callouts, code blocks, inline)."""
from __future__ import annotations

import html
import re

import yaml

_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s\x00]+|/[^)\s\x00]*|#[^)\s\x00]*)\)")
_TABLE_SEP = re.compile(r"^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$")
_CALLOUT = re.compile(r"^\[!(NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]\s*(.*)$", re.I)


def _inline_plain(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?!\w)", r"<em>\1</em>", text)
    return text


def inline(text: str) -> str:
    text = text.replace("\x00", "")
    slots: list[str] = []

    def put(rendered: str) -> str:
        idx = len(slots)
        slots.append(rendered)
        return f"\x00S{idx}\x00"

    # Protect inline code spans first so *, **, and [link](url) never run inside code.
    text = re.sub(r"`([^`]+)`", lambda m: put(f"<code>{html.escape(m.group(1), quote=False)}</code>"), text)
    # Extract links before *em* / **strong** and escape URLs once.
    text = _LINK.sub(
        lambda m: put(f'<a href="{html.escape(m.group(2), quote=True)}">{_inline_plain(m.group(1))}</a>'),
        text,
    )
    text = _inline_plain(text)
    for idx in range(len(slots) - 1, -1, -1):
        text = text.replace(f"\x00S{idx}\x00", slots[idx])
    return text


def _split_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]
    return [cell.strip().replace(r"\|", "|") for cell in re.split(r"(?<!\\)\|", s)]


def _parse_aligns(sep_line: str, ncols: int) -> list[str]:
    aligns = []
    for cell in _split_row(sep_line)[:ncols]:
        if cell.startswith(":") and cell.endswith(":"):
            aligns.append(' style="text-align:center"')
        elif cell.endswith(":"):
            aligns.append(' style="text-align:right"')
        else:
            aligns.append("")
    while len(aligns) < ncols:
        aligns.append("")
    return aligns


def _render_quote(lines: list[str]) -> str:
    m = _CALLOUT.match(lines[0]) if lines else None
    if m:
        kind = m.group(1).lower()
        title = kind.capitalize()
        rest = ([m.group(2)] if m.group(2).strip() else []) + lines[1:]
        paras = [f"<p>{inline(ln)}</p>" for ln in rest if ln.strip()]
        return f'<aside class="callout callout-{kind}"><p class="callout-title">{title}</p>{"".join(paras)}</aside>'
    body = "<br>".join(inline(ln) for ln in lines if ln.strip())
    return f"<blockquote>{body}</blockquote>"


def to_html(md: str) -> str:
    lines = md.replace("\r\n", "\n").splitlines()
    out, para, items, list_tag, quote = [], [], [], None, []

    def flush():
        nonlocal para, items, list_tag, quote
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para = []
        if items:
            out.append(f"<{list_tag}>" + "".join(f"<li>{inline(i)}</li>" for i in items) + f"</{list_tag}>")
            items, list_tag = [], None
        if quote:
            out.append(_render_quote(quote))
            quote = []

    i, n = 0, len(lines)
    while i < n:
        stripped = lines[i].rstrip().strip()
        if not stripped:
            flush()
            i += 1
            continue
        if stripped.startswith("```"):
            flush()
            lang = stripped[3:].strip()
            lang_attr = f' data-lang="{html.escape(lang, quote=True)}"' if re.match(r"^[a-zA-Z0-9_+-]+$", lang) else ""
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i].rstrip("\r"))
                i += 1
            out.append(f"<pre{lang_attr}><code>{html.escape(chr(10).join(code_lines), quote=False)}</code></pre>")
            i += 1
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            flush()
            level = min(len(m.group(1)) + 1, 4)  # page already has an h1
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
            continue
        if stripped in ("---", "***"):
            flush()
            out.append("<hr>")
            i += 1
            continue
        if stripped.startswith(">"):
            if para or items:
                flush()
            quote.append(re.sub(r"^>\s?", "", stripped))
            i += 1
            continue
        if quote:
            flush()
        if "|" in stripped and i + 1 < n and _TABLE_SEP.match(lines[i + 1].strip()):
            flush()
            headers = _split_row(stripped)
            aligns = _parse_aligns(lines[i + 1].strip(), len(headers))
            ths = "".join(f"<th{aligns[idx]}>{inline(h)}</th>" for idx, h in enumerate(headers))
            rows_html = []
            i += 2
            while i < n:
                row_s = lines[i].strip()
                if not row_s or "|" not in row_s:
                    break
                cells = _split_row(row_s)
                tds = "".join(
                    f"<td{aligns[idx]}>{inline(cells[idx] if idx < len(cells) else '')}</td>"
                    for idx in range(len(headers))
                )
                rows_html.append(f"<tr>{tds}</tr>")
                i += 1
            out.append(f'<div class="table-wrap"><table><thead><tr>{ths}</tr></thead>'
                       f'<tbody>{"".join(rows_html)}</tbody></table></div>')
            continue
        m = re.match(r"^([-*]|\d+\.)\s+(.*)$", stripped)
        if m:
            tag = "ol" if m.group(1)[0].isdigit() else "ul"
            if para or (list_tag and list_tag != tag):
                flush()
            list_tag = tag
            items.append(m.group(2))
            i += 1
            continue
        if items:
            flush()
        para.append(stripped)
        i += 1
    flush()
    return "\n".join(out)


def split_front_matter(text: str) -> tuple[dict, str]:
    text = text.replace("\r\n", "\n")
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end > 0:
            return yaml.safe_load(text[4:end]) or {}, text[end + 5:]
    return {}, text


def plain(md: str) -> str:
    text = _LINK.sub(r"\1", md)
    text = re.sub(r"\[!(?:NOTE|TIP|WARNING|IMPORTANT|CAUTION)\]", "", text, flags=re.I)
    text = re.sub(r"^\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?$", " ", text, flags=re.M)
    text = re.sub(r"[#*`>_|]", " ", text)
    return " ".join(text.split())
