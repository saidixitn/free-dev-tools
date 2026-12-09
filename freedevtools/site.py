"""Static website generator: tool pages, category guides, graveyard, changelog, blog, search index, RSS, sitemap."""
from __future__ import annotations

import hashlib
import html
import json
import re
import zlib
import shutil
from datetime import date, datetime
from email.utils import format_datetime
from pathlib import Path

from .catalog import DATA, ROOT, domain, load_changes, load_graveyard, now_utc, parse_iso
from .content import BLOG, COMPARE, EVENT_LABELS, GUIDES
from .markdown import plain, split_front_matter, to_html
from .view import short_date, stamp, summary, tool_state

OUT = ROOT / "site"
ASSETS = Path(__file__).parent / "assets"
e = html.escape


def _date_str(value) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()[:10]
    return str(value or "")


def _short(value) -> str:
    s = _date_str(value)
    if not s:
        return ""
    try:
        return short_date(s)
    except ValueError:
        return s


def _two_sentences(text: str, limit: int = 210) -> str:
    cleaned = " ".join(plain(text).split())
    if not cleaned:
        return ""
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    out = " ".join(parts[:2]).strip()
    if len(out) > limit:
        out = out[: limit - 1].rsplit(" ", 1)[0].rstrip(".,;:") + "…"
    return out


POST_KINDS = {
    "guide": ("Guide", "green"),
    "deep-dive": ("Deep dive", "violet"),
    "weekly": ("Weekly report", "blue"),
    "report": ("Weekly report", "blue"),
}

EXPLODE_ART = """<svg class="explode" viewBox="0 0 560 560" fill="none" aria-hidden="true" focusable="false">
<g class="xl" data-i="3">
<g transform="matrix(1 .5 -1 .5 230 370)">
<path class="xl-edge" d="M0 150v10l150 0v-10M150 0h10v160"/>
<rect class="xl-plate" width="150" height="150"/>
<path class="xl-ln" d="M25 25h100v100H25zM25 58h100M25 91h100M58 25v100M91 25v100"/><rect class="xl-hit" x="58" y="58" width="33" height="33"/>
</g>
<path class="xl-lead" d="M310 445h118"/><circle class="xl-node" cx="310" cy="445" r="2.5"/>
<text class="xl-num" x="436" y="440">04</text><text class="xl-lab" x="436" y="456">ARCHIVE</text><text class="xl-sub" x="436" y="470">public changelog</text>
</g>
<g class="xl" data-i="2">
<g transform="matrix(1 .5 -1 .5 230 260)">
<path class="xl-edge" d="M0 150v10l150 0v-10M150 0h10v160"/>
<rect class="xl-plate" width="150" height="150"/>
<rect class="xl-ln" x="24" y="30" width="44" height="90"/><rect class="xl-ln" x="82" y="30" width="44" height="90"/><path class="xl-ln" d="M32 54h28M32 72h28M90 54h28M90 72h16"/><rect class="xl-hit" x="88" y="66" width="32" height="12"/>
</g>
<path class="xl-lead" d="M310 335h118"/><circle class="xl-node" cx="310" cy="335" r="2.5"/>
<text class="xl-num" x="436" y="330">03</text><text class="xl-lab" x="436" y="346">DIFF</text><text class="xl-sub" x="436" y="360">checked twice</text>
</g>
<g class="xl" data-i="1">
<g transform="matrix(1 .5 -1 .5 230 150)">
<path class="xl-edge" d="M0 150v10l150 0v-10M150 0h10v160"/>
<rect class="xl-plate" width="150" height="150"/>
<path class="xl-ln" d="M30 40c-12 0-14 18-2 18M54 40c-12 0-14 18-2 18"/><path class="xl-ln" d="M30 86h90M30 104h60"/><rect class="xl-hit" x="26" y="80" width="98" height="12"/>
</g>
<path class="xl-lead" d="M310 225h118"/><circle class="xl-node" cx="310" cy="225" r="2.5"/>
<text class="xl-num" x="436" y="220">02</text><text class="xl-lab" x="436" y="236">QUOTE</text><text class="xl-sub" x="436" y="250">word for word</text>
</g>
<g class="xl" data-i="0">
<g transform="matrix(1 .5 -1 .5 230 40)">
<path class="xl-edge" d="M0 150v10l150 0v-10M150 0h10v160"/>
<rect class="xl-plate" width="150" height="150"/>
<path class="xl-ln" d="M18 22h80M18 40h112M18 58h64M18 76h96M18 94h52M18 112h104"/><rect class="xl-hit" x="14" y="52" width="76" height="12"/>
</g>
<path class="xl-lead" d="M310 115h118"/><circle class="xl-node" cx="310" cy="115" r="2.5"/>
<text class="xl-num" x="436" y="110">01</text><text class="xl-lab" x="436" y="126">PRICING PAGE</text><text class="xl-sub" x="436" y="140">official source</text>
</g>
<path class="xl-axis" d="M230 20v520"/>
</svg>"""

# Brand wall: tool slug -> Simple Icons slug ("" = use the favicon). Shown as monochrome marks, colour on hover.
BRAND_HEX = {"vercel": "#8a8f98", "github": "#6e7681", "supabase": "#3fcf8e", "cloudflare": "#f38020", "netlify": "#00a8a0",
             "mongodb": "#47a248", "firebase": "#ff9100", "render": "#6c4ef5", "googlegemini": "#4f7bff", "huggingface": "#ffb400",
             "mistralai": "#fa520f", "awslambda": "#ff9900", "googlecloud": "#4285f4", "clerk": "#6c47ff", "auth0": "#eb5424",
             "sentry": "#7553ff", "posthog": "#f54e00", "grafana": "#f46800", "datadog": "#632ca6", "newrelic": "#1ce783",
             "figma": "#a259ff", "notion": "#8a8a8a", "linear": "#5e6ad2", "slack": "#4a154b", "discord": "#5865f2",
             "postman": "#ff6c37", "githubcopilot": "#8957e5", "replit": "#f26207", "stackblitz": "#1389fd", "codesandbox": "#8a8a8a",
             "circleci": "#6e7681", "gitlab": "#fc6d26", "cloudinary": "#3448c5", "upstash": "#00e9a3", "redis": "#ff4438",
             "mailgun": "#f06b66", "brevo": "#0b996e", "resend": "#8a8a8a", "tailscale": "#6e7681", "ngrok": "#1f1e37",
             "deno": "#70ffaf", "algolia": "#003dff", "mapbox": "#4264fb", "letsencrypt": "#003a70", "turso": "#4ff8d2",
             "trello": "#0052cc", "jira": "#0052cc", "jetbrains": "#fe2857"}

POPULAR = {"vercel": "vercel", "github-pages": "github", "supabase": "supabase", "cloudflare-workers": "cloudflare",
           "netlify": "netlify", "mongodb-atlas": "mongodb", "firebase-firestore": "firebase", "render": "render",
           "google-gemini-api": "googlegemini", "hugging-face-spaces": "huggingface", "mistral-ai": "mistralai",
           "aws-lambda": "awslambda", "google-cloud-run": "googlecloud", "clerk": "clerk", "auth0": "auth0",
           "sentry": "sentry", "posthog": "posthog", "grafana-cloud": "grafana", "datadog": "datadog",
           "new-relic": "newrelic", "figma": "figma", "notion": "notion", "linear": "linear", "slack": "slack",
           "discord": "discord", "postman": "postman", "github-copilot-free": "githubcopilot", "replit": "replit",
           "stackblitz": "stackblitz", "codesandbox": "codesandbox", "circleci": "circleci", "gitlab-ci-cd": "gitlab",
           "cloudinary": "cloudinary", "upstash-redis": "upstash", "redis-cloud": "redis", "mailgun": "mailgun",
           "brevo": "brevo", "resend": "resend", "tailscale": "tailscale", "ngrok": "ngrok", "deno-deploy": "deno",
           "algolia": "algolia", "mapbox": "mapbox", "let-s-encrypt": "letsencrypt", "turso": "turso", "trello": "trello",
           "jira": "jira", "jetbrains-ides-non-commercial": "jetbrains"}

STACK_PRESETS = [
    ("saas", "Full-Stack SaaS", "0/mo · No card", ["vercel", "neon", "clerk", "resend", "sentry", "posthog"]),
    ("ai", "AI App (No Card)", "LLM + Vector + Edge", ["cloudflare-pages", "cloudflare-workers", "groq", "supabase", "langfuse-cloud"]),
    ("edge", "Static + Edge API", "Global edge", ["cloudflare-pages", "cloudflare-workers", "turso", "upstash-redis", "github-actions"]),
    ("oss", "Open-Source Core", "Self-host friendly", ["github-pages", "pocketbase", "better-auth", "novu", "umami-cloud"]),
]


def _asset_version() -> str:
    h = hashlib.sha1()
    for name in ("style.css", "motion.js"):
        path = ASSETS / name
        if path.exists():
            h.update(path.read_bytes())
    return h.hexdigest()[:8]


ASSET_VERSION = _asset_version()
FONTS = ("https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700"
         "&family=JetBrains+Mono:wght@400;500&display=swap")

STATE_TEXT = {"verified": "Verified", "review": "Under review", "dead": "Unreachable",
              "link_ok": "Link checked", "pending": "Queued"}

PALETTE = ["blue", "violet", "teal", "amber", "pink", "orange", "sky", "green"]

# Header band palettes: three glow colours + base. Each page picks one so no two sections look alike.
TONES = {
    "cobalt":  ("#3B5BDB", "#10B981", "#F97316", "#0E1016"),
    "ember":   ("#B91C1C", "#F97316", "#7C2D12", "#140A09"),
    "amber":   ("#D97706", "#FBBF24", "#3B5BDB", "#14100A"),
    "violet":  ("#7C3AED", "#3B82F6", "#EC4899", "#0F0B18"),
    "emerald": ("#059669", "#14B8A6", "#84CC16", "#08130F"),
    "sky":     ("#0EA5E9", "#6366F1", "#22D3EE", "#0A1118"),
    "rose":    ("#E11D48", "#A855F7", "#F59E0B", "#150A10"),
    "teal":    ("#0D9488", "#2563EB", "#F472B6", "#081214"),
}
TONE_ORDER = list(TONES)


def _hue_hex(seed: str, s: float = .72, l: float = .52) -> str:
    import colorsys
    h = (zlib.crc32(seed.encode()) % 360) / 360
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


def _vivid(hexc: str) -> bool:
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return max(r, g, b) - min(r, g, b) > 60


CAT_ICONS = {
    "static-hosting": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    "app-hosting": '<rect x="3" y="4" width="18" height="7"/><rect x="3" y="13" width="18" height="7"/><path d="M7 7.5h.01M7 16.5h.01"/>',
    "databases": '<ellipse cx="12" cy="5.5" rx="8" ry="2.8"/><path d="M4 5.5v13c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8v-13M4 12c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8"/>',
    "auth": '<rect x="4.5" y="10.5" width="15" height="10"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3M12 14.5v2.5"/>',
    "ai-apis": '<path d="M11 3.5l1.8 4.7 4.7 1.8-4.7 1.8L11 16.5l-1.8-4.7L4.5 10l4.7-1.8z"/><path d="M18 14.5l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>',
    "ai-infra": '<rect x="6" y="6" width="12" height="12"/><rect x="9.5" y="9.5" width="5" height="5"/><path d="M9 2.5v3.5M15 2.5v3.5M9 18v3.5M15 18v3.5M2.5 9h3.5M2.5 15h3.5M18 9h3.5M18 15h3.5"/>',
    "email": '<rect x="3" y="5" width="18" height="14"/><path d="M3.5 7l8.5 6 8.5-6"/>',
    "storage-cdn": '<path d="M7 18.5a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.3a4.6 4.6 0 0 1-.5 9.2z"/><path d="M12 11v5M9.8 13.8 12 16l2.2-2.2"/>',
    "backend-services": '<path d="M13 2.5 4.5 13.5h6.5l-1 8 8.5-11h-6.5z"/>',
    "ci-cd": '<circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="8" r="2.5"/><path d="M6 8.5v7M18 10.5a6 6 0 0 1-6 6H8.5"/>',
    "monitoring": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "analytics": '<path d="M4 4v16h16"/><path d="M8.5 16v-4M13 16V8M17.5 16v-6.5"/>',
    "dev-tools": '<rect x="3" y="4" width="18" height="16"/><path d="M7.5 10l2.5 2-2.5 2M12.5 14.5h4"/>',
    "testing-quality": '<path d="M9.5 3h5M10.5 3v6l-5.4 9.2L6.8 21h10.4l1.7-2.8L13.5 9V3"/><path d="M7.6 15h8.8"/>',
    "networking-security": '<path d="M12 21.5s7.5-3.4 7.5-9.5V5.5L12 2.5 4.5 5.5V12c0 6.1 7.5 9.5 7.5 9.5z"/><path d="M9 12l2 2 4-4"/>',
    "design": '<circle cx="12" cy="12" r="9"/><circle cx="8" cy="10" r="1.2"/><circle cx="12" cy="7.5" r="1.2"/><circle cx="16" cy="10" r="1.2"/><path d="M12 21a2.5 2.5 0 0 1 0-5h1.5a3 3 0 0 0 3-3"/>',
    "docs-collaboration": '<path d="M14 3H7v18h12V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
    "apis-data": '<path d="M8 3.5H5v17h3M16 3.5h3v17h-3"/>',
}


def cat_icon(slug: str, size: int = 18) -> str:
    body = CAT_ICONS.get(slug, CAT_ICONS["dev-tools"])
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
            f'stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true">{body}</svg>')


def icon(name: str, size: int = 15, stroke: float = 2.0) -> str:
    paths = {
        "arrow": '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/>',
        "check": '<polyline points="5 12.5 10 17.5 19 7.5"/>',
        "chevron-left": '<polyline points="15 6 9 12 15 18"/>',
        "chevron-right": '<polyline points="9 6 15 12 9 18"/>',
        "search": '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.2" y2="16.2"/>',
        "arrow-up-right": '<line x1="7" y1="17" x2="17" y2="7"/><polyline points="8 7 17 7 17 16"/>',
        "rss": '<path d="M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14"/><circle cx="6" cy="18" r="1.4"/>',
        "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
        "moon": '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    }
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="{stroke}" stroke-linecap="square" stroke-linejoin="miter" aria-hidden="true">{paths[name]}</svg>')


# Minimalist deztopia-style wordmark
LOGO = ''

HERO_TOPO = """<svg class="hero-topo" viewBox="0 0 1200 520" preserveAspectRatio="xMidYMid slice" fill="none" aria-hidden="true">
<g stroke="currentColor" stroke-opacity="0.12" stroke-width="1">
<path d="M0 90h1200M0 180h1200M0 270h1200M0 360h1200M0 450h1200"/>
<path d="M150 0v520M300 0v520M450 0v520M600 0v520M750 0v520M900 0v520M1050 0v520"/>
</g>
<g stroke="currentColor" stroke-opacity="0.22" stroke-width="1" stroke-dasharray="4 6">
<path d="M620 40c160 30 240 130 340 160s180-20 240 40"/>
<path d="M560 120c180 40 260 140 380 155s170-10 260 65"/>
<path d="M520 220c190 50 280 130 410 130s170 10 270 90"/>
</g>
<circle cx="960" cy="200" r="56" stroke="currentColor" stroke-opacity="0.18" stroke-width="1"/>
<circle cx="960" cy="200" r="110" stroke="currentColor" stroke-opacity="0.1" stroke-width="1" stroke-dasharray="3 5"/>
<path d="M950 200h20M960 190v20" stroke="var(--signal)" stroke-width="1.4"/>
</svg>"""

# CAD-style schematics for inner pages (dark obsidian & warm stone compatible)
GRAVE_ART = """<svg viewBox="0 0 420 230" fill="none" aria-hidden="true" focusable="false">
<path class="d-line" d="M20 180h380M70 40v140M170 40v140M270 40v140M370 40v140" stroke-opacity=".35"/>
<rect class="d-panel" x="52" y="96" width="84" height="84"/>
<text class="d-txt-muted" x="94" y="132" text-anchor="middle">SUNSET</text>
<text class="d-txt-red" x="94" y="152" text-anchor="middle">$0 -> N/A</text>
<rect class="d-panel" x="158" y="62" width="104" height="118"/>
<text class="d-txt" x="210" y="102" text-anchor="middle">GRAVEYARD</text>
<text class="d-txt-red" x="210" y="124" text-anchor="middle">2-DAY DIFF</text>
<path class="d-red" d="M180 144h60"/>
<rect class="d-panel" x="284" y="110" width="96" height="70"/>
<text class="d-txt-sig" x="332" y="142" text-anchor="middle">MIGRATE</text>
<text class="d-txt-muted" x="332" y="160" text-anchor="middle">ALT INDEX</text>
<path class="d-line" d="M136 138h22M262 138h22" stroke-dasharray="3 3"/>
</svg>"""

BLOG_ART = """<svg class="hero-svg" viewBox="0 0 280 180" fill="none" aria-hidden="true">
<rect class="d-panel" x="14" y="14" width="252" height="152"/>
<path class="d-line" d="M14 42h252M14 140h252"/>
<text class="d-txt-muted" x="26" y="32">FIELD NOTES // BENCHMARKS</text>
<path class="d-ink" d="M32 68h110M32 84h180M32 100h140M32 116h92"/>
<rect x="200" y="58" width="50" height="58" stroke="var(--signal)" stroke-width="1.2" fill="var(--signal-soft)"/>
<text class="d-txt-sig" x="225" y="91" text-anchor="middle">$0</text>
<text class="d-txt-muted" x="26" y="156">EVIDENCE-GROUNDED</text>
</svg>"""

READS_ART = """<svg class="hero-svg" viewBox="0 0 280 180" fill="none" aria-hidden="true">
<rect class="d-panel" x="14" y="14" width="252" height="152"/>
<path class="d-line" d="M140 14v152M14 42h252"/>
<text class="d-txt-muted" x="26" y="32">GUIDES</text>
<text class="d-txt-muted" x="152" y="32">COMPARISONS</text>
<path class="d-ink" d="M28 66h92M28 84h80M28 102h86M154 66h94M154 84h76"/>
<rect x="154" y="104" width="94" height="38" stroke="var(--signal)" stroke-width="1.2"/>
<text class="d-txt-sig" x="201" y="127" text-anchor="middle">VERIFIED</text>
</svg>"""

COMPARE_ART = """<svg class="hero-svg" viewBox="0 0 280 180" fill="none" aria-hidden="true">
<rect class="d-panel" x="16" y="22" width="102" height="136"/>
<rect class="d-panel" x="162" y="22" width="102" height="136"/>
<text class="d-txt" x="30" y="46">PLAN A</text>
<text class="d-txt" x="176" y="46">PLAN B</text>
<path class="d-line" d="M30 64h72M30 82h58M30 100h68M176 64h72M176 82h58M176 100h68"/>
<rect x="122" y="72" width="36" height="36" fill="var(--btn)"/>
<text x="140" y="94" text-anchor="middle" font-family="var(--mono)" font-size="11" font-weight="700" fill="var(--btn-ink)">VS</text>
</svg>"""

CHANGES_ART = """<svg class="hero-svg" viewBox="0 0 280 180" fill="none" aria-hidden="true">
<rect class="d-panel" x="14" y="14" width="252" height="152"/>
<path class="d-line" d="M14 42h252"/>
<text class="d-txt-muted" x="26" y="32">DIFF STREAM // UTC</text>
<polyline class="d-sig" points="28,124 68,124 88,82 114,136 138,92 164,112 250,112"/>
<circle cx="88" cy="82" r="3" class="d-fill-sig"/>
<circle cx="114" cy="136" r="3" class="d-fill-amb"/>
<text class="d-txt-sig" x="28" y="152">LIVE PRICING DELTAS</text>
</svg>"""

GRAVE_HERO_ART = """<svg class="hero-svg" viewBox="0 0 280 180" fill="none" aria-hidden="true">
<rect class="d-panel" x="14" y="14" width="252" height="152"/>
<path class="d-line" d="M14 42h252M40 140h200"/>
<text class="d-txt-red" x="26" y="32">RETIRED TIERS // ARCHIVE</text>
<rect x="86" y="62" width="108" height="78" stroke="var(--red)" stroke-width="1.3"/>
<text class="d-txt-red" x="140" y="96" text-anchor="middle">RIP // $0</text>
<text class="d-txt-muted" x="140" y="116" text-anchor="middle">2-CHECK CONFIRMED</text>
</svg>"""

ABOUT_ART = """<svg class="hero-svg" viewBox="0 0 280 180" fill="none" aria-hidden="true">
<rect class="d-panel" x="14" y="14" width="252" height="152"/>
<path class="d-line" d="M14 42h252M14 78h252M14 114h252"/>
<text class="d-txt-muted" x="26" y="32">PROTOCOL // 01-04</text>
<text class="d-txt" x="26" y="64">01 FETCH PRICING URL</text>
<text class="d-txt-sig" x="26" y="100">02 QUOTE VERBATIM</text>
<text class="d-txt-amb" x="26" y="136">03 DIFF + 04 ARCHIVE</text>
</svg>"""


def _post_diagram(post: dict) -> str:
    """Bespoke technical SVG schematic/chart for each editorial article."""
    slug = post.get("slug", "")
    if "zero-dollar-saas-stack" in slug:
        return """<svg viewBox="0 0 360 225" fill="none" aria-hidden="true">
<path class="d-line" d="M18 32h324M18 195h324" stroke-opacity=".5"/>
<text class="d-txt-muted" x="20" y="24">STACK TOPOLOGY // $0.00/MO</text>
<rect class="d-panel" x="22" y="48" width="92" height="36"/><text class="d-txt" x="68" y="70" text-anchor="middle">EDGE / CDN</text>
<rect class="d-panel" x="134" y="48" width="92" height="36"/><text class="d-txt" x="180" y="70" text-anchor="middle">COMPUTE</text>
<rect class="d-panel" x="246" y="48" width="92" height="36"/><text class="d-txt-sig" x="292" y="70" text-anchor="middle">AUTH</text>
<path class="d-line" d="M114 66h20M226 66h20"/>
<rect class="d-panel" x="22" y="114" width="144" height="44"/><text class="d-txt-sig" x="94" y="140" text-anchor="middle">POSTGRES // 500MB</text>
<rect class="d-panel" x="194" y="114" width="144" height="44"/><text class="d-txt" x="266" y="140" text-anchor="middle">EMAIL + TELEMETRY</text>
<path class="d-sig" d="M180 84v15H94v15M180 99h86v15"/>
<text class="d-txt-sig" x="20" y="212">CARD REQUIRED: NO</text>
<text class="d-txt-muted" x="340" y="212" text-anchor="end">6 SERVICES</text>
</svg>"""
    if "postgres" in slug or "database" in slug:
        return """<svg viewBox="0 0 360 225" fill="none" aria-hidden="true">
<path class="d-line" d="M18 32h324M18 195h324" stroke-opacity=".5"/>
<text class="d-txt-muted" x="20" y="24">STORAGE QUOTA MATRIX // FREE TIER</text>
<text class="d-txt" x="22" y="64">NEON</text><rect x="108" y="52" width="60" height="16" stroke="var(--line-strong)" fill="var(--signal-soft)"/><text class="d-txt-sig" x="176" y="64">0.5 GB / BRANCHING</text>
<text class="d-txt" x="22" y="96">SUPABASE</text><rect x="108" y="84" width="60" height="16" stroke="var(--line-strong)" fill="var(--signal-soft)"/><text class="d-txt-sig" x="176" y="96">0.5 GB / 50K MAU</text>
<text class="d-txt" x="22" y="128">TURSO</text><rect x="108" y="116" width="160" height="16" stroke="var(--signal)" fill="var(--signal-soft)"/><text class="d-txt-sig" x="276" y="128">5.0 GB</text>
<text class="d-txt" x="22" y="160">COCKROACH</text><rect x="108" y="148" width="190" height="16" stroke="var(--line-strong)"/><text class="d-txt-muted" x="306" y="160">10 GB</text>
<text class="d-txt-muted" x="20" y="212">METRIC: PERSISTENT DISK</text>
<text class="d-txt-amb" x="340" y="212" text-anchor="end">SLEEP LIMITS APPLY</text>
</svg>"""
    if "llm" in slug:
        return """<svg viewBox="0 0 360 225" fill="none" aria-hidden="true">
<path class="d-line" d="M18 32h324M18 195h324" stroke-opacity=".5"/>
<text class="d-txt-muted" x="20" y="24">INFERENCE ENVELOPE // NO CREDIT CARD</text>
<path class="d-line" d="M46 48v126h284"/>
<polyline class="d-sig" points="46,158 102,140 156,110 212,92 268,66 320,58"/>
<polyline class="d-amb" points="46,166 102,158 156,148 212,138 268,136 320,134" stroke-dasharray="4 3"/>
<circle cx="268" cy="66" r="3.5" class="d-fill-sig"/>
<text class="d-txt-sig" x="224" y="60">RPM / RPD QUOTA</text>
<text class="d-txt-amb" x="210" y="128">TPM CEILING</text>
<text class="d-txt-sig" x="20" y="212">HARD CAP: $0.00</text>
<text class="d-txt-muted" x="340" y="212" text-anchor="end">API TIERS</text>
</svg>"""
    if "died" in slug or "lock-in" in slug:
        return """<svg viewBox="0 0 360 225" fill="none" aria-hidden="true">
<path class="d-line" d="M18 32h324M18 195h324" stroke-opacity=".5"/>
<text class="d-txt-muted" x="20" y="24">SUNSET FAULT TREE // PORTABILITY</text>
<rect class="d-panel" x="22" y="54" width="96" height="38"/><text class="d-txt" x="70" y="77" text-anchor="middle">VENDOR FREE</text>
<rect x="138" y="54" width="92" height="38" stroke="var(--red)" fill="var(--red-soft)"/><text class="d-txt-red" x="184" y="77" text-anchor="middle">DEPRECATED</text>
<rect x="250" y="54" width="88" height="38" stroke="var(--signal)" fill="var(--signal-soft)"/><text class="d-txt-sig" x="294" y="77" text-anchor="middle">PORTABLE</text>
<path class="d-red" d="M118 73h20"/>
<path class="d-sig" d="M230 73h20"/>
<rect class="d-panel" x="22" y="124" width="316" height="44"/>
<text class="d-txt-muted" x="36" y="143">MITIGATION LAYER</text>
<text class="d-txt" x="36" y="159">STANDARD POSTGRES · S3 API · DOCKERFILE</text>
<text class="d-txt-red" x="20" y="212">ZERO LOCK-IN</text>
<text class="d-txt-muted" x="340" y="212" text-anchor="end">EXIT PROTOCOL</text>
</svg>"""
    if "no-card" in slug or "card-required" in slug:
        return """<svg viewBox="0 0 360 225" fill="none" aria-hidden="true">
<path class="d-line" d="M18 32h324M18 195h324" stroke-opacity=".5"/>
<text class="d-txt-muted" x="20" y="24">BILLING RISK GATE // HARD VS SOFT CAP</text>
<rect x="22" y="52" width="146" height="114" stroke="var(--signal)" fill="var(--signal-soft)"/>
<text class="d-txt-sig" x="34" y="76">NO CARD GATE</text>
<text class="d-txt" x="34" y="104">QUOTA EXHAUSTED</text>
<text class="d-txt-sig" x="34" y="126">-&gt; 429 / PAUSE</text>
<text class="d-txt-muted" x="34" y="150">BILL: $0.00 MAX</text>
<rect x="192" y="52" width="146" height="114" stroke="var(--amber)" fill="var(--amber-soft)"/>
<text class="d-txt-amb" x="204" y="76">CARD ON FILE</text>
<text class="d-txt" x="204" y="104">QUOTA EXHAUSTED</text>
<text class="d-txt-amb" x="204" y="126">-&gt; OVERAGE RATE</text>
<text class="d-txt-muted" x="204" y="150">BILL: UNBOUNDED</text>
<text class="d-txt-sig" x="20" y="212">SAFER DEFAULT</text>
<text class="d-txt-muted" x="340" y="212" text-anchor="end">CARD AUDIT</text>
</svg>"""
    if "self-hosted" in slug or "open-source" in slug:
        return """<svg viewBox="0 0 360 225" fill="none" aria-hidden="true">
<path class="d-line" d="M18 32h324M18 195h324" stroke-opacity=".5"/>
<text class="d-txt-muted" x="20" y="24">HOSTED SAAS VS SELF-HOSTED CORE</text>
<rect class="d-panel" x="22" y="52" width="144" height="114"/>
<text class="d-txt" x="34" y="76">MANAGED $0</text>
<path class="d-line" d="M34 92h116M34 112h96M34 132h108"/>
<text class="d-txt-sig" x="34" y="152">0 OPS / SEAT CAPS</text>
<rect class="d-panel" x="194" y="52" width="144" height="114"/>
<text class="d-txt" x="206" y="76">SELF-HOSTED</text>
<path class="d-line" d="M206 92h116M206 112h96M206 132h108"/>
<text class="d-txt-amb" x="206" y="152">VPS COST / NO CAPS</text>
<text class="d-txt-muted" x="20" y="212">TRADE-OFF MATRIX</text>
<text class="d-txt-muted" x="340" y="212" text-anchor="end">INFRASTRUCTURE</text>
</svg>"""
    return """<svg viewBox="0 0 360 225" fill="none" aria-hidden="true">
<path class="d-line" d="M18 32h324M18 195h324" stroke-opacity=".5"/>
<text class="d-txt-muted" x="20" y="24">VERIFICATION TELEMETRY // LOG</text>
<rect class="d-panel" x="22" y="50" width="316" height="122"/>
<path class="d-line" d="M22 80h316M22 110h316M22 140h316"/>
<text class="d-txt-sig" x="36" y="69">[OK] PRICING SNAPSHOT CAPTURED</text>
<text class="d-txt" x="36" y="99">[DIFF] QUOTA NUMBERS MATCHED</text>
<text class="d-txt-amb" x="36" y="129">[WARN] THRESHOLD MONITORED</text>
<text class="d-txt-muted" x="36" y="159">[SYNC] DAILY CADENCE</text>
<text class="d-txt-muted" x="20" y="212">AUTOMATED AUDIT</text>
</svg>"""


def _read_diagram(r: dict) -> str:
    if r.get("post"):
        return _post_diagram({"slug": r.get("slug", "")})
    if r.get("vs"):
        a, b = r["tools"]
        return (f'<svg viewBox="0 0 360 225" fill="none" aria-hidden="true">'
                f'<path class="d-line" d="M18 32h324M18 195h324" stroke-opacity=".5"/>'
                f'<text class="d-txt-muted" x="20" y="24">HEAD-TO-HEAD // FREE TIER</text>'
                f'<rect class="d-panel" x="22" y="54" width="132" height="114"/>'
                f'<text class="d-txt" x="34" y="80">{e(a["name"][:14].upper())}</text>'
                f'<text class="d-txt-sig" x="34" y="112">{"NO CARD" if a.get("card_required") is False else "CARD CHECK"}</text>'
                f'<rect class="d-panel" x="206" y="54" width="132" height="114"/>'
                f'<text class="d-txt" x="218" y="80">{e(b["name"][:14].upper())}</text>'
                f'<text class="d-txt-sig" x="218" y="112">{"NO CARD" if b.get("card_required") is False else "CARD CHECK"}</text>'
                f'<rect x="164" y="95" width="32" height="32" fill="var(--btn)"/>'
                f'<text x="180" y="115" text-anchor="middle" font-family="var(--mono)" font-size="11" font-weight="700" fill="var(--btn-ink)">VS</text>'
                f'</svg>')
    if r.get("grave"):
        return GRAVE_ART
    cat_label = (r.get("cat") or "INDEX").replace("-", " ").upper()[:22]
    count = r.get("count", "")
    return (f'<svg viewBox="0 0 360 225" fill="none" aria-hidden="true">'
            f'<path class="d-line" d="M18 32h324M18 195h324" stroke-opacity=".5"/>'
            f'<text class="d-txt-muted" x="20" y="24">CATEGORY GUIDE // {e(cat_label)}</text>'
            f'<rect class="d-panel" x="22" y="52" width="316" height="120"/>'
            f'<path class="d-line" d="M22 86h316M22 120h316M22 154h316"/>'
            f'<text class="d-txt-sig" x="36" y="73">VERIFIED FREE LIMITS</text>'
            f'<text class="d-txt" x="36" y="107">SIDE-BY-SIDE QUOTA MATRIX</text>'
            f'<text class="d-txt-muted" x="36" y="141">NO-CARD FILTERED PICKS</text>'
            f'<text class="d-txt-muted" x="20" y="212">{e(str(count))} LISTED TOOLS</text>'
            f'</svg>')


# Logos for the home brand band: (tool slug, Simple Icons slug). Rows of eight, colours mixed.
BRAND_BAND = (
    ("supabase", "supabase"), ("github-pages", "github"), ("figma", "figma"), ("discord", "discord"),
    ("cloudflare-workers", "cloudflare"), ("vercel", "vercel"), ("mongodb-atlas", "mongodb"), ("netlify", "netlify"),
    ("firebase-firestore", "firebase"), ("google-gemini-api", "googlegemini"), ("neon", "neon"), ("sentry", "sentry"),
    ("postman", "postman"), ("redis-cloud", "redis"), ("clerk", "clerk"), ("gitlab-ci-cd", "gitlab"),
    ("hugging-face-inference-providers", "huggingface"), ("render", "render"), ("auth0", "auth0"), ("posthog", "posthog"),
    ("mistral-ai", "mistralai"), ("notion", "notion"), ("grafana-cloud", "grafana"), ("replit", "replit"),
)
BRAND_DARK = {"github", "vercel", "render", "sentry", "notion", "posthog", "resend", "deno", "circleci", "codesandbox", "betterstack", "koyeb"}


class Site:
    def __init__(self, categories: list[dict], status: dict, cfg: dict, base: str | None = None):
        self.categories = categories
        self.status = status
        self.cfg = cfg
        self.url = cfg["site"]["url"].rstrip("/")
        self.base = base if base is not None else "/" + self.url.split("/", 3)[3] if self.url.count("/") > 2 else ""
        self.author = cfg["author"]
        self.tools = [t for c in categories for t in c["tools"]]
        self.by_slug = {t["slug"]: t for t in self.tools}
        self.changes = load_changes()
        self.graveyard = load_graveyard()
        self.pages: list[tuple[str, str]] = []
        self.now = now_utc()
        self.stats = summary(categories, status)
        self.posts = self._load_posts()
        self.compares = self._load_compares()
        self.cat_names = {c["slug"]: c["name"] for c in categories}
        self.cat_color = {c["slug"]: PALETTE[i % len(PALETTE)] for i, c in enumerate(categories)}
        checks = cfg["checks"]
        self.run_every = int(checks.get("every_hours", 6))
        self.run_minute = int(checks.get("cron_minute", 23))
        self.checks_per_day = max(1, 24 // (self.run_every * checks["shards"]))

    # --- helpers ------------------------------------------------------------------------------
    def href(self, path: str) -> str:
        return f"{self.base}{path}"

    def abs(self, path: str) -> str:
        return f"{self.url}{path}"

    def st(self, tool: dict) -> dict:
        return self.status["tools"].get(tool["slug"], {})

    def _content_html(self, md: str) -> str:
        return to_html(md).replace('href="/', f'href="{self.base}/')

    def _load_posts(self) -> list[dict]:
        posts = []
        for path in sorted(BLOG.glob("*.md"), reverse=True) if BLOG.exists() else []:
            meta, body = split_front_matter(path.read_text())
            d_str = _date_str(meta.get("date"))
            default_kind = "weekly" if "weekly-report" in path.stem else "guide"
            kind = str(meta.get("kind") or default_kind).lower()
            tags = meta.get("tags") or []
            if not isinstance(tags, list):
                tags = [str(tags)]
            posts.append({"slug": path.stem, "title": str(meta.get("title") or path.stem), "date": d_str,
                          "kind": kind, "tags": [str(t) for t in tags],
                          "description": str(meta.get("description") or ""), "body": body})
        return sorted(posts, key=lambda p: p["date"], reverse=True)

    def _load_compares(self) -> list[dict]:
        out = []
        for path in sorted(COMPARE.glob("*.md")) if COMPARE.exists() else []:
            meta, body = split_front_matter(path.read_text())
            if meta.get("a") in self.by_slug and meta.get("b") in self.by_slug:
                out.append({"slug": path.stem, "title": str(meta.get("title") or path.stem),
                            "date": _date_str(meta.get("date")),
                            "description": str(meta.get("description") or ""), "a": meta["a"], "b": meta["b"],
                            "category": str(meta.get("category") or ""), "body": body})
        return sorted(out, key=lambda c: c["date"], reverse=True)

    def guide(self, cat: dict) -> tuple[dict, str]:
        path = GUIDES / f"{cat['slug']}.md"
        return split_front_matter(path.read_text()) if path.exists() else ({}, "")

    def person(self) -> dict:
        a = self.author
        return {"@type": "Person", "name": a["name"], "url": a["url"], "sameAs": a.get("same_as", []),
                "description": " ".join(a.get("bio", "").split())}

    def brand(self, tool: dict) -> str:
        """Monochrome brand mark: Simple Icons SVG when known, otherwise the site's favicon."""
        fav = f"https://www.google.com/s2/favicons?domain={domain(tool['url'])}&amp;sz=128"
        si = POPULAR.get(tool["slug"])
        src, kind = (f"https://cdn.simpleicons.org/{si}", "si") if si else (fav, "fav")
        return (f'<img class="bm {kind}" src="{src}" data-fb="{fav}" alt="" loading="lazy" width="32" height="32" '
                f'onerror="if(this.dataset.fb&&!this.classList.contains(\'fav\')){{this.classList.replace(\'si\',\'fav\');this.src=this.dataset.fb.replace(/&amp;/g,\'&\')}}else{{this.remove()}}">')

    def float_stack(self, cards: list[dict]) -> str:
        """Up to three floating cards of real page content for the header band (tilt, float, fan out on hover)."""
        out = []
        for i, c in enumerate(cards[:3]):
            out.append(
                f'<a class="pg-float pg-f{i}" href="{self.href(c["href"])}" tabindex="-1">'
                f'<span class="pf-top">{c.get("badge", "")}<span class="pf-meta mono">{e(c.get("meta", ""))}</span></span>'
                f'<strong>{e(c["title"])}</strong>'
                + (f'<span class="pf-dek">{e(c["dek"])}</span>' if c.get("dek") else "")
                + (f'<span class="pf-foot mono {c.get("foot_cls", "")}">{e(c["foot"])}</span>' if c.get("foot") else "")
                + '</a>')
        return f'<div class="pg-stack">{"".join(out)}</div>' if out else ""

    def tool_float(self, t: dict) -> dict:
        st = self.st(t)
        first = re.split(r"(?<=[.;])\s", t["free_tier"])[0].rstrip(".;")
        return {"href": f"/tool/{t['slug']}/", "badge": self.logo(t, "sm"), "meta": domain(t["url"]), "title": t["name"],
                "dek": first, "foot": ("No card · " if t.get("card_required") is False else "") + STATE_TEXT[tool_state(st)],
                "foot_cls": "is-ok"}

    def cat_tone(self, slug: str) -> tuple:
        i = next((k for k, c in enumerate(self.categories) if c["slug"] == slug), 0)
        return TONES[TONE_ORDER[i % len(TONE_ORDER)]]

    def tool_tone(self, tool: dict) -> tuple:
        b1, b2, b3, bg = self.cat_tone(tool["category"])
        brand = BRAND_HEX.get(POPULAR.get(tool["slug"], ""), "")
        lead = brand if brand and _vivid(brand) else _hue_hex(tool["slug"])
        return (lead, b2, b1, bg)

    def logo(self, tool: dict, size: str = "") -> str:
        d = domain(tool["url"])
        return (f'<span class="logo {size}" data-l="{e(tool["name"][:1].upper())}" aria-hidden="true">'
                f'<img src="https://www.google.com/s2/favicons?domain={e(d)}&amp;sz=64" alt="" width="64" height="64" '
                f'loading="lazy" decoding="async" onerror="this.remove()"></span>')

    def cat_tile(self, slug: str, size: str = "") -> str:
        return f'<span class="cat-ico {size}" aria-hidden="true">{cat_icon(slug)}</span>'

    # --- page shell ---------------------------------------------------------------------------
    def write(self, path: str, body: str, *, title: str, description: str, jsonld: list | None = None,
              lastmod: str | None = None, noindex: bool = False, hero: str = "", bare: bool = False) -> None:
        if not bare:
            body = f'<div class="wrap page narrow">{body}</div>'
        target = OUT / path.lstrip("/")
        if path.endswith("/"):
            target = target / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.layout(path, body, title, description, jsonld or [], noindex, hero))
        if not noindex:
            self.pages.append((path, (lastmod or self.now.strftime("%Y-%m-%d"))[:10]))

    def page_hero(self, title: str, lead: str = "", crumbs: list[tuple[str, str]] | None = None, extra: str = "",
                  icon_html: str = "", ghost: str = "", art: str = "", tone: str | tuple = "cobalt",
                  seed: str = "") -> str:
        trail = ""
        if crumbs:
            parts = [f'<a href="{self.href(p)}">{e(n)}</a>' for p, n in crumbs]
            trail = f'<p class="crumbs">{" <span>/</span> ".join(parts)}</p>'
        copy_html = (f'{trail}<div class="title-row">{icon_html}<h1 class="pg-title" data-split>{title}</h1></div>'
                     + (f'<p class="pg-lede">{lead}</p>' if lead else "") + extra)
        art_html = (f'<div class="pg-art{" has-stack" if "pg-stack" in art else ""}"'
                    f'{"" if "pg-stack" in art else " aria-hidden=\"true\""}>{art}</div>') if art else ""
        b1, b2, b3, bg = TONES[tone] if isinstance(tone, str) else tone
        variant = zlib.crc32((seed or title).encode()) % 3
        band = f"--b1:{b1};--b2:{b2};--b3:{b3};--band:{bg}"
        return (f'<section class="pg-hero"><div class="pg-hero-in pg-v{variant}" style="{band}">'
                f'<div class="pg-band-bg" aria-hidden="true"><i></i><i></i><i></i></div>'
                f'<div class="dz-reel-grid-lines" aria-hidden="true"></div><div class="dz-reel-spot" aria-hidden="true"></div>'
                f'<div class="pg-grid-wrap"><div class="pg-copy">{copy_html}</div>{art_html}</div></div></section>')

    def layout(self, path: str, body: str, title: str, description: str, jsonld: list, noindex: bool, hero: str) -> str:
        site, a = self.cfg["site"], self.author
        canonical = self.abs(path)
        verification = self.cfg.get("seo", {}).get("google_site_verification")
        ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": site["name"], "url": self.url + "/",
               "description": site["description"], "inLanguage": site.get("language", "en"),
               "author": self.person(), "publisher": self.person()}] + jsonld
        nav = [("/tools/", "Directory"), ("/blog/", "Writing"), ("/compare/", "Comparisons"),
               ("/graveyard/", "Graveyard"), ("/changes/", "Changelog"), ("/about/", "Methodology")]
        nav_html = "".join(f'<a href="{self.href(p)}"{" aria-current=page" if p == path else ""}>{n}</a>' for p, n in nav)
        og = (f'<meta property="og:image" content="{self.abs("/assets/og.png")}">'
              f'<meta name="twitter:image" content="{self.abs("/assets/og.png")}">'
              if (ASSETS / "og.png").exists() else "")
        v = ASSET_VERSION
        return f"""<!doctype html>
<html lang="{site.get('language', 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="author" content="{e(a['name'])}">
<meta name="theme-color" content="#111111" media="(prefers-color-scheme: dark)"><meta name="theme-color" content="#f3f1eb" media="(prefers-color-scheme: light)"><meta name="color-scheme" content="dark light">
{'<meta name="robots" content="noindex">' if noindex else '<meta name="robots" content="index, follow, max-image-preview:large">'}
{f'<meta name="google-site-verification" content="{e(verification)}">' if verification else ''}
<link rel="canonical" href="{canonical}">
<link rel="alternate" type="application/rss+xml" title="{e(site['name'])}" href="{self.abs('/feed.xml')}">
<link rel="icon" href="{self.href('/assets/favicon.svg')}" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="preconnect" href="https://www.google.com">
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="{self.href('/assets/style.css')}?v={v}">
<script>(function(d){{try{{var t=localStorage.getItem('theme')}}catch(e){{}}d.dataset.theme=t||'light'}})(document.documentElement)</script>
<script>(function(d){{if(!matchMedia('(prefers-reduced-motion: reduce)').matches&&'IntersectionObserver' in window){{d.classList.add('mo-on');setTimeout(function(){{if(!window.__mo)d.classList.add('mo-done')}},3500)}}}})(document.documentElement)</script>
<meta property="og:type" content="website">
<meta property="og:site_name" content="{e(site['name'])}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{canonical}">
{og}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:creator" content="@{e(a.get('twitter', 'SaiDixitNaidu'))}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")}</script>
</head>
<body data-base="{self.base}"{' class="is-home"' if path == "/" else ""}>
<div class="scroll-progress" aria-hidden="true"></div>
<div class="loadbar" aria-hidden="true"></div>
<div class="arch-guides" aria-hidden="true"><span></span><span></span><span></span><span></span></div>
<header class="topbar" id="navigation"><nav class="wrap nav" aria-label="Main">
<a class="brand" href="{self.href('/')}">freedevtools</a>
<div class="links">{nav_html}</div>
<div class="nav-actions">
<button class="nav-search" type="button" data-cmdk aria-label="Search">{icon("search", 14, 1.8)}<span>Search</span><kbd>⌘K</kbd></button>
<button class="theme" type="button" data-theme-toggle aria-label="Switch light or dark theme"><span class="i-sun">{icon("sun", 15, 1.8)}</span><span class="i-moon">{icon("moon", 15, 1.8)}</span></button>
</div>
</nav></header>
{hero}
<main>
{body}
</main>
<footer class="dz-foot"><div class="wrap">
<div class="dz-foot-wordmark" data-letters>freedevtools</div>
<div class="dz-foot-blocks">
<div class="dz-foot-block"><p class="muted">From $0 to production.</p><a href="{self.href('/tools/')}">Explore {len(self.tools)} tools</a></div>
<div class="dz-foot-block"><p class="muted">Or compare plans</p><a href="{self.href('/compare/')}">Side-by-side comparisons</a></div>
</div>
<div class="dz-foot-bottom">
<div class="dz-foot-rule"><span>Verified {self.checks_per_day}× daily</span><i></i><span class="mono">{self.now.year}</span></div>
<div class="dz-foot-links">
<nav><a href="{self.href('/tools/')}">Directory</a><a href="{self.href('/compare/')}">Comparisons</a><a href="{self.href('/graveyard/')}">Graveyard</a><a href="{self.href('/about/')}">Methodology</a></nav>
<a href="#navigation" class="dz-top">Back to top</a>
</div>
</div>
</div></footer>
<div class="cmdk" id="cmdk" hidden><div class="cmdk-backdrop" data-close></div>
<div class="cmdk-panel ticks" role="dialog" aria-modal="true" aria-label="Search">
<label class="cmdk-input">{icon("search", 18, 2)}<input id="cmdk-q" type="text" placeholder="Search {len(self.tools)} tools, writing, comparisons or &quot;no card&quot;…" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="cmdk-list"><kbd>esc</kbd></label>
<ul class="cmdk-list" id="cmdk-list" role="listbox"></ul>
<div class="cmdk-foot mono"><span><kbd>↑</kbd><kbd>↓</kbd> move</span><span><kbd>↵</kbd> open</span><span><kbd>esc</kbd> close</span></div>
</div></div>
<script src="{self.href('/assets/motion.js')}?v={v}" defer></script>
</body>
</html>
"""

    # --- building blocks ----------------------------------------------------------------------
    def status_tag(self, tool: dict, long: bool = False) -> str:
        st = self.st(tool)
        state = tool_state(st)
        text = STATE_TEXT[state]
        if state == "verified" and st.get("verified") and long:
            text = f"Verified {short_date(st['verified'])}"
        mark = icon("check", 11, 2.5) if state == "verified" else "<i></i>"
        return f'<span class="status {state}">{mark}{e(text)}</span>'

    def card(self, tool: dict, i: int = 0) -> str:
        st = self.st(tool)
        state = tool_state(st)
        card = tool.get("card_required")
        card_attr = "yes" if card is True else "no" if card is False else "unknown"
        tags = tool.get("tags") or []
        search = " ".join([tool["name"], tool["description"], tool["free_tier"], " ".join(tags),
                           self.cat_names.get(tool["category"], ""),
                           "no card no credit card" if card is False else ""]).lower()
        pay = {True: '<span class="c-card is-req"><i></i>Card req.</span>', False: '<span class="c-card is-no"><i></i>No card</span>'}.get(card, "")
        pill = self.status_tag(tool) if state in ("verified", "review", "dead") else ""
        tool_href = self.href("/tool/" + tool["slug"] + "/")
        cat_name = self.cat_names.get(tool["category"], tool["category"])
        return (f'<article class="card ticks" style="--i:{min(i, 11)}" data-slug="{e(tool["slug"])}" data-name="{e(tool["name"])}" '
                f'data-cat="{e(tool["category"])}" data-cat-name="{e(cat_name)}" '
                f'data-tags="{e(",".join(t.lower() for t in tags))}" data-search="{e(search)}" '
                f'data-card="{card_attr}" data-state="{state}" data-free="{e(tool["free_tier"])}" data-url="{e(tool["url"])}">'
                f'<a class="c-link" href="{tool_href}">'
                f'<span class="c-top">{self.logo(tool)}<span class="c-name"><strong>{e(tool["name"])}</strong>'
                f'<small>{e(domain(tool["url"]))}</small></span>{pill}</span>'
                f'<span class="c-free">{e(tool["free_tier"])}</span></a>'
                f'<span class="c-foot">{pay}'
                f'<span class="c-acts">'
                f'<button class="c-mini" type="button" data-copy-free title="Copy free tier summary">Copy</button>'
                f'<button class="c-mini" type="button" data-stack-toggle title="Add to $0 Stack">+ Stack</button>'
                f'</span>'
                f'<a class="c-go" href="{tool_href}">Details {icon("arrow", 12)}</a></span></article>')

    def cat_card(self, t: dict, i: int) -> str:
        st = self.st(t)
        state = tool_state(st)
        card = t.get("card_required")
        pay = {True: '<span class="c-card is-req"><i></i>Card required</span>',
               False: '<span class="c-card is-no"><i></i>No card</span>'}.get(card, '<span class="c-card"><i></i>Not stated</span>')
        pill = self.status_tag(t) if state in ("verified", "review", "dead") else ""
        return (f'<a class="cc rv" style="--i:{min(i, 6)}" href="{self.href("/tool/" + t["slug"] + "/")}">'
                f'<span class="cc-rank mono">{i + 1:02d}</span>'
                f'<span class="cc-top">{self.logo(t)}<span class="cc-name"><b>{e(t["name"])}</b>'
                f'<small class="mono">{e(domain(t["url"]))}</small></span></span>'
                f'<span class="cc-free">{e(t["free_tier"])}</span>'
                f'<span class="cc-foot">{pay}{pill}<span class="cc-go">Details {icon("arrow", 12)}</span></span></a>')

    def grid(self, cat: dict, tools: list[dict] | None = None, heading: str | None = None, link: bool = True) -> str:
        tools = tools if tools is not None else cat["tools"]
        more = (f'<a class="more" href="{self.href("/category/" + cat["slug"] + "/")}">Best free {e(cat["name"].lower())} {icon("arrow", 13)}</a>'
                if link else "")
        return (f'<section class="group rv" id="{cat["slug"]}"><div class="group-head"><h2>{e(heading or cat["name"])}</h2>'
                f'<span class="count">{len(tools)}</span>{more}</div>'
                f'<div class="cards">{"".join(self.card(t, i) for i, t in enumerate(tools))}</div></section>')

    def change_list(self, events: list[dict], limit: int | None = None) -> str:
        """Timeline of free-plan changes: date rail, before -> after diff and the quoted pricing-page line."""
        items = []
        for ev in events:
            if ev["type"] not in EVENT_LABELS:
                continue
            tool = self.by_slug.get(ev["slug"])
            target = "/graveyard/" if ev["type"] == "removed" or not tool else f"/tool/{ev['slug']}/"
            logo = self.logo(tool, "sm") if tool else ""
            d_str = _date_str(ev.get("date"))
            if ev.get("old") and ev.get("new"):
                detail = (f'<div class="tl-diff"><p class="tl-old"><i aria-hidden="true">−</i><span>{e(ev["old"])}</span></p>'
                          f'<p class="tl-new"><i aria-hidden="true">+</i><span>{e(ev["new"])}</span></p></div>')
            elif ev.get("new"):
                detail = f'<p class="tl-now">Now: {e(ev["new"])}</p>'
            else:
                detail = ""
            if ev.get("evidence"):
                src = domain(tool["pricing_url"]) if tool and tool.get("pricing_url") else "the pricing page"
                detail += (f'<figure class="tl-quote"><blockquote>{e(" ".join(ev["evidence"].split()))}</blockquote>'
                           f'<figcaption class="mono">Quoted from {e(src)}</figcaption></figure>')
            items.append(f'<li class="tl-item rv ev-{ev["type"]}" style="--i:{min(len(items), 6)}">'
                         f'<time class="tl-date mono">{e(_short(d_str) or d_str)}</time>'
                         f'<div class="tl-card"><div class="tl-head">{logo}<a href="{self.href(target)}">{e(ev["name"])}</a>'
                         f'<span class="ev {ev["type"]}">{EVENT_LABELS[ev["type"]]}</span></div>{detail}</div></li>')
            if limit and len(items) >= limit:
                break
        return f'<ol class="tl">{"".join(items)}</ol>' if items else ""

    def _snapshot_lines(self, slug: str, limit: int = 7) -> list[str]:
        path = DATA / "snapshots" / f"{slug}.txt"
        if not path.exists():
            return []
        lines = [ln.strip() for ln in path.read_text().splitlines()[1:] if 8 <= len(ln.strip()) <= 64]
        useful = [ln for ln in lines if re.search(r"\d|free", ln, re.I)]
        return useful[:limit]

    _FREE_HEAD = re.compile(r"^(free|hobby|free plan|free tier|free forever|spark|sandbox|personal|community|developer free)\b.{0,18}$", re.I)
    _PAID_HEAD = re.compile(r"^(pro|team|teams|business|enterprise|scale|growth|plus|premium|launch|startup)\b.{0,14}$", re.I)
    _NOISE = re.compile(r"licen[cs]e|sponsor|pull request|github|open[- ]source|issues|\bstars?\b|\bfork|copyright|cookie|privacy|terms", re.I)
    _SKIP = re.compile(r"^(start|get started|sign ?up|try|contact|learn more|see |choose|buy|upgrade)", re.I)

    def _free_block(self, slug: str) -> tuple[list[str], str]:
        """The free plan's own lines from the stored pricing page text, plus the first paid price after it."""
        path = DATA / "snapshots" / f"{slug}.txt"
        if not path.exists():
            return [], ""
        lines = [ln.strip() for ln in path.read_text().splitlines()[1:] if ln.strip()]
        start = next((i for i, ln in enumerate(lines) if self._FREE_HEAD.match(ln)), None)
        if start is None:
            return [], ""
        got, price = [], ""
        for ln in lines[start + 1:start + 40]:
            m = re.match(r"^\$\s?(\d[\d,.]*)", ln)
            if m and float(m.group(1).replace(",", "") or 0) > 0:
                price = f"${m.group(1)}"
                break
            if self._PAID_HEAD.match(ln) and got:
                break
            if self._SKIP.match(ln) or self._NOISE.search(ln) or not (6 <= len(ln) <= 90) or ln in got:
                continue
            got.append(ln)
            if len(got) >= 12:
                break
        limits = sum(1 for ln in got if re.search(r"\d|unlimited", ln, re.I))
        return (got if len(got) >= 3 and limits >= 2 else []), price

    @staticmethod
    def read_time(text: str) -> int:
        return max(2, round(len(text.split()) / 200) + 1)

    def reads(self) -> list[dict]:
        out = []
        for c in self.compares:
            a, b = self.by_slug[c["a"]], self.by_slug[c["b"]]
            dek = _two_sentences(c["body"])
            out.append({"kind": "Compare", "title": f"{a['name']} vs {b['name']}: which free plan is better?",
                        "dek": dek, "url": f"/compare/{c['slug']}/", "date": c["date"], "mins": self.read_time(c["body"]),
                        "tools": [a, b], "vs": True})
        month = self.now.strftime("%B %Y")
        for cat in self.categories:
            meta, md = self.guide(cat)
            out.append({"kind": "Guide", "title": meta.get("title") or f"Best free {cat['name'].lower()} for developers ({month})",
                        "dek": cat["description"], "url": f"/category/{cat['slug']}/",
                        "date": _date_str(meta.get("updated")) or _date_str(self.stats.get("last_run"))[:10],
                        "mins": self.read_time(md + " ".join(t["free_tier"] for t in cat["tools"])),
                        "tools": cat["tools"][:3], "cat": cat["slug"], "count": len(cat["tools"])})
        if self.graveyard:
            out.append({"kind": "Story", "title": f"The Free Tier Graveyard: {len(self.graveyard)} free plans that disappeared",
                        "dek": "Heroku, PlanetScale and more: when each free plan ended, why, and what developers moved to.",
                        "url": "/graveyard/", "date": _date_str(self.graveyard[0].get("date")),
                        "mins": self.read_time(" ".join(g["what_happened"] for g in self.graveyard)),
                        "tools": [], "grave": True})
        for p in self.posts:
            pk = p.get("kind", "guide")
            kind = "Report" if pk in ("weekly", "report") else "Deep dive" if pk == "deep-dive" else "Guide"
            out.append({"kind": kind, "title": p["title"], "dek": p["description"] or _two_sentences(p["body"]),
                        "url": f"/blog/{p['slug']}/", "date": p["date"], "mins": self.read_time(p["body"]),
                        "tools": [], "post": True, "slug": p["slug"]})
        rank = {"Compare": 0, "Deep dive": 1, "Story": 1, "Report": 2, "Guide": 3}

        def sort_key(r):
            digits = re.sub(r"\D", "", _date_str(r.get("date")))[:8]
            return (rank.get(r["kind"], 3), -int(digits or "0"))

        return sorted(out, key=sort_key)

    def _writing_row(self, item: dict, diagram_svg: str, *, extra_attrs: str = "", tags_html: str = "") -> str:
        when = _short(item.get("date")) or _date_str(item.get("date"))
        return (f'<article class="writing-row"{extra_attrs}>'
                f'<a class="diagram-frame ticks" href="{self.href(item["url"])}" tabindex="-1" aria-hidden="true">{diagram_svg}</a>'
                f'<div class="w-copy">'
                f'<div class="w-meta"><span class="w-kind">{e(item["kind"])}</span>'
                f'<span>{e(when)}</span><span>{item["mins"]} min read</span></div>'
                f'<a class="w-title" href="{self.href(item["url"])}">{e(item["title"])} ↗</a>'
                f'<p class="w-dek">{e(item["dek"])}</p>'
                + (f'<div class="w-tags">{tags_html}</div>' if tags_html else "")
                + '</div></article>')

    def ow_cover(self, r: dict, bg: str) -> str:
        if r.get("vs"):
            a, b = r["tools"]
            art = f'<span class="oc-pair"><span class="oc-chip">{self.brand(a)}</span><i>vs</i><span class="oc-chip">{self.brand(b)}</span></span>'
        elif r.get("grave"):
            art = '<span class="oc-rip">RIP</span>'
        elif r.get("cat"):
            art = (f'<span class="oc-ico">{cat_icon(r["cat"], 38)}</span>'
                   f'<span class="oc-stack">{"".join(f"<span class=oc-chip>{self.brand(t)}</span>" for t in r["tools"])}</span>')
        else:
            head = re.split(r"[:(]| in 20\d\d| \u2014 ", r["title"])[0].strip()
            words = head.split()
            head = " ".join(words[:6]) + ("…" if len(words) > 6 else "")
            art = f'<span class="oc-word">{e(head)}</span>'
        return f'<span class="oc" style="--bg:{bg}" aria-hidden="true"><span class="oc-dots"></span>{art}</span>'

    def ow_card(self, r: dict, bg: str, big: bool = False) -> str:
        when = _short(r.get("date")) if r.get("date") else ""
        return (f'<a class="ow-card{" big" if big else ""} rv" href="{self.href(r["url"])}">{self.ow_cover(r, bg)}'
                f'<span class="ow-card-body"><span class="ow-card-meta"><span class="ow-tag">{e(r["kind"])}</span>'
                f'<span>{e(when)}{" · " if when else ""}{r["mins"]} min read</span></span>'
                f'<span class="ow-card-title">{e(r["title"])}</span><span class="ow-card-dek">{e(r["dek"])}</span>'
                f'<span class="ow-card-go">Read ↗</span></span></a>')

    def reads_page(self) -> None:
        items = self.reads()
        kinds = [("Compare", "Head-to-Head Comparisons"), ("Deep dive", "Deep Dives"), ("Guide", "Category Guides"),
                 ("Story", "Archives"), ("Report", "Weekly Reports")]
        secs = []
        for k, label in kinds:
            group = [r for r in items if r["kind"] == k]
            if group:
                rows = "".join(self.ow_card(r, "#f0f0ee") for r in group)
                secs.append(f'<section class="reads-sec"><div class="ow-sec-head"><h2 class="ow-serif" data-fill>{e(label)}<sup>({len(group):02d})</sup></h2></div>'
                            f'<div class="ow-cards">{rows}</div></section>')
        first = items[0] if items else None
        hero = self.ed_hero([("/", "Index")], ["Reads", f"{len(items)} pieces", "Kept current"],
                            "Comparisons, guides and deep dives", "Everything written about free developer plans, grouped by kind.", "",
                            self.index_band("rose", f"{len(items)} reads", "Head-to-head comparisons, category guides and weekly reports, each linked to the pricing pages it quotes.",
                                            [("#reads", "Browse all"), ("/compare/", "Comparisons")],
                                            {"href": first["url"], "kicker": f'Newest · {first["kind"]}', "title": first["title"], "dek": first["dek"]} if first else None))
        self.write("/reads/", '<div id="reads">' + "".join(secs) + "</div>", hero=hero, bare=False, title="Reads: free developer plan guides and comparisons",
                   description="Guides and side-by-side comparisons of free developer plans: hosting, databases, auth, AI APIs and more, kept current.")

    def timeline(self) -> str:
        dated = sorted(
            ((g, _date_str(g.get("date"))) for g in self.graveyard if g.get("date")),
            key=lambda pair: pair[1],
        )
        dated = [(g, d_str) for g, d_str in dated if re.match(r"^\d{4}", d_str)]
        if not dated:
            return ""
        start_year = min(int(d_str[:4]) for _, d_str in dated)
        end_year = max(int(d_str[:4]) for _, d_str in dated) + 1
        span = (end_year - start_year) * 12

        def x(d_str: str) -> float:
            parts = d_str.split("-")
            y = int(parts[0])
            m = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 1
            d = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 1
            return round(((y - start_year) * 12 + (m - 1) + d / 31) / span * 100, 2)

        years = "".join(f'<span style="left:{(y - start_year) * 12 / span * 100:.2f}%">{y}</span>' for y in range(start_year, end_year + 1))
        levels = ["up", "down", "up tall", "down tall"]
        pins = "".join(
            f'<a class="tl-pin {levels[i % 4]}{" edge-r" if x(d_str) > 82 else ""}{" edge-l" if x(d_str) < 10 else ""}" '
            f'style="--x:{x(d_str)}%;--i:{i}" href="{self.href("/graveyard/")}" title="{e(g["what_happened"])}">'
            f'<span class="tl-tag"><b>{e(g["name"])}</b><time class="mono">{e(_short(d_str) or d_str)}</time></span>'
            f'<span class="tl-stem"></span><span class="tl-dot"></span></a>'
            for i, (g, d_str) in enumerate(dated))
        return (f'<div class="tl ticks rv" role="img" aria-label="Timeline of removed free tiers, {start_year} to {end_year - 1}">'
                f'<div class="tl-track"><svg class="tl-line" viewBox="0 0 1000 4" preserveAspectRatio="none"><path d="M0 2H1000" pathLength="1"/></svg>'
                f'{pins}</div><div class="tl-years mono">{years}</div></div>')

    # --- homepage -----------------------------------------------------------------------------
    def home(self) -> None:
        s = self.stats
        arrow = icon("arrow", 14, 2)

        def key(t):
            st = self.st(t)
            return (bool(st.get("verified")), st.get("verified") or "", st.get("checked") or "")

        recent = sorted(self.tools, key=key, reverse=True)[:5]
        log_rows = "".join(
            f'<div class="diff-row"><i></i><b>{e(t["name"])}</b><span>{e(t["free_tier"][:42])}</span>'
            f'<time class="mono">{e(_short(self.st(t).get("verified") or self.st(t).get("checked")))}</time></div>'
            for t in recent)

        demo = next((t for t in self.tools if (self.st(t).get("audit") or {}).get("evidence")), None) \
            or self.by_slug.get("supabase") or (self.tools[0] if self.tools else None)
        if demo:
            demo_lines = self._snapshot_lines(demo["slug"]) or [demo["free_tier"]]
            nums = set(re.findall(r"\d[\d,.]*", demo["free_tier"]))

            def score(ln):
                shared = nums & set(re.findall(r"\d[\d,.]*", ln))
                return (len(shared), sum(len(n) for n in shared), bool(re.search(r"\d", ln)))

            quote = (self.st(demo).get("audit") or {}).get("evidence") or max(demo_lines, key=score)
            page_lines = "".join(f'<li{" class=hit" if ln in quote or quote in ln else ""}>{e(ln)}</li>' for ln in demo_lines)
            demo_pricing = demo["pricing_url"].split("//", 1)[-1].rstrip("/")
            demo_domain = domain(demo["pricing_url"])
        else:
            quote = "Free tier tracked daily"
            page_lines = '<li class="hit">Free tier verified daily</li>'
            demo_pricing = "example.com/pricing"
            demo_domain = "example.com"

        g1 = self.graveyard[0]["name"] if self.graveyard else "Deprecated plan"
        latest = self.graveyard[0] if self.graveyard else None
        announce = (f'<a class="announce" href="{self.href("/graveyard/")}"><span class="badge">GRAVEYARD</span>'
                    f'<span>{e(latest["name"])} ended its free plan · {e(_short(latest["date"]))}</span>{icon("arrow", 12)}</a>') if latest else ""

        # Featured Writing rows (top 4 posts)
        writing_rows = "".join(
            self._writing_row(
                {"kind": POST_KINDS.get(p.get("kind", "guide"), ("Guide", "green"))[0],
                 "title": p["title"],
                 "dek": p["description"] or _two_sentences(p["body"]),
                 "url": f"/blog/{p['slug']}/",
                 "date": p["date"],
                 "mins": self.read_time(p["body"])},
                _post_diagram(p),
                tags_html="".join(f'<span class="tag">{e(t)}</span>' for t in (p.get("tags") or [])[:3]),
            )
            for p in self.posts[:4]
        )

        # Selected comparisons strip (top 4)
        cmp_cells = "".join(
            f'<a class="cmp-cell" href="{self.href("/compare/" + c["slug"] + "/")}">'
            f'<span class="mono">COMPARE // {e(self.cat_names.get(c["category"], c["category"]))}</span>'
            f'<strong>{e(c["title"])}</strong>'
            f'<span class="mono">{icon("arrow", 12)} Read breakdown</span></a>'
            for c in self.compares[:4]
        )

        # 18 Categories architectural index
        cat_rows = "".join(
            f'<div class="cat-row"><span class="cat-num">{i + 1:02d}</span>'
            f'<div class="cat-info"><a href="{self.href("/category/" + c["slug"] + "/")}"><strong>{e(c["name"])}</strong></a>'
            f'<p>{e(c["description"])}</p></div>'
            f'<div class="cat-row-acts"><span class="mono">{len(c["tools"])} tools</span>'
            f'<a class="cat-jump" href="#{c["slug"]}">Directory ↓</a></div></div>'
            for i, c in enumerate(self.categories)
        )

        cat_pills = "".join(
            f'<a href="#{c["slug"]}" class="cat-pill"><i class="dot"></i><span>{e(c["name"])}</span><span class="mono">{len(c["tools"])}</span></a>'
            for c in self.categories
        )


        featured_slugs = ("vercel", "supabase", "cloudflare-workers", "groq", "resend")
        featured = [self.by_slug[x] for x in featured_slugs if x in self.by_slug]
        if len(featured) < 5:
            featured = (featured + [t for t in self.tools if t not in featured])[:5]

        def dz_card(t: dict, idx: int) -> str:
            cat_n = self.cat_names.get(t["category"], t["category"]).split(",")[0].split("&")[0].strip()
            card_note = "No card" if t.get("card_required") is False else "Card req." if t.get("card_required") is True else "Free tier"
            first = re.split(r"(?<=[.;])\s", t["free_tier"])[0].rstrip(".;")
            wide = " is-wide" if idx == 3 else ""
            if idx == 0:
                scene = (
                    f'<div class="dz-scene dz-sc-0"><div class="dz-beam"></div><div class="dz-grid-floor"></div>'
                    f'<span class="dz-media-tile">{self.brand(t)}</span>'
                    f'<span class="dz-float-pill mono"><i class="live-dot"></i> Hobby plan · $0/mo</span></div>'
                )
            elif idx == 1:
                scene = (
                    f'<div class="dz-scene dz-sc-1"><div class="dz-orb"></div>'
                    f'<div class="dz-glass-prism"><span class="dz-media-tile">{self.brand(t)}</span>'
                    f'<span class="mono">Postgres · 50K MAU</span></div></div>'
                )
            elif idx == 2:
                scene = (
                    f'<div class="dz-scene dz-sc-2">'
                    f'<div class="dz-ui-float"><div class="dz-ui-row">{self.brand(t)}'
                    f'<div><b>{e(t["name"])}</b><span class="mono">100k req / day</span></div>'
                    f'<strong class="dz-ui-price">$0</strong></div>'
                    f'<div class="dz-ui-bars"><i></i><i></i><i></i></div></div></div>'
                )
            elif idx == 3:
                bars = "".join(f'<i style="--h:{h}%;--k:{k}"></i>' for k, h in enumerate((30, 52, 41, 68, 85, 60, 92, 74, 55, 80, 46, 63, 38, 28)))
                scene = (
                    f'<div class="dz-scene dz-sc-3"><div class="dz-wave">{bars}</div>'
                    f'<span class="dz-media-tile">{self.brand(t)}</span>'
                    f'<span class="dz-float-pill mono">Free API · {card_note}</span></div>'
                )
            else:
                scene = (
                    f'<div class="dz-scene dz-sc-4">'
                    f'<div class="dz-paper-back"></div>'
                    f'<div class="dz-paper-front"><span class="dz-media-tile">{self.brand(t)}</span>'
                    f'<span class="mono">3,000 emails / mo · $0</span></div></div>'
                )
            return (
                f'<a class="dz-card{wide}" href="{self.href("/tool/" + t["slug"] + "/")}">'
                f'<div class="dz-media dz-curtain" aria-hidden="true">{scene}</div>'
                f'<h3>{e(t["name"])}</h3>'
                f'<p class="dz-dek">{e(first)}</p>'
                f'<p class="dz-meta">{e(cat_n)} · {card_note}</p>'
                f'</a>'
            )

        work_grid = "".join(dz_card(t, i) for i, t in enumerate(featured))

        first_cat = self.categories[0] if self.categories else None
        first_cat_name = first_cat["name"] if first_cat else "Catalog"
        cat_pills_btns = "".join(
            f'<a href="#{c["slug"]}" data-cat-select="{c["slug"]}" class="cat-pill{" on" if i == 0 else ""}">'
            f'<span>{e(c["name"])}</span><span class="cat-n mono">{len(c["tools"])}</span></a>'
            for i, c in enumerate(self.categories)
        ) + f'<a href="#tools" data-cat-select="all" class="cat-pill cat-pill-all"><span>All {s["tools"]}</span></a>'

        stack_preset_cards = "".join(
            f'<button type="button" class="s-preset" data-preset="{pid}">'
            f'<b>{e(pname)}</b><span class="mono">{e(pnote)}</span>'
            f'</button>'
            for pid, pname, pnote, _ in STACK_PRESETS
        )

        rd = self.reads()
        disp_items = [r for r in rd if r.get("vs")][:2] + ([
            {"kind": "Graveyard", "title": f"{latest['name']} ended its free plan",
             "dek": latest["what_happened"], "url": "/graveyard/", "date": latest.get("date"), "mins": 2, "grave": True}
        ] if latest else [])
        disp_html = "".join(self.ow_card(r, "") for r in disp_items)
        def _key(t: dict) -> tuple[str, str]:
            pat = r"\s+([A-Za-z][A-Za-z -]{2,28}?)(?=[,;.]| per | and | with |$)"
            m = (re.search(r"(\d[\d,.]*\s?(?:TB|GB|MB)|\d{1,3}(?:,\d{3})+|\d+[KM])" + pat, t["free_tier"])
                 or re.search(r"(\d[\d,.]*)" + pat, t["free_tier"]))
            return (m.group(1).strip(), m.group(2).strip()) if m else ("$0", "per month")
        reel_cards = "".join(
            f'<a class="dz-reel-card dz-reel-c{i}" href="{self.href("/tool/" + t["slug"] + "/")}">'
            f'<div class="dz-rc-top">{self.logo(t)}<span class="rc-name"><b>{e(t["name"])}</b><small class="mono">{e(domain(t["url"]))}</small></span></div>'
            f'<p class="rc-fig"><span>{e(_key(t)[0])}</span><small>{e(_key(t)[1])}</small></p>'
            f'<p class="rc-plan">{e(re.split(r"(?<=[.;])\s", t["free_tier"])[0].rstrip(".;"))}</p>'
            f'<span class="dz-rc-foot mono"><i class="live-dot"></i>{"No card · " if t.get("card_required") is False else ""}{e(STATE_TEXT[tool_state(self.st(t))])}</span>'
            f'</a>'
            for i, t in enumerate([self.by_slug[sl] for sl in ("vercel", "supabase", "cloudflare-workers") if sl in self.by_slug])
        )
        hero = f"""
<section class="dz-hero wrap">
<div class="dz-h1" aria-label="Every free tool for builders ships for $0">
<div class="dz-row dz-row-1"><span>Every free tool</span></div>
<div class="dz-row dz-row-2">
<span class="dz-r2-text">for builders</span>
<div class="dz-hero-thumb" aria-hidden="true"><div class="dz-prism"></div></div>
<ul class="dz-disciplines"><li>Hosting</li><li>Databases</li><li>AI &amp; Auth</li></ul>
</div>
<div class="dz-row dz-row-3">
<p class="dz-hero-blurb">freedevtools reads {s['tools']} official developer pricing pages {self.checks_per_day}× daily. No credit-card traps, no stale lists.</p>
<span class="dz-r3-text">ships for <span class="dz-zero">$0<svg viewBox="0 0 120 14" preserveAspectRatio="none" aria-hidden="true"><path d="M3 9 C 30 3, 70 3, 117 8"/></svg></span>.</span>
</div>
</div>
<div class="dz-showreel dz-curtain">
<div class="dz-reel-spot" aria-hidden="true"></div>
<div class="dz-reel-stage">{reel_cards}</div>
<p class="dz-reel-caption mono"><i class="live-dot"></i>Last check {e(stamp(s['last_run']))} · {s['verified']} plans quoted word for word</p>
</div>
</section>"""

        track_tabs_html = "".join(
            f'<button type="button" class="dz-tab{" on" if i == 0 else ""}" data-track-tab="{c["slug"]}">'
            f'<span>{e(c["name"])}</span><span class="dz-tab-n mono">{len(c["tools"])}</span></button>'
            for i, c in enumerate(self.categories)
        )
        track_data = {
            c["slug"]: {
                "name": c["name"],
                "desc": c.get("description", ""),
                "count": len(c["tools"]),
                "href": self.href(f"/category/{c['slug']}/"),
                "tools": [{"name": t["name"], "href": self.href(f"/tool/{t['slug']}/"), "logo": self.brand(t)} for t in c["tools"][:4]],
            }
            for c in self.categories
        }
        track_json = json.dumps(track_data, ensure_ascii=False).replace("</", "<\\/")
        first_top_links = "".join(
            f'<a href="{self.href("/tool/" + t["slug"] + "/")}">{e(t["name"])}</a>'
            for t in (first_cat["tools"][:4] if first_cat else [])
        )
        first_media_logos = "".join(
            f'<span class="dz-track-chip">{self.brand(t)}<span>{e(t["name"])}</span></span>'
            for t in (first_cat["tools"][:4] if first_cat else [])
        )
        logo_strip = "".join(
            f'<a class="dz-logo-cell" href="{self.href("/tool/" + sl + "/")}">{self.brand(self.by_slug[sl])}<span>{e(self.by_slug[sl]["name"])}</span></a>'
            for sl in ("vercel", "supabase", "cloudflare-workers", "netlify", "mongodb-atlas", "firebase-firestore", "render", "figma")
            if sl in self.by_slug
        )

        brand_row = "".join(
            f'<a class="dz-brand" style="--d:{(i % 8) * 0.55:.2f}s;--k:{i}" href="{self.href("/tool/" + sl + "/")}" aria-label="{e(self.by_slug[sl]["name"])}">'
            f'<img src="https://cdn.simpleicons.org/{icon_slug}{"/white" if icon_slug in BRAND_DARK else ""}" alt="" width="64" height="64" loading="lazy">'
            f'<span class="mono">{e(self.by_slug[sl]["name"])}</span></a>'
            for i, (sl, icon_slug) in enumerate(BRAND_BAND) if sl in self.by_slug)
        body = f"""
<section class="dz-brands" aria-labelledby="dz-brands-h">
<div class="dz-brands-row">{brand_row}</div>
<h2 id="dz-brands-h" class="dz-brands-h">Every free plan you already use, in one list</h2>
<p class="dz-brands-dek">{s['tools']} tools across hosting, databases, auth, email and AI, each linked to its official pricing page.</p>
<div class="dz-brands-acts"><a class="dz-brands-btn" href="{self.href('/tools/')}">Browse all tools {icon("arrow-up-right", 14, 2)}</a>
<button type="button" class="dz-brands-link" data-cmdk>Search {icon("arrow-up-right", 14, 2)}</button></div>
</section>

<section class="dz-intro wrap">
<h2 class="dz-statement" data-words>The future belongs to builders who ship without waiting for a budget.</h2>
<div class="dz-intro-acts">
<a class="dz-dash" href="{self.href('/tools/')}">— Explore {s['tools']} tools</a>
<a class="dz-dash" href="{self.href('/compare/')}">— Compare free plans</a>
</div>
<dl class="dz-facts rv">
<div><dt>Tools tracked</dt><dd data-count="{s['tools']}">{s['tools']}</dd></div>
<div><dt>No card needed</dt><dd data-count="{s['no_card']}">{s['no_card']}</dd></div>
<div><dt>Quoted and verified</dt><dd data-count="{s['verified']}">{s['verified']}</dd></div>
<div><dt>Free plans ended</dt><dd data-count="{len(self.graveyard)}">{len(self.graveyard)}</dd></div>
</dl>
</section>

<section class="dz-work wrap">
<div class="dz-grid">{work_grid}</div>
</section>

<section class="dz-track wrap" id="what-we-track">
<div class="dz-track-left">
<h2 class="dz-sec-h">What we track</h2>
<a class="dz-dash" href="{self.href('/tools/')}">— Explore all {s['tools']} tools</a>
</div>
<div class="dz-track-center">
<div class="dz-track-media" id="dz-track-media" aria-hidden="true">{first_media_logos}</div>
<p class="dz-track-dek" id="dz-track-dek">{e(first_cat.get("description", "") if first_cat else "")}</p>
<div class="dz-track-top" id="dz-track-top">{first_top_links}</div>
<a class="dz-dash" id="dz-track-link" href="{self.href('/category/' + (first_cat['slug'] if first_cat else '') + '/')}">— View {e(first_cat_name)} ({len(first_cat['tools']) if first_cat else 0})</a>
</div>
<div class="dz-track-tabs" role="tablist" aria-label="Tracked categories">{track_tabs_html}</div>
</section>



<section class="dz-dispatches wrap">
<div class="dir-head"><h2 class="dz-sec-h">Comparisons &amp; Graveyard</h2><a class="dz-dash" href="{self.href('/reads/')}">— All {len(rd)} reads</a></div>
<div class="ow-cards dz-disp-cards">{disp_html}</div>
</section>

<script id="track-data" type="application/json">{track_json}</script>"""
        self.write("/", body, hero=hero, bare=True,
                   title=f"{self.cfg['site']['name']}: {s['tools']} free developer tools, verified daily",
                   description=self.cfg["site"]["description"],
                   jsonld=[{"@context": "https://schema.org", "@type": "ItemList", "name": "Free developer tools",
                            "numberOfItems": s["tools"],
                            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": t["name"],
                                                 "url": self.abs(f"/tool/{t['slug']}/")}
                                                for i, t in enumerate(self.tools)]}])

    def directory(self) -> None:
        s = self.stats
        first_cat = self.categories[0] if self.categories else None
        first_cat_name = first_cat["name"] if first_cat else "Catalog"
        cat_pills_btns = "".join(
            f'<a href="#{c["slug"]}" data-cat-select="{c["slug"]}" class="cat-pill{" on" if i == 0 else ""}">'
            f'{self.cat_tile(c["slug"])}<span>{e(c["name"])}</span><span class="cat-n mono">{len(c["tools"])}</span></a>'
            for i, c in enumerate(self.categories)
        ) + f'<a href="#tools" data-cat-select="all" class="cat-pill cat-pill-all"><span>All {s["tools"]}</span></a>'
        stack_preset_cards = "".join(
            f'<button type="button" class="s-preset" data-preset="{pid}">'
            f'<b>{e(pname)}</b><span class="mono">{e(pnote)}</span>'
            f'</button>'
            for pid, pname, pnote, _ in STACK_PRESETS
        )
        presets_data = {
            pid: [
                {"slug": t["slug"], "name": t["name"], "cat": self.cat_names.get(t["category"], t["category"]),
                 "free": t["free_tier"], "url": t["url"],
                 "card": "yes" if t.get("card_required") is True else "no" if t.get("card_required") is False else "unknown"}
                for sl in slugs if (t := self.by_slug.get(sl))
            ]
            for pid, _, _, slugs in STACK_PRESETS
        }
        presets_json = json.dumps(presets_data, ensure_ascii=False).replace("</", "<\\/")
        picks = [t for t in self.tools if tool_state(self.st(t)) == "verified"][:3] or self.tools[:3]
        tiles = "".join(
            f'<a class="dir-tile" href="#tools" data-cat-pick="{e(c["slug"])}">{self.cat_tile(c["slug"])}'
            f'<span><b>{e(c["name"])}</b><small class="mono">{len(c["tools"])} tools</small></span></a>'
            for c in self.categories)
        finder = (f'<div class="df">'
                  f'<label class="df-search">{icon("search", 20, 2)}<input id="q" type="search" placeholder="Search {s["tools"]} free plans: postgres, 10 GB, llm…" aria-label="Search tools" autocomplete="off"></label>'
                  f'<div class="df-opts" role="group" aria-label="Filters">'
                  f'<label class="df-tog"><input type="checkbox" id="f-card"><span>No credit card</span></label>'
                  f'<label class="df-tog"><input type="checkbox" id="f-verified"><span>Quoted and verified</span></label>'
                  f'<label class="df-sort"><select id="sort-tools" aria-label="Sort tools"><option value="recommended">Recommended</option>'
                  f'<option value="name">Name A–Z</option><option value="verified">Verified first</option></select></label></div></div>')
        hero = self.ed_hero([("/", "Index")], ["Directory", f"{s['tools']} tools", f"Checked {_short(s['last_run'])}"],
                            "Every free developer plan, in one list",
                            f"{s['tools']} free plans across {len(self.categories)} categories, each linked to its official pricing page.",
                            f'<span class="mono">{s["no_card"]} need no card · {s["verified"]} quoted</span>',
                            self.ed_band(TONES["cobalt"], [], "", "", finder))
        body = f"""<section id="tools" class="dir dir-page dir-v3 wrap">
<nav class="cat-pills" data-dv aria-label="Browse by category">{cat_pills_btns}</nav>
<div class="dv-bar">
<span class="dir-scope" id="scope-label">Viewing <b>{e(first_cat_name)}</b> · <button type="button" class="textlink" data-cat-select="all">Show all {s['tools']}</button></span>
<button type="button" class="f-clear mono" id="clear-filters" hidden>Clear filters ×</button>
<span id="count" class="count-line mono" aria-live="polite">{s['tools']} tools</span>
</div>
<div class="dv-list">
{''.join(self.grid(c) for c in self.categories)}
<p id="none" class="empty" hidden>No tools match. <button type="button" class="textlink" id="none-reset">Clear filters</button></p>
</div>
<section class="stack-box is-collapsed stack-dock" id="stack-builder" aria-label="$0 Stack Builder">
<div class="stack-bar">
<div class="stack-title"><span class="badge">$0 Stack</span><span class="stack-count mono" id="stack-count">0 tools · $0/mo</span></div>
<div class="stack-presets" role="group" aria-label="Starter stack presets">{stack_preset_cards}</div>
<button type="button" class="stack-toggle-btn" id="stack-expand" aria-expanded="false" aria-controls="stack-drawer"><span>Open</span><span class="chev" aria-hidden="true">▾</span></button>
</div>
<div class="stack-drawer" id="stack-drawer" hidden>
<div class="stack-slots" id="stack-slots"><span class="stack-empty muted">Pick a preset above or click <b>+ Stack</b> on any tool below to assemble a $0 stack.</span></div>
<div class="stack-foot">
<span class="stack-summary mono" id="stack-summary">0 tools selected · $0/mo</span>
<div class="stack-btns">
<button type="button" class="c-mini" id="stack-copy" hidden>Copy Markdown</button>
<button type="button" class="c-mini" id="stack-clear" hidden>Clear</button>
</div>
</div>
</div>
</section>
</section>
<script id="stack-presets" type="application/json">{presets_json}</script>"""
        self.write("/tools/", body, hero=hero, bare=True,
                   title=f"All {s['tools']} free developer tools: searchable directory | Free Dev Tools",
                   description=f"Search and filter {s['tools']} free developer plans by category, credit card requirement and verification status.")

    @staticmethod
    def _hhmm(value: str | date | datetime | None) -> str:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, date):
            return f"{value.strftime('%b')} {value.day}, {value.year}"
        else:
            dt = parse_iso(value)
        return f"{dt.strftime('%b')} {dt.day}, {dt.strftime('%H:%M UTC')}" if dt else "not yet"

    def category(self, cat: dict) -> None:
        meta, md = self.guide(cat)
        month = self.now.strftime("%B %Y")
        title = meta.get("title") or f"Best free {cat['name'].lower()} for developers ({month})"
        intro_md, _, rest_md = md.partition("## ")
        rest_md = ("## " + rest_md) if rest_md else ""
        lead = e(cat["description"])
        intro = self._content_html(intro_md) if intro_md.strip() else ""
        updated = _short(meta.get("updated")) or _short(self.stats["last_run"]) or month
        tools = cat["tools"]
        no_card = sum(1 for t in tools if t.get("card_required") is False)
        verified_n = sum(1 for t in tools if tool_state(self.st(t)) == "verified")
        guide_html, pill = self.reading(self._content_html(rest_md)) if rest_md.strip() else ("", "")
        acts = (f'<a class="ta-btn is-main" href="#cat-tools">Browse the list {icon("arrow", 13)}</a>'
                + (f'<a class="ta-btn" href="#guide">Read the guide</a>' if guide_html else ""))
        top = tools[0]
        top_line = re.split(r"(?<=[.;])\s", top["free_tier"])[0].rstrip(".;")
        answer_band = (f'<div class="ta"><div class="ta-l"><p class="ta-v">{len(tools)} free plans</p>'
                       f'<p class="ta-plan">{e(cat["name"])}, ranked by how much you get for $0. '
                       f'{no_card} need no credit card, {verified_n} are quoted word for word.</p>'
                       f'<div class="ta-acts">{acts}</div></div>'
                       f'<a class="ta-r ta-top" href="{self.href("/tool/" + top["slug"] + "/")}"><span class="mono ta-top-k">Top pick</span>'
                       f'<span class="ta-top-n">{self.logo(top, "sm")}<b>{e(top["name"])}</b></span>'
                       f'<span class="ta-top-p">{e(top_line)}</span><span class="ta-top-go">Read the free plan {icon("arrow", 13)}</span></a></div>')
        hero = self.ed_hero([("/", "Index"), ("/tools/", "Directory")],
                            ["Category", f"{len(tools)} tools", f"Updated {updated}"],
                            title, cat["description"], self.cat_tile(cat["slug"], "lg"),
                            self.ed_band(self.cat_tone(cat["slug"]), [], "", "", answer_band))
        body = (f'<div class="wrap page tool-page cat-v3">'
                + (f'<div class="ts-col"><div class="prose cat-lead rv">{intro}</div></div>' if intro else "")
                + f'<section class="dir dir-v3 cat-list" id="cat-tools">'
                + self.grid(cat, heading=f"All {len(tools)} {cat['name']}, ranked", link=False)
                + '</section>'
                + (f'<section class="cat-guide" id="guide"><p class="cg-head mono">The guide · how to choose</p>'
                   f'<article class="prose post-body">{guide_html}</article>{pill}</section>' if guide_html else "")
                + "</div>")
        self.write(f"/category/{cat['slug']}/", body, hero=hero, bare=True, title=f"{title} | Free Dev Tools",
                   description=meta.get("description") or cat["description"],
                   jsonld=[{"@context": "https://schema.org", "@type": "CollectionPage", "name": title,
                            "author": self.person(), "dateModified": _date_str(meta.get("updated")) or str(self.now.date()),
                            "mainEntity": {"@type": "ItemList", "itemListElement": [
                                {"@type": "ListItem", "position": i + 1, "name": t["name"],
                                 "url": self.abs(f"/tool/{t['slug']}/")} for i, t in enumerate(cat["tools"])]}}],
                   lastmod=_date_str(meta.get("updated")) or None)

    def tool(self, cat: dict, tool: dict) -> None:
        st = self.st(tool)
        state = tool_state(st)
        verified = st.get("verified")
        month = (parse_iso(_date_str(verified)) or self.now).strftime("%B %Y")
        short = {"verified": "Yes", "review": "Possibly not anymore", "dead": "Unknown"}.get(state, "Yes")
        answer = {
            "verified": f"Yes. {tool['name']} has a free plan: {tool['free_tier']}",
            "review": f"Possibly not anymore. Our latest check could not find {tool['name']}'s free plan and it is under review. Last listed free plan: {tool['free_tier']}",
            "dead": f"Unknown. {tool['name']}'s website has been unreachable during recent checks. Last listed free plan: {tool['free_tier']}",
        }.get(state, f"Yes, {tool['name']} lists a free plan: {tool['free_tier']}")
        sub = {
            "verified": f"Confirmed against {tool['name']}'s own plans page on {_short(verified)}.",
            "review": "Our latest check could not find the free plan on the plans page. A second check on another day decides.",
            "dead": "The website was unreachable in recent checks. This is often temporary.",
        }.get(state, f"Listed from {tool['name']}'s plans page. Its link was last checked on {_short(st.get('checked')) or 'the next run'}; a full check of the free plan is scheduled.")
        card_val = tool.get("card_required")
        card = {True: "Required to sign up", False: "Not needed", None: "Not stated"}[card_val]
        card_long = {True: "Yes, a credit card is required to sign up.", False: "No credit card is needed.",
                     None: "Not stated."}[card_val]
        card_attr = "yes" if card_val is True else "no" if card_val is False else "unknown"
        card_pill = {
            False: '<span class="card-badge is-free">✓ No credit card required</span>',
            True: '<span class="card-badge is-req">Credit card required</span>',
            None: '<span class="card-badge is-unk">Card requirement not stated</span>',
        }[card_val]
        history = [c for c in self.changes if c.get("slug") == tool["slug"]][::-1]
        alts = [t for t in cat["tools"] if t["slug"] != tool["slug"]][:6]
        checks_list = (st.get("flag") or {}).get("checks") or []
        evidence = (checks_list[-1].get("evidence") if checks_list else None) or (st.get("audit") or {}).get("evidence")
        if evidence and self._NOISE.search(evidence):  # licence or footer text is not a plan quote
            evidence = None
        pricing_host = tool["pricing_url"].split("//", 1)[-1].rstrip("/")
        side_rows = [("Status", self.status_tag(tool, long=True)), ("Credit card", e(card)),
                     ("Last checked", f'<span class="mono">{e(stamp(st.get("checked")))}</span>'),
                     ("Category", f'<a href="{self.href("/category/" + cat["slug"] + "/")}">{e(cat["name"])}</a>')]
        side = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in side_rows)
        tags = " ".join(f'<span class="tag">{e(t)}</span>' for t in tool.get("tags", []))
        title = f"Is {tool['name']} free? Free plan limits ({month})"
        vs = [c for c in self.compares if tool["slug"] in (c["a"], c["b"])][:8]
        vs_html = (f'<section class="panel pad rv"><div class="group-head"><h2>{e(tool["name"])} compared</h2></div><ul class="link-list">'
                   + "".join(f'<li><a href="{self.href("/compare/" + c["slug"] + "/")}">{e(c["title"])}</a></li>' for c in vs)
                   + "</ul></section>") if vs else ""
        tool_needle = f"/tool/{tool['slug']}/"
        guides_ref = [p for p in self.posts if tool_needle in p["body"]][:4]
        guides_html = (f'<section class="panel pad rv"><div class="group-head"><h2>Writing mentioning {e(tool["name"])}</h2></div><ul class="link-list">'
                       + "".join(f'<li><a href="{self.href("/blog/" + p["slug"] + "/")}">{e(p["title"])}</a></li>' for p in guides_ref)
                       + "</ul></section>") if guides_ref else ""
        alts_grid = (
            f'<section class="dz-alts"><div class="group-head"><h2>Free alternatives to {e(tool["name"])}</h2></div>'
            f'<div class="dz-alts-grid">' + "".join(
                f'<a class="dz-card" href="{self.href("/tool/" + a["slug"] + "/")}">'
                f'<div class="dz-media dz-curtain {("is-dark","is-emerald","is-slate","is-cobalt","is-warm")[i % 5]}" aria-hidden="true">'
                f'<span class="dz-media-tile">{self.brand(a)}</span></div>'
                f'<h3>{e(a["name"])}</h3>'
                f'<p class="dz-dek">{e(re.split(r"(?<=[.;])\\s", a["free_tier"])[0].rstrip(".;"))}</p>'
                f'<p class="dz-meta">{e(domain(a["url"]))}</p></a>'
                for i, a in enumerate(alts[:3])
            ) + "</div></section>"
        ) if alts else ""

        facts_html = "".join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in side_rows)
        block, next_price = self._free_block(tool["slug"])
        main_part, _, caveat = tool["free_tier"].partition(";")
        if block:
            limits = "".join(f'<li class="fl-q">{e(ln)}</li>' for ln in block)
            limits_note = f'Lines as they appear on {e(pricing_host.split("/")[0])}, read on {e(_short(st.get("checked")) or "the last check")}.'
        else:
            parts = [x.strip(" .") for x in re.split(r",\s*(?:and\s+)?|\s+and\s+(?=\S*\d)", main_part) if x.strip(" .")]
            limits = "".join(f'<li>{e(x[:1].upper() + x[1:])}</li>' for x in parts)
            limits_note = "From our listing of the free plan."
        caveat_html = (f'<p class="fl-catch"><b>Watch for</b> {e(caveat.strip(" .").capitalize())}.</p>') if caveat.strip() else ""
        outgrow = (f'<div class="fl-next"><span class="muted">Next plan up</span><b>{e(next_price)}<small>/month</small></b>'
                   f'<a href="{e(tool["pricing_url"])}" rel="nofollow noopener">See what it adds {icon("arrow-up-right", 12)}</a></div>') if next_price else ""
        code = st.get("code")
        log_rows = [
            ("Pricing page", f'<a href="{e(tool["pricing_url"])}" rel="nofollow noopener" class="mono">{e(pricing_host)}</a>'),
            ("Last read", f'<span class="mono">{e(stamp(st.get("checked")))}</span>'),
            ("Response", f'<span class="mono">{"HTTP " + str(code) if code else "–"}{" · OK" if st.get("link") == "ok" else ""}</span>'),
            ("Free plan found", {"ok": "Yes, on the page", "missing": "Not found on last read"}.get(st.get("plan"), "Not checked yet")),
            ("Lines read", f'<span class="mono">{st.get("lines") or "–"}</span>'),
            ("Checks per day", f'<span class="mono">{self.checks_per_day}×</span>'),
            ("Changes recorded", f'<span class="mono">{len(history)}</span>'),
        ]
        log_html = "".join(f'<div><dt>{k}</dt><dd>{v}</dd></div>' for k, v in log_rows)
        detail_html = (f'<section class="tp-detail">'
                       f'<div class="fl panel pad rv"><div class="group-head"><h2>What the free plan includes</h2></div>'
                       f'<ul class="fl-list">{limits}</ul><p class="fl-note mono">{limits_note}</p>{caveat_html}{outgrow}</div>'
                       f'<aside class="ck panel pad rv"><div class="group-head"><h2>Check log</h2><span class="live-dot" aria-hidden="true"></span></div>'
                       f'<dl class="ck-dl">{log_html}</dl></aside></section>')
        peers = cat["tools"][:9]
        def _peer(t: dict, rank: int) -> str:
            me = t["slug"] == tool["slug"]
            cr = t.get("card_required")
            pay = {True: '<span class="c-card is-req"><i></i>Card required</span>',
                   False: '<span class="c-card is-no"><i></i>No card</span>'}.get(cr, '<span class="c-card"><i></i>Not stated</span>')
            return (f'<a class="pr-row{" is-me" if me else ""}" href="{self.href("/tool/" + t["slug"] + "/")}"{" aria-current=page" if me else ""}>'
                    f'<span class="pr-rank mono">{rank:02d}</span>'
                    f'<span class="pr-name">{self.logo(t)}<span><b>{e(t["name"])}</b><small class="mono">{"You are here" if me else e(domain(t["url"]))}</small></span></span>'
                    f'<span class="pr-free">{e(re.split(r"(?<=[.;])\s", t["free_tier"])[0].rstrip(".;"))}</span>'
                    f'<span class="pr-pay">{pay}</span></a>')
        peer_rows = "".join(_peer(t, k + 1) for k, t in enumerate(peers))
        peers_html = (f'<section class="peers rv"><div class="group-head"><h2>How it compares in {e(cat["name"])}</h2>'
                      f'<a class="dz-dash" href="{self.href("/category/" + cat["slug"] + "/")}">— All {len(cat["tools"])}</a></div>'
                      f'<div class="pr-head mono" aria-hidden="true"><span></span><span>Tool</span><span>Free plan</span><span>Card</span></div>'
                      f'<div class="pr-list">{peer_rows}</div></section>') if len(peers) > 1 else ""
        faq_items = [(f"Is {tool['name']} free?", answer),
                     (f"Does {tool['name']} need a credit card for the free plan?", card_long),
                     (f"What are the limits of the {tool['name']} free plan?", tool["free_tier"]),
                     (f"How do you know this is current?",
                      f"A bot re-reads {pricing_host} {self.checks_per_day} times a day and compares it with this listing. "
                      f"When the free plan changes, the change and the quoted line appear in the change history above.")]
        faq_html = ('<section class="panel pad rv faq"><div class="group-head"><h2>Questions</h2></div>'
                    + "".join(f'<details><summary>{e(q)}<span aria-hidden="true">+</span></summary><p>{e(a)}</p></details>' for q, a in faq_items)
                    + "</section>")
        verdict_word = {"verified": "Yes.", "review": "Maybe not.", "dead": "Unknown."}.get(state, "Yes.")
        acts = (f'<a class="ta-btn is-main" href="{e(tool["url"])}" rel="nofollow noopener">Visit {e(domain(tool["url"]))} {icon("arrow-up-right", 14, 2)}</a>'
                f'<a class="ta-btn" href="{e(tool["pricing_url"])}" rel="nofollow noopener">Pricing page {icon("arrow-up-right", 14, 2)}</a>'
                f'<button class="ta-btn" type="button" data-stack-toggle data-slug="{e(tool["slug"])}" data-name="{e(tool["name"])}" '
                f'data-cat-name="{e(cat["name"])}" data-free="{e(tool["free_tier"])}" data-url="{e(tool["url"])}" data-card="{card_attr}">+ Add to $0 Stack</button>')
        answer_band = (f'<div class="ta ta-{state}"><div class="ta-l"><p class="ta-v">{e(verdict_word)}</p>'
                       f'<p class="ta-plan">{e(tool["free_tier"])}</p><div class="ta-acts">{acts}</div></div>'
                       f'<div class="ta-r"><p class="ta-price">$0<small>/month</small></p><ul class="ta-facts">'
                       f'<li>{ {True: "Card required to sign up", False: "No credit card", None: "Card requirement not stated"}[card_val] }</li><li>{e(STATE_TEXT[state])}</li><li>{e(cat["name"])}</li></ul></div></div>')
        hero = self.ed_hero([("/", "Index"), (f"/category/{cat['slug']}/", cat["name"])],
                            ["Free plan", f"Checked {_short(st.get('checked')) or 'soon'}", domain(tool["url"])],
                            f"Is {tool['name']} free?", tool["description"],
                            f'{self.logo(tool, "lg")}',
                            self.ed_band(self.tool_tone(tool), [], "", "", answer_band))
        sec_n = [0]

        def sec(title: str, inner: str, extra: str = "") -> str:
            sec_n[0] += 1
            return (f'<section class="ts rv"><header class="ts-h"><span class="mono">{sec_n[0]:02d}</span><h2>{title}</h2>{extra}</header>{inner}</section>')
        code = st.get("code")
        check_line = (f'Read {e(stamp(st.get("checked")))}' + (f' · HTTP {code}' if code else "")
                      + (f' · {st.get("lines")} lines' if st.get("lines") else "") + f' · {self.checks_per_day}× a day')
        parts = [
            sec("What you get for $0", f'<ul class="ts-list">{limits}</ul>{caveat_html}{outgrow}<p class="ts-note mono">{limits_note}</p>'),
        ]
        if evidence:
            parts.append(sec("From the pricing page",
                             f'<figure class="ts-quote"><blockquote>“{e(evidence)}”</blockquote>'
                             f'<figcaption class="mono"><a href="{e(tool["pricing_url"])}" rel="nofollow noopener">{e(pricing_host)}</a> · {check_line}</figcaption></figure>'))
        else:
            parts.append(sec("How it is checked", f'<p class="ts-p">{e(sub)}</p><p class="ts-note mono">{check_line}</p>'))
        if len(peers) > 1:
            parts.append(sec(f"Against other {e(cat['name'].lower())}", f'<div class="pr-list">{peer_rows}</div>',
                             f'<a class="ts-more" href="{self.href("/category/" + cat["slug"] + "/")}">All {len(cat["tools"])} {icon("arrow", 12)}</a>'))
        if history:
            parts.append(sec("Change history", f'<div class="tl-wrap">{self.change_list(history)}</div>'))
        rel = "".join(f'<li><a href="{self.href("/compare/" + c["slug"] + "/")}">{e(c["title"])}</a></li>' for c in vs) + \
              "".join(f'<li><a href="{self.href("/blog/" + p["slug"] + "/")}">{e(p["title"])}</a></li>' for p in guides_ref)
        if rel:
            parts.append(sec("Read next", f'<ul class="link-list">{rel}</ul>'))
        parts.append(sec("Questions", "".join(f'<details><summary>{e(q)}<span aria-hidden="true">+</span></summary><p>{e(a)}</p></details>'
                                               for q, a in faq_items), ""))
        body = (f'<div class="wrap page tool-page"><div class="ts-col">{"".join(parts)}</div>{alts_grid}'
                f'<p class="note">We re-read {e(tool["name"])}\'s official pricing page {self.checks_per_day} times a day. '
                f'<a href="{self.href("/about/")}">How verification works →</a></p></div>')
        faq = [{"@type": "Question", "name": f"Is {tool['name']} free?",
                "acceptedAnswer": {"@type": "Answer", "text": answer}},
               {"@type": "Question", "name": f"Does {tool['name']} need a credit card for the free plan?",
                "acceptedAnswer": {"@type": "Answer", "text": card_long}}]
        jsonld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": faq},
                  {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": tool["name"],
                   "url": tool["url"], "applicationCategory": "DeveloperApplication", "description": tool["description"],
                   "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD", "description": tool["free_tier"]}},
                  {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                      {"@type": "ListItem", "position": 1, "name": "Free Dev Tools", "item": self.url + "/"},
                      {"@type": "ListItem", "position": 2, "name": cat["name"], "item": self.abs(f"/category/{cat['slug']}/")},
                      {"@type": "ListItem", "position": 3, "name": tool["name"], "item": self.abs(f"/tool/{tool['slug']}/")}]}]
        self.write(f"/tool/{tool['slug']}/", body, hero=hero, bare=True, title=f"{title} | Free Dev Tools",
                   description=f"{answer[:150]}. Verified daily against {tool['name']}'s plans page.",
                   jsonld=jsonld, lastmod=_date_str(verified or st.get("checked"))[:10] or None)

    def compare_pages(self) -> None:
        cats = {c["slug"]: c for c in self.categories}
        for c in self.compares:
            a, b = self.by_slug[c["a"]], self.by_slug[c["b"]]
            sa, sb = self.st(a), self.st(b)
            card = {True: "Required", False: "Not needed", None: "Not stated"}
            rows = [("Free plan", e(a["free_tier"]), e(b["free_tier"])),
                    ("Credit card", card[a.get("card_required")], card[b.get("card_required")]),
                    ("Status", self.status_tag(a, long=True), self.status_tag(b, long=True)),
                    ("Last checked", e(stamp(sa.get("checked"))), e(stamp(sb.get("checked")))),
                    ("Plans page", f'<a href="{e(a["pricing_url"])}" rel="nofollow noopener">{e(domain(a["pricing_url"]))} ↗</a>',
                     f'<a href="{e(b["pricing_url"])}" rel="nofollow noopener">{e(domain(b["pricing_url"]))} ↗</a>')]
            head = "".join(f'<th scope="col"><a class="vs-name" href="{self.href("/tool/" + t["slug"] + "/")}">{self.logo(t)}{e(t["name"])}</a></th>' for t in (a, b))
            table = ('<div class="vs-wrap"><table class="vs-table"><thead><tr><th></th>' + head + "</tr></thead><tbody>"
                     + "".join(f'<tr><th scope="row">{k}</th><td>{va}</td><td>{vb}</td></tr>' for k, va, vb in rows)
                     + "</tbody></table></div>")
            cat = cats.get(c["category"])
            crumbs = [("/", "Index"), ("/compare/", "Comparisons")]
            vs_inner = ('<div class="vs-band">' + f'<span class="vs-band-x mono">vs</span>'.join(
                f'<a class="vs-band-card" href="{self.href("/tool/" + t["slug"] + "/")}">{self.logo(t, "lg")}<b>{e(t["name"])}</b>'
                f'<span>{e(re.split(r"(?<=[.;])\s", t["free_tier"])[0].rstrip(".;"))}</span>'
                f'<small class="mono">{"No card" if t.get("card_required") is False else "Card required" if t.get("card_required") else "Card not stated"} · {e(STATE_TEXT[tool_state(self.st(t))])}</small></a>'
                for t in (a, b)) + '</div>')
            hero = self.ed_hero(crumbs, ["Compare", _short(c["date"]), f'{self.read_time(c["body"])} min read'],
                                f"{a['name']} vs {b['name']}", c["description"] or "Free plans compared against both official pricing pages.",
                                f'By <a href="{self.href("/about/")}" rel="author">{e(self.author["name"])}</a>',
                                self.ed_band((self.tool_tone(a)[0], self.tool_tone(b)[0], self.cat_tone(a["category"])[0], "#0E1016"), [], "", "", vs_inner))
            more = [o for o in self.compares if o is not c and ({o["a"], o["b"]} & {c["a"], c["b"]})][:6]
            more_html = "".join(f'<li><a href="{self.href("/compare/" + o["slug"] + "/")}">{e(o["title"])}</a></li>' for o in more)
            article_html, pill = self.reading(self._content_html(c["body"]))
            body = (f'<div class="wrap page post-page">'
                    f'<section class="vs-sheet rv"><div class="group-head"><h2>At a glance</h2></div>{table}</section>'
                    f'<article class="prose post-body">{article_html}'
                    f'<p class="post-src mono">Written {e(_short(c["date"]))} from both official pricing pages.</p></article>{pill}'
                    + (f'<section class="panel pad rv"><div class="group-head"><h2>Related comparisons</h2>'
                       + (f'<a class="dz-dash" href="{self.href("/category/" + cat["slug"] + "/")}">— All free {e(cat["name"].lower())}</a>' if cat else "")
                       + f'</div><ul class="link-list">{more_html}</ul></section>' if more_html else "")
                    + "</div>")
            faq = [{"@type": "Question", "name": f"Is {t['name']} free?",
                    "acceptedAnswer": {"@type": "Answer", "text": f"Yes. {t['name']} has a free plan: {t['free_tier']}"}} for t in (a, b)]
            self.write(f"/compare/{c['slug']}/", body, hero=hero, bare=True, title=f"{c['title']} | Free Dev Tools",
                       description=c["description"], lastmod=c["date"],
                       jsonld=[{"@context": "https://schema.org", "@type": "Article", "headline": c["title"],
                                "datePublished": c["date"], "author": self.person(),
                                "mainEntityOfPage": self.abs(f"/compare/{c['slug']}/")},
                               {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": faq}])

        groups = []
        for cat in self.categories:
            items = [c for c in self.compares if c["category"] == cat["slug"]]
            if items:
                lis = "".join(f'<li><a href="{self.href("/compare/" + c["slug"] + "/")}">{e(c["title"])}</a></li>' for c in items)
                groups.append(f'<section class="panel pad rv"><div class="group-head"><h2>{e(cat["name"])}</h2></div><ul class="link-list">{lis}</ul></section>')
        qc_cats = [c for c in self.categories if len(c["tools"]) >= 2]
        qc_data = {
            "cats": [
                {"slug": c["slug"], "name": c["name"],
                 "tools": [{"slug": t["slug"], "name": t["name"], "free": t["free_tier"],
                            "domain": domain(t["url"]),
                            "card": "yes" if t.get("card_required") is True else "no" if t.get("card_required") is False else "unknown",
                            "state": tool_state(self.st(t))}
                           for t in c["tools"]]}
                for c in qc_cats
            ],
            "pairs": {
                **{f"{c['a']}|{c['b']}": c["slug"] for c in self.compares},
                **{f"{c['b']}|{c['a']}": c["slug"] for c in self.compares},
            },
        }
        qc_json = json.dumps(qc_data, ensure_ascii=False).replace("</", "<\\/")
        cat_opts = "".join(f'<option value="{e(c["slug"])}">{e(c["name"])}</option>' for c in qc_cats)
        first_tools = qc_cats[0]["tools"] if qc_cats else []
        a_opts = "".join(f'<option value="{e(t["slug"])}"{" selected" if i == 0 else ""}>{e(t["name"])}</option>' for i, t in enumerate(first_tools))
        b_opts = "".join(f'<option value="{e(t["slug"])}"{" selected" if i == 1 else ""}>{e(t["name"])}</option>' for i, t in enumerate(first_tools))
        quick_compare = (
            f'<section class="panel pad quick-compare ticks rv" id="quick-compare" aria-label="Quick compare any two tools">'
            f'<div class="qc-head"><div><h2>Quick compare</h2>'
            f'<p class="muted small">Pick any category and two tools to compare free-tier limits side by side.</p></div>'
            f'<a class="qc-essay" id="qc-essay" href="#" hidden>Read full comparison {icon("arrow", 13)}</a></div>'
            f'<div class="qc-controls">'
            f'<select id="qc-cat" class="sort-select" aria-label="Category">{cat_opts}</select>'
            f'<select id="qc-a" class="sort-select" aria-label="First tool">{a_opts}</select>'
            f'<span class="qc-vs mono" aria-hidden="true">vs</span>'
            f'<select id="qc-b" class="sort-select" aria-label="Second tool">{b_opts}</select>'
            f'</div>'
            f'<div class="qc-result" id="qc-result"></div>'
            f'<script id="qc-data" type="application/json">{qc_json}</script>'
            f'</section>'
        ) if qc_cats else ""
        c0 = next((c for c in self.compares if c["a"] in self.by_slug and c["b"] in self.by_slug), None)
        hero = self.ed_hero([("/", "Index")], ["Comparisons", f"{len(self.compares)} pairs", "Verified on each plans page"],
                            "Free plans, side by side", "Two tools, one table: limits, card requirements and what you give up on each free plan.", "",
                            self.index_band("violet", f"{len(self.compares)} comparisons", "Pick any two tools in a category below, or read one of the written head-to-heads.",
                                            [("#quick-compare", "Compare two tools"), ("/tools/", "All tools")],
                                            {"href": f"/compare/{c0['slug']}/", "kicker": "Most read", "title": c0["title"],
                                             "logo": self.logo(self.by_slug[c0["a"]], "sm") + self.logo(self.by_slug[c0["b"]], "sm"), "go": "Read the comparison"} if c0 else None))
        self.write("/compare/", quick_compare + ("".join(groups) or '<section class="panel pad"><p class="empty">The first comparisons are on their way.</p></section>'),
                   hero=hero, title="Free tier comparisons: developer tools side by side",
                   description="Side-by-side comparisons of developer tool free plans (databases, hosting, AI APIs and more), verified against each plans page.")

    def changes_page(self) -> None:
        _ev = [x for x in self.changes if x["type"] in EVENT_LABELS]
        c1 = _ev[-1] if _ev else None
        hero = self.ed_hero([("/", "Index")], ["Changelog", f"{len(_ev)} changes", f"{self.checks_per_day}× a day"],
                            "What changed in free plans", "Every change spotted on an official pricing page, newest first.", "",
                            self.index_band("amber", f"{len(_ev)} changes", f"Pricing pages are read {self.checks_per_day} times a day. A change shows up here once a second check confirms it.",
                                            [("#log", "Read the log"), ("/graveyard/", "Graveyard")],
                                            {"href": f"/tool/{c1['slug']}/", "kicker": f'Latest · {_short(_date_str(c1.get("date")))}', "title": c1["name"],
                                             "logo": self.logo(self.by_slug[c1["slug"]], "sm") if c1["slug"] in self.by_slug else "",
                                             "dek": c1.get("new") or EVENT_LABELS[c1["type"]], "go": "See the free plan"} if c1 else None))
        shown = [c for c in self.changes if c["type"] in EVENT_LABELS]
        last = _short(_date_str(shown[-1].get("date"))) if shown else "None yet"
        strip = (f'<dl class="tp-strip rv"><div><dt>Changes recorded</dt><dd data-count="{len(shown)}">{len(shown)}</dd></div>'
                 f'<div><dt>Tools affected</dt><dd data-count="{len({c["slug"] for c in shown})}">{len({c["slug"] for c in shown})}</dd></div>'
                 f'<div><dt>Latest change</dt><dd>{e(last)}</dd></div>'
                 f'<div><dt>Checks per day</dt><dd>{self.checks_per_day}×</dd></div></dl>')
        body = (f'<div class="wrap page narrow"><section class="tl-wrap" id="log">{self.change_list(self.changes[::-1][:500]) or "<p class=empty>No changes recorded yet. Every change shows up here within hours.</p>"}</section></div>')
        self.write("/changes/", body, hero=hero, bare=True, title="Free tier changelog: what changed in free developer plans",
                   description="A live log of free plan changes, removals and corrections for developer tools.")

    def graveyard_page(self) -> None:
        by_name = {t["name"].lower(): t for t in self.tools}
        rows = []
        for i, g in enumerate(self.graveyard):
            alts = "".join(
                (f'<a class="gv-alt" href="{self.href("/tool/" + t["slug"] + "/")}">{self.logo(t, "sm")}{e(a)}</a>'
                 if (t := by_name.get(a.lower())) else f'<span class="gv-alt">{e(a)}</span>')
                for a in g.get("alternatives") or [])
            src = f'<a class="gv-src" href="{e(g["source"])}" rel="nofollow noopener">Official notice ↗</a>' if g.get("source") else ""
            d_str = _date_str(g.get("date"))
            try:
                d = datetime.strptime(d_str[:10], "%Y-%m-%d")
            except ValueError:
                d = None
            when = (f'<span class="gv-day">{d.strftime("%d")}</span><span class="gv-my">{d.strftime("%b %Y")}</span>'
                    if d else f'<span class="gv-my">{e(d_str)}</span>')
            rows.append(f'<article class="grave rv" style="--i:{min(i, 6)}"><time class="gv-date">{when}</time>'
                        f'<div class="gv-body"><p class="gv-cat mono">{e(self.cat_names.get(g.get("category"), g.get("category", "")))}</p>'
                        f'<h2>{e(g["name"])}</h2><p class="gv-what">{e(g["what_happened"])}</p>'
                        + (f'<div class="gv-alts"><span class="gv-label">Use instead</span>{alts}</div>' if alts else "")
                        + f'{src}</div></article>')
        g0 = self.graveyard[0] if self.graveyard else None
        hero = self.ed_hero([("/", "Index")], ["Graveyard", f"{len(self.graveyard)} plans", "With alternatives"],
                            "Free plans that are gone", "Free tiers that were removed, cut or shut down, with the date and what to use instead.", "",
                            self.index_band("ember", f"{len(self.graveyard)} gone", "Each entry links to the official notice and lists free alternatives that are still checked daily.",
                                            [("#graves", "See the list"), ("/changes/", "Changelog")],
                                            {"href": "/graveyard/#graves", "kicker": f'Most recent · {_short(_date_str(g0.get("date")))}', "title": g0["name"],
                                             "dek": g0["what_happened"], "go": "Use instead: " + ", ".join((g0.get("alternatives") or [])[:2])} if g0 else None))
        self.write("/graveyard/", f'<div class="wrap page narrow"><section class="gv-list" id="graves">{"".join(rows)}</section></div>', hero=hero, bare=True,
                   title="The Free Tier Graveyard: free plans that were removed",
                   description="Every developer free tier that was removed or shut down (Heroku, PlanetScale, GitHub Models and more), with dates and alternatives.")

    def _with_toc(self, html_str: str) -> tuple[str, str]:
        used: dict[str, int] = {}
        found: list[tuple[int, str, str]] = []

        def repl(m: re.Match) -> str:
            lvl = int(m.group(1))
            inner = m.group(2)
            txt = html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
            base = re.sub(r"[^a-z0-9]+", "-", txt.lower()).strip("-") or "section"
            n = used.get(base, 0) + 1
            used[base] = n
            hid = base if n == 1 else f"{base}-{n}"
            found.append((lvl, hid, txt))
            return f'<h{lvl} id="{hid}">{inner}</h{lvl}>'

        updated = re.sub(r"<h([234])>(.*?)</h\1>", repl, html_str, flags=re.S)
        h2s = [item for item in found if item[0] == 2]
        h3s = [item for item in found if item[0] == 3]
        toc_items = h2s if len(h2s) >= 2 else h3s if len(h3s) >= 2 else []
        if len(toc_items) < 2:
            return updated, ""
        lis = "".join(f'<li><a href="#{hid}">{e(txt)}</a></li>' for _, hid, txt in toc_items)
        toc = (f'<aside class="toc-wrap"><nav class="toc ticks" aria-label="On this page">'
               f'<p class="toc-title mono">On this page</p><ol>{lis}</ol></nav></aside>')
        return updated, toc

    def ed_hero(self, crumbs: list[tuple[str, str]], kicker: list[str], title: str, dek: str, by_html: str, band_html: str, title_html: str = "") -> str:
        """Editorial page header: crumbs, kicker, very large title, dek with byline, then a dark band."""
        crumb_html = '<span>/</span>'.join(f'<a href="{self.href(u)}">{e(t)}</a>' for u, t in crumbs)
        kick = "".join(f'<span class="{"w-kind " if i == 0 else ""}mono">{e(k)}</span>' for i, k in enumerate(kicker) if k)
        return (f'<section class="ph wrap"><nav class="ph-crumbs mono">{crumb_html}</nav>'
                f'<div class="ph-kicker">{kick}</div><h1 class="ph-title">{title_html or e(title)}</h1>'
                f'<div class="ph-row"><p class="ph-dek">{e(dek)}</p><p class="ph-by">{by_html}</p></div>{band_html}</section>')

    def index_band(self, tone: str, big: str, line: str, acts: list[tuple[str, str]], side: dict | None) -> str:
        """Dark band for folder index pages: one figure, a line, actions and a panel on the newest item."""
        btns = "".join(f'<a class="ta-btn{" is-main" if i == 0 else ""}" href="{self.href(h) if h.startswith("/") else h}">{e(t)}</a>'
                       for i, (h, t) in enumerate(acts))
        panel = ""
        if side:
            panel = (f'<a class="ta-r ta-top" href="{self.href(side["href"])}"><span class="mono ta-top-k">{e(side["kicker"])}</span>'
                     f'<span class="ta-top-n">{side.get("logo", "")}<b>{e(side["title"])}</b></span>'
                     + (f'<span class="ta-top-p">{e(side["dek"])}</span>' if side.get("dek") else "")
                     + f'<span class="ta-top-go">{e(side.get("go", "Read it"))} {icon("arrow", 13)}</span></a>')
        inner = (f'<div class="ta ta-index"><div class="ta-l"><p class="ta-v">{e(big)}</p><p class="ta-plan">{e(line)}</p>'
                 f'<div class="ta-acts">{btns}</div></div>{panel}</div>')
        return self.ed_band(TONES[tone], [], "", "", inner)

    def ed_band(self, tone: tuple, tools: list[dict], label: str, word: str, inner: str = "") -> str:
        chips = "".join(
            f'<a class="ph-chip" style="--d:{i * 0.6:.1f}s" href="{self.href("/tool/" + t["slug"] + "/")}">{self.logo(t, "sm")}<span>{e(t["name"])}</span></a>'
            for i, t in enumerate(tools[:10]))
        content = inner or ((f'<p class="ph-band-label mono">{e(label)} · {len(tools)}</p><div class="ph-chips">{chips}</div>') if chips
                            else f'<p class="ph-band-word">{e(word)}</p>')
        return (f'<div class="ph-band dz-curtain" style="--b1:{tone[0]};--b2:{tone[1]};--b3:{tone[2]};--band:{tone[3]}">'
                f'<div class="pg-band-bg" aria-hidden="true"><i></i><i></i><i></i></div><div class="dz-reel-grid-lines" aria-hidden="true"></div>'
                f'<div class="dz-reel-spot" aria-hidden="true"></div>{content}</div>')

    def reading(self, raw_html: str) -> tuple[str, str]:
        """Book-style article: numbered centred section titles and a floating section pill."""
        if "<h2" not in raw_html:  # pieces written with ### sections still get full section titles
            raw_html = re.sub(r"<(/?)h3([ >])", r"<\1h2\2", raw_html)
        article_html, toc_html = self._with_toc(raw_html)
        n_h2 = [0]

        def _num(m):
            n_h2[0] += 1
            return f'<h2{m.group(1)}><span class="h-n mono">{n_h2[0]:02d}</span>'
        article_html = re.sub(r"(<h2[^>]*>)\s*\d+[.)]\s+", r"\1", article_html)  # our own numbers replace "1." style ones
        article_html = re.sub(r"<h2([^>]*)>", _num, article_html)
        secs = [(h, re.sub(r"^\d+[.)]\s+", "", t)) for h, t in re.findall(r'<a href="#([^"]+)">(.*?)</a>', toc_html)]
        if not secs:
            return article_html, ""
        pill_items = "".join(f'<li><a href="#{hid}"><span class="mono">{i + 1:02d}</span>{txt}</a></li>' for i, (hid, txt) in enumerate(secs))
        pill = (f'<nav class="toc-pill toc" aria-label="On this page" data-pill>'
                f'<ol class="tp-menu" id="tp-menu" hidden>{pill_items}</ol>'
                f'<div class="tp-bar"><button type="button" class="tp-arrow" data-pill-prev aria-label="Previous section">{icon("chevron-left", 16, 1.8)}</button>'
                f'<button type="button" class="tp-cur" data-pill-toggle aria-expanded="false" aria-controls="tp-menu">'
                f'<span class="tp-lines" aria-hidden="true"><i></i><i></i><i></i></span><span data-pill-label>Introduction</span></button>'
                f'<button type="button" class="tp-arrow" data-pill-next aria-label="Next section">{icon("chevron-right", 16, 1.8)}</button>'
                f'<i class="tp-progress" aria-hidden="true"></i></div></nav>')
        return article_html, pill

    def blog(self) -> None:
        rows = []
        for p in self.posts:
            pk = p.get("kind", "guide")
            label, _ = POST_KINDS.get(pk, ("Guide", "green"))
            group = "weekly" if pk in ("weekly", "report") else "deep-dive" if pk == "deep-dive" else "guides"
            mins = self.read_time(p["body"])
            tags_html = "".join(f'<span class="tag">{e(t)}</span>' for t in (p.get("tags") or [])[:4])
            rows.append(self.ow_card(
                {"kind": label, "title": p["title"], "dek": p["description"] or _two_sentences(p["body"]),
                 "url": f"/blog/{p['slug']}/", "date": p["date"], "mins": mins, "post": True},
                "#f0f0ee", big=not rows).replace('<a class="ow-card', f'<a data-blog-kind="{group}" class="ow-card', 1))
        tabs = ('<div class="blog-tabs" role="group" aria-label="Filter writing">'
                '<button type="button" class="f-chip on" data-blog-filter="all" aria-pressed="true">All</button>'
                '<button type="button" class="f-chip" data-blog-filter="guides" aria-pressed="false">Guides</button>'
                '<button type="button" class="f-chip" data-blog-filter="deep-dive" aria-pressed="false">Deep Dives</button>'
                '<button type="button" class="f-chip" data-blog-filter="weekly" aria-pressed="false">Weekly</button>'
                '</div>')
        p0 = self.posts[0] if self.posts else None
        hero = self.ed_hero([("/", "Index")], ["Writing", f"{len(self.posts)} posts", "By " + self.author["name"]],
                            "Writing on free developer plans", "Guides to $0 stacks, free database limits and weekly reports on what changed.", "",
                            self.index_band("emerald", f"{len(self.posts)} posts", "Long reads built from the same daily checks as the directory. Every limit links to its source.",
                                            [("#posts", "Read the posts"), ("/reads/", "All reads")],
                                            {"href": f"/blog/{p0['slug']}/", "kicker": f'Newest · {_short(p0["date"])}', "title": p0["title"],
                                             "dek": f"{self.read_time(p0['body'])} min read", "go": "Read the post"} if p0 else None))
        content = (f'<div id="posts">' + tabs + f'<div class="ow-cards">{"".join(rows)}</div></div>'
                   if rows else '<section class="panel pad"><p class="empty">The first guides and weekly reports are on their way.</p></section>')
        self.write("/blog/", content, hero=hero,
                   title="Writing: free developer stacks, limits & weekly reports",
                   description="Practical guides on $0 developer stacks, free database limits, and weekly reports on free-tier changes.")
        for p in self.posts:
            pk = p.get("kind", "guide")
            label, _ = POST_KINDS.get(pk, ("Guide", "green"))
            mins = self.read_time(p["body"])
            when = _short(p["date"]) or p["date"]
            tags_html = "".join(f'<span class="tag">{e(t)}</span>' for t in p.get("tags") or [])
            extra = f'<div class="post-meta-row"><span class="w-kind mono">{e(label)}</span>' + (f'<div class="tags">{tags_html}</div>' if tags_html else '') + '</div>'
            mentioned = []
            for sl in re.findall(r"/tool/([a-z0-9-]+)/", p["body"]):
                if sl in self.by_slug and self.by_slug[sl] not in mentioned:
                    mentioned.append(self.by_slug[sl])
            hero = self.ed_hero(
                [("/", "Index"), ("/blog/", "Writing")], [label, when, f"{mins} min read"], p["title"],
                p["description"] or _two_sentences(p["body"]),
                f'By <a href="{self.href("/about/")}" rel="author">{e(self.author["name"])}</a>' + (f'<span class="tags">{tags_html}</span>' if tags_html else ""),
                self.ed_band(TONES[TONE_ORDER[zlib.crc32(p["slug"].encode()) % len(TONE_ORDER)]], mentioned, "Tools in this post", label))
            more_posts = [o for o in self.posts if o["slug"] != p["slug"]][:3]
            more_html = (f'<section class="panel pad rv"><div class="group-head"><h2>More from Writing</h2>'
                         f'<a class="more" href="{self.href("/blog/")}">All posts {icon("arrow", 13)}</a></div><div class="ow-cards">'
                         + "".join(self.ow_card({"kind": POST_KINDS.get(o.get("kind", "guide"), ("Guide", "green"))[0], "title": o["title"],
                                                 "dek": o["description"] or _two_sentences(o["body"]), "url": f"/blog/{o['slug']}/",
                                                 "date": o["date"], "mins": self.read_time(o["body"]), "post": True}, "")
                                   for o in more_posts)
                         + '</div></section>') if more_posts else ""
            article_html, pill = self.reading(self._content_html(p["body"]))
            body = (f'<div class="wrap page post-page"><article class="prose post-body">{article_html}</article>{pill}{more_html}</div>')
            self.write(f"/blog/{p['slug']}/", body, hero=hero, bare=True, title=f"{p['title']} | Free Dev Tools",
                       description=p["description"] or plain(p["body"])[:155],
                       jsonld=[{"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
                                "datePublished": p["date"], "author": self.person(),
                                "mainEntityOfPage": self.abs(f"/blog/{p['slug']}/")}], lastmod=p["date"] or None)

    def about(self) -> None:
        a, site = self.author, self.cfg["site"]
        links = "".join(f'<a class="chip" href="{e(u)}" rel="me">{e(u.split("//")[1].split("/")[0].removeprefix("www."))}</a>'
                        for u in a.get("same_as", []))
        stats_inner = ('<dl class="ab-stats">'
                       f'<div><dt>Free plans tracked</dt><dd>{self.stats["tools"]}</dd></div>'
                       f'<div><dt>Pricing pages read</dt><dd>{self.checks_per_day}× a day</dd></div>'
                       f'<div><dt>Quoted word for word</dt><dd>{self.stats["verified"]}</dd></div>'
                       f'<div><dt>Free plans ended</dt><dd>{len(self.graveyard)}</dd></div></dl>')
        hero = self.ed_hero([("/", "Index")], ["Methodology", f"Updated {_short(self.stats['last_run'])}"], "How every free plan here is checked",
                            site["description"], f'Maintained by <a href="#steward">{e(a["name"])}</a>',
                            self.ed_band(TONES["sky"], [], "", "", stats_inner))
        body = f"""<article class="prose post-body" id="steward">
<h2>Editorial stewardship</h2>
<p><strong>{e(a['name'])}</strong>. {e(' '.join(a.get('bio', '').split()))}</p>
<div class="chips">{links}</div>
<h2>How verification works</h2>
<ol>
<li>Every tool's official pricing page is re-read {self.checks_per_day} times a day. Listings never rely on third-party reviews or stale blog posts.</li>
<li>A free plan is only marked as verified when the key limit can be quoted, word for word, directly from that official pricing page.</li>
<li>When a plan changes, the listing is updated and logged in the <a href="{self.href('/changes/')}">changelog</a>.</li>
<li>A free plan is only retired after two independent checks on different days agree. Then it moves to the <a href="{self.href('/graveyard/')}">Graveyard</a>.</li>
<li>A site that is slow or temporarily returns an error is never marked dead. Only repeated “page not found” responses across separate days count.</li>
</ol>
<h2>What we publish</h2>
<p>Alongside the directory we publish <a href="{self.href('/blog/')}">writing</a> and <a href="{self.href('/reads/')}">reads</a>: side-by-side comparisons, practical guides, and category breakdowns. Every number is checked against official pricing pages before publication.</p>
<h2>Independent and free</h2>
<p>No sponsored listings, no affiliate links, no sign-up wall. A tool is listed because its free plan is real and useful.</p>
</article>"""
        art, pill = self.reading(body.split(">", 1)[1].rsplit("</article>", 1)[0])
        body = f'<div class="wrap page post-page"><article class="prose post-body" id="steward">{art}</article>{pill}</div>'
        self.write("/about/", body, hero=hero, bare=True, title=f"Methodology & About Free Dev Tools ({a['name']})",
                   description=f"Free Dev Tools is built and maintained by {a['name']}. How daily pricing verification works.",
                   jsonld=[{"@context": "https://schema.org", "@type": "ProfilePage", "mainEntity": self.person()}])

    def search_index(self) -> None:
        index = {"tools": [{"n": t["name"], "u": f"/tool/{t['slug']}/", "d": domain(t["url"]), "c": self.cat_names.get(t["category"], ""),
                            "cc": self.cat_color.get(t["category"], "green"), "f": t["free_tier"][:120],
                            "v": tool_state(self.st(t)) == "verified",
                            "card": "yes" if t.get("card_required") is True else "no" if t.get("card_required") is False else "unknown",
                            "k": " ".join(t.get("tags", []))} for t in self.tools],
                 "cats": [{"n": c["name"], "u": f"/category/{c['slug']}/", "cc": self.cat_color[c["slug"]], "i": cat_icon(c["slug"]),
                           "count": len(c["tools"])} for c in self.categories],
                 "posts": [{"n": p["title"], "u": f"/blog/{p['slug']}/", "d": (p["description"] or plain(p["body"]))[:140],
                            "k": " ".join(p.get("tags", [])), "kind": p.get("kind", "guide"), "date": p["date"]} for p in self.posts],
                 "compares": [{"n": c["title"], "u": f"/compare/{c['slug']}/", "d": c["description"][:140],
                               "cc": self.cat_color.get(c["category"], "green")} for c in self.compares],
                 "pages": [{"n": n, "u": u} for n, u in [("Reads", "/reads/"), ("Graveyard", "/graveyard/"), ("Comparisons", "/compare/"), ("Changelog", "/changes/"),
                                                          ("Methodology", "/about/"), ("Writing", "/blog/")]]}
        (OUT / "search.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))

    def feed(self) -> None:
        items = []
        for p in self.posts[:20]:
            link = self.abs(f"/blog/{p['slug']}/")
            items.append((p["date"], p["title"], link, p["description"] or plain(p["body"])[:300]))
        for c in self.compares[:20]:
            items.append((c["date"], c["title"], self.abs(f"/compare/{c['slug']}/"), c["description"]))
        for ev in self.changes[::-1][:40]:
            if ev["type"] in ("removed", "reduced", "improved", "flagged", "added"):
                path = "/graveyard/" if ev["type"] == "removed" or ev["slug"] not in self.by_slug else f"/tool/{ev['slug']}/"
                link = self.abs(path)
                desc = ev.get("new") or ev.get("evidence") or ""
                items.append((ev["time"], f"{ev['name']}: {EVENT_LABELS[ev['type']]}", link + f"#{ev['time']}", desc))
        items.sort(key=lambda i: i[0], reverse=True)

        def rfc(value):
            v = _date_str(value)
            dt = parse_iso(v if "T" in v else (v + "T08:00:00Z" if v else "")) or self.now
            return format_datetime(dt)

        xml_items = "".join(f"<item><title>{e(t)}</title><link>{e(l)}</link><guid>{e(l)}</guid>"
                            f"<pubDate>{rfc(d)}</pubDate><description>{e(desc)}</description></item>"
                            for d, t, l, desc in items[:50])
        site = self.cfg["site"]
        (OUT / "feed.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{e(site["name"])}</title>'
            f'<link>{self.url}/</link><description>{e(site["tagline"])}</description><language>en</language>'
            f'<lastBuildDate>{format_datetime(self.now)}</lastBuildDate>{xml_items}</channel></rss>\n')

    def seo_files(self) -> None:
        urls = "".join(f"<url><loc>{self.abs(p)}</loc><lastmod>{d}</lastmod></url>" for p, d in self.pages)
        (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>'
                                         f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')
        (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {self.abs('/sitemap.xml')}\n")
        gfile = self.cfg.get("seo", {}).get("google_verification_file")
        if gfile:
            (OUT / gfile).write_text(f"google-site-verification: {gfile}")
        key = self.cfg.get("seo", {}).get("indexnow_key")
        if key:
            (OUT / f"{key}.txt").write_text(key)
        (OUT / ".nojekyll").write_text("")
        self.write("/404.html", f'<section class="panel pad"><p>Try the <a href="{self.href("/")}">full index of free tools</a>.</p></section>',
                   hero=self.ed_hero([("/", "Index")], ["404"], "Page not found", "This page moved or never existed.", "",
                                     self.index_band("cobalt", "404", "Try the directory or search for the tool you were after.",
                                                     [("/tools/", "Open the directory"), ("/", "Home")], None)), title="Not found | Free Dev Tools", description="Page not found.",
                   noindex=True)

    def build(self) -> int:
        if OUT.exists():
            shutil.rmtree(OUT)
        (OUT / "assets").mkdir(parents=True)
        for f in ASSETS.iterdir():
            shutil.copy(f, OUT / "assets" / f.name)
        self.home()
        self.directory()
        for cat in self.categories:
            self.category(cat)
            for tool in cat["tools"]:
                self.tool(cat, tool)
        self.changes_page()
        self.graveyard_page()
        self.blog()
        self.compare_pages()
        self.reads_page()
        self.about()
        self.search_index()
        self.feed()
        self.seo_files()
        return len(self.pages)
