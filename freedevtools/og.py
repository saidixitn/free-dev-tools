"""Share images (Open Graph, 1200x630 PNG) for each page, drawn with Pillow.

Optional: when Pillow is missing the site falls back to the single assets/og.png.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover - Pillow is in requirements.txt, but keep the build working without it
    Image = None

W, H = 1200, 630
INK = (11, 12, 14)
PAPER = (238, 240, 243)
MUTED = (142, 143, 146)
ACCENT = (31, 45, 230)
GREEN = (52, 199, 120)
AMBER = (240, 170, 60)

_BOLD = ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
         "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
_REG = ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf"]
_MONO = ["C:/Windows/Fonts/consola.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
         "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf", "/System/Library/Fonts/Menlo.ttc"]
_cache: dict = {}


def available() -> bool:
    """False without Pillow, or when FDT_NO_OG=1 (fast local rebuilds)."""
    return Image is not None and os.environ.get("FDT_NO_OG") != "1"


def _font(paths: list[str], size: int):
    key = (paths[0], size)
    if key not in _cache:
        font = None
        for p in paths:
            if Path(p).exists():
                try:
                    font = ImageFont.truetype(p, size)
                    break
                except OSError:
                    continue
        _cache[key] = font or ImageFont.load_default(size)
    return _cache[key]


def _wrap(draw, text: str, font, width: int, max_lines: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
        if len(lines) == max_lines:
            break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and " ".join(lines) != " ".join(words):
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > width:
            last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
        lines[-1] = last + "…"
    return lines


def draw(path: Path, kicker: str, title: str, answer: str = "", tone: str = "ok", footer: str = "") -> bool:
    """Write one share image. Returns False when Pillow is not installed."""
    if Image is None:
        return False
    img = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(img)
    pad = 72
    d.rectangle([0, 0, W, 10], fill=ACCENT)
    d.text((pad, 64), kicker.upper(), font=_font(_MONO, 26), fill=MUTED)
    size = 84 if len(title) <= 28 else 70 if len(title) <= 48 else 58
    tf = _font(_BOLD, size)
    y = 118
    for line in _wrap(d, title, tf, W - 2 * pad, 2):
        d.text((pad, y), line, font=tf, fill=PAPER)
        y += int(size * 1.12)
    if answer:
        y += 18
        dot = {"ok": GREEN, "warn": AMBER, "off": MUTED}.get(tone, GREEN)
        af = _font(_REG, 36)
        lines = _wrap(d, answer, af, W - 2 * pad - 34, 3)
        d.ellipse([pad, y + 14, pad + 16, y + 30], fill=dot)
        for line in lines:
            d.text((pad + 34, y), line, font=af, fill=PAPER)
            y += 48
    d.line([pad, H - 92, W - pad, H - 92], fill=(40, 42, 48), width=2)
    d.text((pad, H - 70), "freedevtools", font=_font(_BOLD, 30), fill=PAPER)
    if footer:
        ff = _font(_MONO, 24)
        d.text((W - pad - d.textlength(footer, font=ff), H - 64), footer, font=ff, fill=MUTED)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("P", palette=Image.Palette.ADAPTIVE, colors=48).save(path, "PNG", optimize=True)
    return True


def name_for(page_path: str) -> str:
    """Stable file name for a page path: /tool/supabase/ -> tool-supabase.png"""
    slug = page_path.strip("/").replace("/", "-") or "home"
    if len(slug) > 80:
        slug = slug[:60] + "-" + hashlib.sha1(slug.encode()).hexdigest()[:8]
    return f"{slug}.png"
