"""Static website generator: tool pages, category guides, graveyard, changelog, blog, API, RSS, sitemap."""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import urllib.request
from email.utils import format_datetime
from pathlib import Path

from .catalog import DATA, ROOT, domain, load_changes, load_graveyard, now_utc, parse_iso
from .content import BLOG, COMPARE, EVENT_LABELS, GUIDES
from .markdown import plain, split_front_matter, to_html
from .view import short_date, stamp, summary, tool_state

OUT = ROOT / "site"
ASSETS = Path(__file__).parent / "assets"
e = html.escape


def _asset_version() -> str:
    h = hashlib.sha1()
    for name in ("style.css", "motion.js"):
        path = ASSETS / name
        if path.exists():
            h.update(path.read_bytes())
    return h.hexdigest()[:8]


ASSET_VERSION = _asset_version()
FONTS = ("https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:ital,wght@0,400..800;1,400"
         "&family=JetBrains+Mono:wght@400..600&display=swap")

STATE_TEXT = {"verified": "Verified", "review": "Under review", "dead": "Unreachable",
              "link_ok": "Link checked", "pending": "Queued"}

# Well-known names for the "tracking the free plans of" strip (only those present in the catalog are shown).
# The logo wall: well-known brands first. Logos come from Simple Icons (brand SVGs), falling back to the favicon.
POPULAR = {"vercel": "vercel", "github-pages": "github", "supabase": "supabase", "cloudflare-workers": "cloudflare",
           "netlify": "netlify", "mongodb-atlas": "mongodb", "firebase-firestore": "firebase", "render": "render",
           "google-gemini-api": "googlegemini", "hugging-face-spaces": "huggingface", "mistral-ai": "mistralai",
           "aws-lambda": "awslambda", "google-cloud-run": "googlecloud", "clerk": "clerk", "auth0": "auth0",
           "sentry": "sentry", "posthog": "posthog", "grafana-cloud": "grafana", "datadog": "datadog",
           "new-relic": "newrelic", "figma": "figma", "notion": "notion", "linear": "linear", "slack": "slack",
           "discord": "discord", "postman": "postman", "github-copilot-free": "githubcopilot", "replit": "replit",
           "stackblitz": "stackblitz", "codesandbox": "codesandbox", "circleci": "circleci", "gitlab-ci-cd": "gitlab",
           "cloudinary": "cloudinary", "upstash-redis": "upstash", "redis-cloud": "redis", "mailgun": "mailgun",
           "brevo": "brevo", "resend": "resend", "tailscale": "tailscale", "ngrok": "ngrok", "snyk": "snyk",
           "let-s-encrypt": "letsencrypt", "deno-deploy": "deno", "algolia": "algolia", "mapbox": "mapbox",
           "unsplash-api": "unsplash", "google-colab": "googlecolab", "kaggle-notebooks": "kaggle", "trello": "trello",
           "jira": "jira", "gitbook": "gitbook", "docusaurus": "docusaurus", "groq": "", "neon": "", "turso": "turso",
           "pinecone": "", "jetbrains-ides-non-commercial": "jetbrains", "browserstack-open-source": "browserstack"}

FEATURED = ["vercel", "supabase", "cloudflare-workers", "neon", "github-actions", "groq", "resend", "sentry",
            "clerk", "posthog", "figma", "mongodb-atlas"]


def icon(name: str, size: int = 16, stroke: float = 2.2) -> str:
    paths = {
        "arrow": '<line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/>',
        "check": '<polyline points="5 12.5 10 17.5 19 7.5"/>',
        "search": '<circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.2" y2="16.2"/>',
        "arrow-up-right": '<line x1="7" y1="17" x2="17" y2="7"/><polyline points="8 7 17 7 17 16"/>',
        "rss": '<path d="M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14"/><circle cx="6" cy="18" r="1.4"/>',
        "tag": '<path d="M3.6 12.3 12.3 3.6a2 2 0 0 1 1.4-.6H19a2 2 0 0 1 2 2v5.3a2 2 0 0 1-.6 1.4l-8.7 8.7a2 2 0 0 1-2.8 0l-5.3-5.3a2 2 0 0 1 0-2.8z"/><circle cx="16.5" cy="7.5" r="1.4"/>',
        "tomb": '<path d="M6 21V10a6 6 0 0 1 12 0v11z"/><path d="M4 21h16M12 9v6M9.5 11.5h5"/>',
        "pulse": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
        "braces": '<path d="M8 3.5H7a2 2 0 0 0-2 2V10a2 2 0 0 1-2 2 2 2 0 0 1 2 2v4.5a2 2 0 0 0 2 2h1M16 3.5h1a2 2 0 0 1 2 2V10a2 2 0 0 0 2 2 2 2 0 0 0-2 2v4.5a2 2 0 0 1-2 2h-1"/>',
        "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
        "moon": '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
        "star": '<polygon points="12 3.5 14.6 9 20.5 9.6 16 13.6 17.3 19.5 12 16.5 6.7 19.5 8 13.6 3.5 9.6 9.4 9"/>',
    }
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{paths[name]}</svg>')


GITHUB_ICON = ('<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 '
               '3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 '
               '1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 '
               '0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 '
               '3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>')
LOGO = ('<svg class="mark" viewBox="0 0 32 32" width="30" height="30" aria-hidden="true"><rect width="32" height="32" rx="9" fill="#0d1512"/>'
        '<path d="M6.6 15.3 15.3 6.6a2 2 0 0 1 1.4-.6H24a2 2 0 0 1 2 2v7.3a2 2 0 0 1-.6 1.4l-8.7 8.7a2 2 0 0 1-2.8 0l-7.3-7.3a2 2 0 0 1 0-2.8Z" fill="#4ade80"/>'
        '<circle cx="21.4" cy="10.6" r="1.9" fill="#0d1512"/><path d="m11.4 16.6 3.1 3.1 5.6-5.6" fill="none" stroke="#0d1512" '
        'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')

# Hand-drawn style illustration: the bot reading a plans page, stamping the free plan, and burying the dead ones.
ART = """<svg class="art" viewBox="0 0 520 430" fill="none" aria-hidden="true" focusable="false">
<path class="a-blob" d="M50 230C36 130 120 48 250 42s232 60 228 178-96 178-220 172S64 330 50 230z"/>
<ellipse class="a-shadow" cx="230" cy="398" rx="160" ry="9"/>
<rect class="a-accent" x="66" y="96" width="310" height="236" rx="18"/>
<rect class="a-paper a-line" x="50" y="80" width="310" height="236" rx="18"/>
<path class="a-line" d="M50 118H360"/>
<circle class="a-ink" cx="74" cy="99" r="4"/><circle class="a-ink" cx="90" cy="99" r="4"/><circle class="a-ink" cx="106" cy="99" r="4"/>
<rect class="a-line a-thin a-faint" x="134" y="90" width="150" height="18" rx="9"/>
<rect class="a-free a-line" x="72" y="136" width="128" height="160" rx="12"/>
<text class="a-text" x="90" y="168">Free</text>
<text class="a-text a-big" x="88" y="208">$0</text>
<path class="a-line a-thin" d="M90 232h80M90 252h62M90 272h72"/>
<rect class="a-scan" x="82" y="224" width="104" height="16" rx="5"/>
<rect class="a-paper a-line a-dim" x="214" y="136" width="128" height="160" rx="12"/>
<text class="a-text a-dim" x="232" y="168">Pro</text>
<text class="a-text a-big a-dim" x="230" y="208">$25</text>
<path class="a-line a-thin a-faint" d="M232 232h80M232 252h62M232 272h72"/>
<g class="a-bob"><circle class="a-glass a-line" cx="196" cy="252" r="28"/><path class="a-line a-handle" d="M216 272l24 24"/><path class="a-line a-thin a-shine" d="M182 240a16 16 0 0 1 12-6"/></g>
<g class="a-pop"><circle class="a-tick-bg" cx="200" cy="138" r="21"/><path class="a-tick" d="M190 138l7 7 13-14"/></g>
<path class="a-trail" d="M362 154c36-10 54-34 62-62"/>
<g class="a-bob a-late"><path class="a-paper a-line" d="M404 66l44-18-12 40-10-12-22-10z"/><path class="a-line a-thin" d="M436 88l-4-18"/></g>
<text class="a-text a-small" x="372" y="40">alert opened</text>
<path class="a-trail" d="M360 260c46 6 74 28 86 64"/>
<g class="a-bob a-later"><path class="a-paper a-line" d="M424 364v-42a26 26 0 0 1 52 0v42z"/><text class="a-text a-rip" x="450" y="348" text-anchor="middle">RIP</text></g>
<path class="a-line" d="M404 366h92"/>
<g class="a-clock"><circle class="a-paper a-line" cx="104" cy="370" r="24"/><path class="a-line a-hand" d="M104 356v14l9 6"/></g>
<text class="a-text a-small" x="140" y="376">every hour, all day</text>
<path class="a-line a-thin a-twinkle" d="M40 74v18M31 83h18"/>
<path class="a-line a-thin a-twinkle a-late" d="M496 226v16M488 234h16"/>
<circle class="a-line a-thin" cx="300" cy="40" r="5"/>
<circle class="a-ink" cx="36" cy="292" r="3.5"/>
</svg>"""

# One colour per category, used sparingly (icon tiles, dots, hover glow). Fixed order, never cycled by rank.
PALETTE = ["blue", "violet", "teal", "amber", "pink", "orange", "sky", "green"]

CAT_ICONS = {
    "static-hosting": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    "app-hosting": '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
    "databases": '<ellipse cx="12" cy="5.5" rx="8" ry="2.8"/><path d="M4 5.5v13c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8v-13M4 12c0 1.5 3.6 2.8 8 2.8s8-1.3 8-2.8"/>',
    "auth": '<rect x="4.5" y="10.5" width="15" height="10" rx="2.5"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3M12 14.5v2.5"/>',
    "ai-apis": '<path d="M11 3.5l1.8 4.7 4.7 1.8-4.7 1.8L11 16.5l-1.8-4.7L4.5 10l4.7-1.8z"/><path d="M18 14.5l.8 2 2 .8-2 .8-.8 2-.8-2-2-.8 2-.8z"/>',
    "ai-infra": '<rect x="6" y="6" width="12" height="12" rx="2.5"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 2.5v3.5M15 2.5v3.5M9 18v3.5M15 18v3.5M2.5 9h3.5M2.5 15h3.5M18 9h3.5M18 15h3.5"/>',
    "email": '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M3.5 7l8.5 6 8.5-6"/>',
    "storage-cdn": '<path d="M7 18.5a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 9.3a4.6 4.6 0 0 1-.5 9.2z"/><path d="M12 11v5M9.8 13.8 12 16l2.2-2.2"/>',
    "backend-services": '<path d="M13 2.5 4.5 13.5h6.5l-1 8 8.5-11h-6.5z"/>',
    "ci-cd": '<circle cx="6" cy="6" r="2.5"/><circle cx="6" cy="18" r="2.5"/><circle cx="18" cy="8" r="2.5"/><path d="M6 8.5v7M18 10.5a6 6 0 0 1-6 6H8.5"/>',
    "monitoring": '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
    "analytics": '<path d="M4 4v16h16"/><path d="M8.5 16v-4M13 16V8M17.5 16v-6.5"/>',
    "dev-tools": '<rect x="3" y="4" width="18" height="16" rx="2.5"/><path d="M7.5 10l2.5 2-2.5 2M12.5 14.5h4"/>',
    "testing-quality": '<path d="M9.5 3h5M10.5 3v6l-5.4 9.2A2 2 0 0 0 6.8 21h10.4a2 2 0 0 0 1.7-2.8L13.5 9V3"/><path d="M7.6 15h8.8"/>',
    "networking-security": '<path d="M12 21.5s7.5-3.4 7.5-9.5V5.5L12 2.5 4.5 5.5V12c0 6.1 7.5 9.5 7.5 9.5z"/><path d="M9 12l2 2 4-4"/>',
    "design": '<circle cx="12" cy="12" r="9"/><circle cx="8" cy="10" r="1.2"/><circle cx="12" cy="7.5" r="1.2"/><circle cx="16" cy="10" r="1.2"/><path d="M12 21a2.5 2.5 0 0 1 0-5h1.5a3 3 0 0 0 3-3"/>',
    "docs-collaboration": '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
    "apis-data": '<path d="M8 3.5H7a2 2 0 0 0-2 2V10a2 2 0 0 1-2 2 2 2 0 0 1 2 2v4.5a2 2 0 0 0 2 2h1M16 3.5h1a2 2 0 0 1 2 2V10a2 2 0 0 0 2 2 2 2 0 0 0-2 2v4.5a2 2 0 0 1-2 2h-1"/>',
}


def cat_icon(slug: str, size: int = 20) -> str:
    body = CAT_ICONS.get(slug, CAT_ICONS["dev-tools"])
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" '
            f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{body}</svg>')


# A moonlit graveyard, drawn in the same hand-drawn line style (light strokes on the ink band).
GRAVE_ART = """<svg class="art g-art" viewBox="0 0 420 250" fill="none" aria-hidden="true" focusable="false">
<circle class="g-moon" cx="352" cy="52" r="26"/><circle class="g-moon-cut" cx="364" cy="44" r="22"/>
<path class="g-line g-thin g-twinkle" d="M60 40v14M53 47h14"/><path class="g-line g-thin g-twinkle late" d="M250 26v12M244 32h12"/>
<circle class="g-dot" cx="300" cy="96" r="2.5"/><circle class="g-dot" cx="120" cy="70" r="2"/>
<path class="g-hill" d="M0 222c60-30 140-36 210-26s140 4 210-14v68H0z"/>
<g class="g-sway"><path class="g-stone g-line" d="M70 214v-62a34 34 0 0 1 68 0v62z"/><text class="g-text" x="104" y="176" text-anchor="middle">RIP</text><path class="g-line g-thin" d="M88 192h32M92 202h24"/></g>
<g class="g-sway late"><path class="g-stone g-line" d="M168 216v-86a42 42 0 0 1 84 0v86z"/><text class="g-text big" x="210" y="152" text-anchor="middle">$0</text><path class="g-line g-thin" d="M188 172h44M192 184h36M196 196h28"/></g>
<g class="g-sway later"><path class="g-stone g-line" d="M286 216v-52h56v52z"/><path class="g-line" d="M314 150v-26M304 132h20"/><path class="g-line g-thin" d="M298 182h32M302 194h24"/></g>
<g class="g-ghost"><path class="g-ghost-body g-line" d="M356 150v-34a22 22 0 0 1 44 0v34l-7-6-7 6-7-6-7 6-8-6z"/><circle class="g-eye" cx="371" cy="116" r="2.6"/><circle class="g-eye" cx="385" cy="116" r="2.6"/></g>
<path class="g-line g-thin" d="M40 218c4-8 6-8 8 0M150 220c4-8 6-8 8 0M262 218c4-8 6-8 8 0M362 214c4-8 6-8 8 0"/>
</svg>"""

# "You hear first": a notification card leaves the bot, a star and the feed glow.
CLOSE_ART = """<svg class="art c-art" viewBox="0 0 440 320" fill="none" aria-hidden="true" focusable="false">
<path class="a-blob" d="M40 170C30 90 110 30 220 28s210 50 206 150-86 140-200 136S50 250 40 170z"/>
<rect class="c-card-back" x="96" y="118" width="260" height="78" rx="18" transform="rotate(-5 226 157)"/>
<g class="a-bob"><rect class="a-paper a-line" x="80" y="100" width="270" height="82" rx="18"/>
<circle class="c-badge" cx="122" cy="141" r="20"/><path class="c-badge-ico" d="M113 141l6 6 11-12"/>
<text class="a-text" x="156" y="135">Free plan changed</text><text class="a-text a-small" x="156" y="158">you hear about it first</text></g>
<g class="a-bob a-late"><rect class="a-paper a-line" x="190" y="214" width="170" height="58" rx="16"/>
<path class="c-rss a-line" d="M212 255a14 14 0 0 0-14-14M222 255a24 24 0 0 0-24-24"/><circle class="c-rss-dot" cx="200" cy="253" r="3"/>
<text class="a-text a-small" x="236" y="248">RSS · JSON API</text></g>
<g class="c-star-g"><path class="c-star a-line" d="M368 34l9.5 19.2 21.2 3.1-15.3 15 3.6 21.1L368 82.4l-19 10 3.6-21.1-15.3-15 21.2-3.1z"/></g>
<path class="a-trail" d="M350 120c18-14 22-28 18-40"/>
<path class="a-line a-thin a-twinkle" d="M58 64v16M50 72h16"/><path class="a-line a-thin a-twinkle a-late" d="M410 200v14M403 207h14"/>
<circle class="a-ink" cx="60" cy="250" r="3.5"/><circle class="a-line a-thin" cx="160" cy="40" r="5"/>
</svg>"""


def github_stars(repo: str) -> int | None:
    """Star count for the nav button. Optional: any failure just hides the number."""
    headers = {"User-Agent": "free-dev-tools", "Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}", headers=headers)
        with urllib.request.urlopen(req, timeout=6) as resp:
            return int(json.load(resp).get("stargazers_count"))
    except Exception:  # noqa: BLE001 - network is optional at build time
        return None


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
        self.pages: list[tuple[str, str]] = []  # (path, lastmod) for the sitemap
        self.now = now_utc()
        self.stats = summary(categories, status)
        self.posts = self._load_posts()
        self.compares = self._load_compares()
        self.cat_names = {c["slug"]: c["name"] for c in categories}
        self.cat_color = {c["slug"]: PALETTE[i % len(PALETTE)] for i, c in enumerate(categories)}
        checks = cfg["checks"]
        self.run_every = int(checks.get("every_hours", 6))          # hours between scheduled runs
        self.run_minute = int(checks.get("cron_minute", 23))        # minute past the hour they start
        self.checks_per_day = max(1, 24 // (self.run_every * checks["shards"]))  # how often each tool is re-read
        self.stars = github_stars(cfg["site"]["repo"]) if os.environ.get("FDT_OFFLINE") != "1" else None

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
            posts.append({"slug": path.stem, "title": meta.get("title", path.stem), "date": str(meta.get("date", "")),
                          "description": meta.get("description", ""), "body": body})
        return posts

    def _load_compares(self) -> list[dict]:
        out = []
        for path in sorted(COMPARE.glob("*.md")) if COMPARE.exists() else []:
            meta, body = split_front_matter(path.read_text())
            if meta.get("a") in self.by_slug and meta.get("b") in self.by_slug:
                out.append({"slug": path.stem, "title": meta.get("title", path.stem), "date": str(meta.get("date", "")),
                            "description": meta.get("description", ""), "a": meta["a"], "b": meta["b"],
                            "category": meta.get("category", ""), "body": body})
        return sorted(out, key=lambda c: c["date"], reverse=True)

    def guide(self, cat: dict) -> tuple[dict, str]:
        path = GUIDES / f"{cat['slug']}.md"
        return split_front_matter(path.read_text()) if path.exists() else ({}, "")

    def person(self) -> dict:
        a = self.author
        return {"@type": "Person", "name": a["name"], "url": a["url"], "sameAs": a.get("same_as", []),
                "description": " ".join(a.get("bio", "").split())}

    def logo(self, tool: dict, size: str = "") -> str:
        """Tool logo from its favicon, with the first letter underneath as a fallback."""
        d = domain(tool["url"])
        return (f'<span class="logo {size}" data-l="{e(tool["name"][:1].upper())}" aria-hidden="true">'
                f'<img src="https://www.google.com/s2/favicons?domain={e(d)}&amp;sz=64" alt="" width="64" height="64" '
                f'loading="lazy" decoding="async" onerror="this.remove()"></span>')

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
                  icon_html: str = "", ghost: str = "") -> str:
        trail = ""
        if crumbs:
            parts = [f'<a href="{self.href(p)}">{e(n)}</a>' for p, n in crumbs]
            trail = f'<p class="crumbs">{" <span>/</span> ".join(parts)}</p>'
        ghost_html = f'<span class="ghost" aria-hidden="true">{e(ghost)}</span>' if ghost else ""
        return (f'<section class="hero-wrap wrap"><div class="stage stage-sm">{ghost_html}{trail}'
                f'<div class="title-row">{icon_html}<h1 class="h1 sm"><span class="line"><span>{title}</span></span></h1></div>'
                + (f'<p class="lede">{lead}</p>' if lead else "") + extra + "</div></section>")

    def layout(self, path: str, body: str, title: str, description: str, jsonld: list, noindex: bool, hero: str) -> str:
        site, a = self.cfg["site"], self.author
        canonical = self.abs(path)
        verification = self.cfg.get("seo", {}).get("google_site_verification")
        ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": site["name"], "url": self.url + "/",
               "description": site["description"], "inLanguage": site.get("language", "en"),
               "author": self.person(), "publisher": self.person()}] + jsonld
        nav = [("/#tools", "Tools"), ("/reads/", "Reads"), ("/compare/", "Compare"), ("/graveyard/", "Graveyard"),
               ("/changes/", "Changes"), ("/about/", "About")]
        nav_html = "".join(f'<a href="{self.href(p)}"{" aria-current=page" if p == path else ""}>{n}</a>' for p, n in nav)
        og = (f'<meta property="og:image" content="{self.abs("/assets/og.png")}">'
              f'<meta name="twitter:image" content="{self.abs("/assets/og.png")}">'
              if (ASSETS / "og.png").exists() else "")
        stars = f'<span class="stars">{self.stars:,}</span>' if self.stars else ""
        repo = site["repo"]
        v = ASSET_VERSION
        return f"""<!doctype html>
<html lang="{site.get('language', 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="author" content="{e(a['name'])}">
<meta name="theme-color" content="#f7f8f6" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#0b100e" media="(prefers-color-scheme: dark)"><meta name="color-scheme" content="light dark">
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
<script>(function(d){{try{{var t=localStorage.getItem('theme')}}catch(e){{}}d.dataset.theme=t||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')}})(document.documentElement)</script>
<script>(function(d){{if(!matchMedia('(prefers-reduced-motion: reduce)').matches&&'IntersectionObserver' in window){{d.classList.add('mo-on');setTimeout(function(){{if(!window.__mo)d.classList.add('mo-done')}},3500)}}}})(document.documentElement)</script>
<meta property="og:type" content="website">
<meta property="og:site_name" content="{e(site['name'])}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{canonical}">
{og}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:creator" content="@{e(a.get('twitter', 'SaiDixitNaidu'))}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body data-base="{self.base}">
<div class="loadbar" aria-hidden="true"></div>
<header class="topbar"><nav class="wrap nav" aria-label="Main">
<a class="brand" href="{self.href('/')}">{LOGO}<span>Free Dev Tools</span></a>
<div class="links">{nav_html}</div>
<button class="nav-search" type="button" data-cmdk aria-label="Search">{icon("search", 16, 2.4)}<span>Search</span><kbd>⌘K</kbd></button>
<button class="theme" type="button" data-theme-toggle aria-label="Switch light or dark theme"><span class="i-sun">{icon("sun", 18, 2)}</span><span class="i-moon">{icon("moon", 18, 2)}</span></button>
<a class="gh" href="https://github.com/{repo}">{GITHUB_ICON}<span class="gh-label">Star</span>{stars}</a>
</nav></header>
{hero}
<main>
{body}
</main>
<footer class="foot rv"><div class="wrap">
<div class="foot-grid">
<div class="foot-brand"><a class="brand" href="{self.href('/')}">{LOGO}<span>Free Dev Tools</span></a>
<p>{e(site['tagline'])}</p>
<p class="muted">Built and maintained by <a href="{self.href('/about/')}" rel="author">{e(a['name'])}</a>.</p></div>
<div><h4>Directory</h4><a href="{self.href('/#tools')}">All tools</a><a href="{self.href('/graveyard/')}">Graveyard</a><a href="{self.href('/changes/')}">Changelog</a><a href="{self.href('/compare/')}">Comparisons</a><a href="{self.href('/reads/')}">Reads</a><a href="{self.href('/blog/')}">Weekly reports</a></div>
<div><h4>Open data</h4><a href="{self.href('/api/')}">JSON API</a><a href="{self.abs('/feed.xml')}">RSS feed</a><a href="https://github.com/{repo}">Source code</a><a href="https://github.com/{repo}/issues/new?template=suggest-tool.yml">Suggest a tool</a></div>
<div><h4>Project</h4><a href="{self.href('/about/')}">How it works</a><a href="{e(a['url'])}" rel="me">{e(a['name'])}</a><a href="https://github.com/{repo}/blob/main/LICENSE">License</a></div>
</div>
<div class="fine"><span class="mono"><i class="pulse"></i>Last check {e(stamp(self.stats['last_run']))}</span><span class="mono">Code MIT · Data CC BY 4.0 · Runs on free tiers, $0/month</span></div>
</div></footer>
<div class="cmdk" id="cmdk" hidden><div class="cmdk-backdrop" data-close></div>
<div class="cmdk-panel" role="dialog" aria-modal="true" aria-label="Search">
<label class="cmdk-input">{icon("search", 20, 2.2)}<input id="cmdk-q" type="text" placeholder="Search {len(self.tools)} tools, categories and pages…" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="cmdk-list"><kbd>esc</kbd></label>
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
        mark = icon("check", 12, 3) if state == "verified" else "<i></i>"
        return f'<span class="status {state}">{mark}{e(text)}</span>'

    def card(self, tool: dict, i: int = 0) -> str:
        st = self.st(tool)
        state = tool_state(st)
        card = tool.get("card_required")
        search = " ".join([tool["name"], tool["description"], tool["free_tier"], " ".join(tool.get("tags", [])),
                           self.cat_names.get(tool["category"], "")]).lower()
        pay = {True: '<span class="tag warn">Card required</span>', False: '<span class="tag">No credit card</span>'}.get(card, "")
        pill = self.status_tag(tool) if state in ("verified", "review", "dead") else ""
        return (f'<a class="card" style="--i:{min(i, 11)}" href="{self.href("/tool/" + tool["slug"] + "/")}" data-search="{e(search)}" '
                f'data-card="{"yes" if card else "no"}" data-state="{state}">'
                f'<span class="c-top">{self.logo(tool)}<span class="c-name"><strong>{e(tool["name"])}</strong>'
                f'<small>{e(domain(tool["url"]))}</small></span>{pill}</span>'
                f'<span class="c-free">{e(tool["free_tier"])}</span>'
                f'<span class="c-foot">{pay}<span class="c-go">Details {icon("arrow", 14)}</span></span></a>')

    def grid(self, cat: dict, tools: list[dict] | None = None, heading: str | None = None, link: bool = True) -> str:
        tools = tools if tools is not None else cat["tools"]
        more = (f'<a class="more" href="{self.href("/category/" + cat["slug"] + "/")}">Best free {e(cat["name"].lower())} {icon("arrow", 14)}</a>'
                if link else "")
        return (f'<section class="group rv cc-{self.cat_color.get(cat["slug"], "green")}" id="{cat["slug"]}"><div class="group-head">{self.cat_tile(cat["slug"])}<h2>{e(heading or cat["name"])}</h2>'
                f'<span class="count">{len(tools)}</span>{more}</div>'
                f'<div class="cards">{"".join(self.card(t, i) for i, t in enumerate(tools))}</div></section>')

    def change_list(self, events: list[dict], limit: int | None = None) -> str:
        items = []
        for ev in events:
            if ev["type"] not in EVENT_LABELS:
                continue
            detail = ""
            if ev.get("new"):
                detail = f'<small>Now: {e(ev["new"])}</small>'
            elif ev.get("evidence"):
                detail = f'<small>“{e(ev["evidence"])}”</small>'
            tool = self.by_slug.get(ev["slug"])
            logo = self.logo(tool, "sm") if tool else ""
            items.append(f'<li style="--i:{min(len(items), 11)}"><time class="mono">{e(short_date(ev["date"]) or ev["date"])}</time><span class="ev-body">{logo}<span>'
                         f'<a href="{self.href("/tool/" + ev["slug"] + "/")}">{e(ev["name"])}</a> '
                         f'<span class="ev {ev["type"]}">{EVENT_LABELS[ev["type"]]}</span>{detail}</span></span></li>')
            if limit and len(items) >= limit:
                break
        return f'<ul class="feed">{"".join(items)}</ul>' if items else ""

    def _snapshot_lines(self, slug: str, limit: int = 7) -> list[str]:
        """Plan-related lines from the latest snapshot of a tool's plans page."""
        path = DATA / "snapshots" / f"{slug}.txt"
        if not path.exists():
            return []
        lines = [ln.strip() for ln in path.read_text().splitlines()[1:] if 8 <= len(ln.strip()) <= 64]
        useful = [ln for ln in lines if re.search(r"\d|free", ln, re.I)]
        return useful[:limit]

    def brand(self, tool: dict) -> str:
        """A crisp brand mark: Simple Icons SVG when there is one, else the site's favicon, else the initial."""
        fav = f"https://www.google.com/s2/favicons?domain={domain(tool['url'])}&amp;sz=128"
        si = POPULAR.get(tool["slug"])
        src = f"https://cdn.simpleicons.org/{si}" if si else fav
        return (f'<span class="bmark" data-l="{e(tool["name"][:1].upper())}"><img src="{src}" data-fb="{fav}" alt="" loading="lazy" '
                f'width="40" height="40" onerror="if(this.dataset.fb&&this.src!==this.dataset.fb.replace(/&amp;/g,\'&\')){{this.src=this.dataset.fb}}else{{this.remove()}}"></span>')

    @staticmethod
    def read_time(text: str) -> int:
        return max(2, round(len(text.split()) / 200) + 1)

    def reads(self) -> list[dict]:
        """Everything worth reading, newest first: comparisons, category guides, the Graveyard, weekly reports."""
        out = []
        for c in self.compares:
            a, b = self.by_slug[c["a"]], self.by_slug[c["b"]]
            dek = plain(c["body"]).split(". ")[0].strip().rstrip(".") + "."
            out.append({"kind": "Compare", "title": f"{a['name']} vs {b['name']}: which free plan is better?",
                        "dek": dek, "url": f"/compare/{c['slug']}/", "date": c["date"], "mins": self.read_time(c["body"]),
                        "color": self.cat_color.get(c["category"], "green"), "tools": [a, b], "vs": True})
        month = self.now.strftime("%B %Y")
        for cat in self.categories:
            meta, md = self.guide(cat)
            out.append({"kind": "Guide", "title": meta.get("title") or f"Best free {cat['name'].lower()} for developers ({month})",
                        "dek": cat["description"], "url": f"/category/{cat['slug']}/",
                        "date": str(meta.get("updated") or (self.stats.get("last_run") or "")[:10]),
                        "mins": self.read_time(md + " ".join(t["free_tier"] for t in cat["tools"])),
                        "color": self.cat_color[cat["slug"]], "tools": cat["tools"][:3], "cat": cat["slug"]})
        if self.graveyard:
            out.append({"kind": "Story", "title": f"The Free Tier Graveyard: {len(self.graveyard)} free plans that disappeared",
                        "dek": "Heroku, PlanetScale and more: when each free plan ended, why, and what developers moved to.",
                        "url": "/graveyard/", "date": self.graveyard[0].get("date", ""), "mins": self.read_time(" ".join(g["what_happened"] for g in self.graveyard)),
                        "color": "ink", "tools": [], "grave": True})
        for p in self.posts:
            out.append({"kind": "Report", "title": p["title"], "dek": p["description"], "url": f"/blog/{p['slug']}/",
                        "date": p["date"], "mins": self.read_time(p["body"]), "color": "blue", "tools": []})
        rank = {"Compare": 0, "Story": 1, "Report": 1, "Guide": 2}
        return sorted(out, key=lambda r: (rank[r["kind"]], -int((r["date"] or "0").replace("-", "")[:8] or 0)))

    def cover(self, r: dict) -> str:
        """Generated cover art: category colour, big brand marks, a pattern. No stock photos needed."""
        if r.get("vs"):
            a, b = r["tools"]
            art = f'<span class="cv-pair">{self.brand(a)}<i class="cv-vs">vs</i>{self.brand(b)}</span>'
        elif r.get("grave"):
            art = f'<span class="cv-rip">RIP</span>'
        elif r.get("cat"):
            art = (f'<span class="cv-cat">{cat_icon(r["cat"], 34)}</span>'
                   f'<span class="cv-stack">{"".join(self.brand(t) for t in r["tools"])}</span>')
        else:
            art = f'<span class="cv-cat">{icon("pulse", 34, 2)}</span>'
        return f'<span class="cover cc-{r["color"]}" aria-hidden="true"><span class="cv-grid"></span>{art}</span>'

    def read_card(self, r: dict, big: bool = False, i: int = 0) -> str:
        when = short_date(r["date"]) if r.get("date") else ""
        return (f'<a class="read{" big" if big else ""}" style="--i:{i}" href="{self.href(r["url"])}">{self.cover(r)}'
                f'<span class="read-body"><span class="kicker cc-{r["color"]}">{e(r["kind"])}</span>'
                f'<span class="read-title">{e(r["title"])}</span><span class="read-dek">{e(r["dek"])}</span>'
                f'<span class="read-meta mono">{e(when)}{" · " if when else ""}{r["mins"]} min read</span></span></a>')

    def reads_page(self) -> None:
        items = self.reads()
        kinds = [("Compare", "Head to head"), ("Guide", "Guides"), ("Story", "Stories"), ("Report", "Reports")]
        secs = []
        for k, label in kinds:
            group = [r for r in items if r["kind"] == k]
            if group:
                secs.append(f'<section class="reads-sec rv"><div class="sec-head"><h2 class="h3">{label}</h2><span class="mono muted">{len(group)}</span></div>'
                            f'<div class="read-grid">{"".join(self.read_card(r, i=i) for i, r in enumerate(group))}</div></section>')
        hero = self.page_hero("Reads", "Comparisons, guides and stories about free developer plans. Short, specific, and kept current.", ghost="Aa")
        self.write("/reads/", "".join(secs), hero=hero, bare=False, title="Reads: free developer plan guides and comparisons",
                   description="Guides and side-by-side comparisons of free developer plans: hosting, databases, auth, AI APIs and more, kept current.")

    # --- pages --------------------------------------------------------------------------------
    def cat_tile(self, slug: str, size: str = "") -> str:
        return f'<span class="cat-ico {size} cc-{self.cat_color.get(slug, "green")}" aria-hidden="true">{cat_icon(slug)}</span>'

    def timeline(self) -> str:
        """The Graveyard on a 2022-2026 line: pins alternate above and below so names don't collide."""
        dated = sorted((g for g in self.graveyard if g.get("date")), key=lambda g: g["date"])
        if not dated:
            return ""
        start_year = min(int(g["date"][:4]) for g in dated)
        end_year = max(int(g["date"][:4]) for g in dated) + 1
        span = (end_year - start_year) * 12

        def x(date: str) -> float:
            y, m, d = (int(p) for p in date.split("-"))
            return round(((y - start_year) * 12 + (m - 1) + d / 31) / span * 100, 2)
        years = "".join(f'<span style="left:{(y - start_year) * 12 / span * 100:.2f}%">{y}</span>' for y in range(start_year, end_year + 1))
        levels = ["up", "down", "up tall", "down tall"]
        pins = "".join(
            f'<a class="tl-pin {levels[i % 4]}{" edge-r" if x(g["date"]) > 82 else ""}{" edge-l" if x(g["date"]) < 10 else ""}" '
            f'style="--x:{x(g["date"])}%;--i:{i}" href="{self.href("/graveyard/")}" title="{e(g["what_happened"])}">'
            f'<span class="tl-tag"><b>{e(g["name"])}</b><time class="mono">{e(short_date(g["date"]))}</time></span>'
            f'<span class="tl-stem"></span><span class="tl-dot"></span></a>'
            for i, g in enumerate(dated))
        return (f'<div class="tl rv" role="img" aria-label="Timeline of removed free tiers, {start_year} to {end_year - 1}">'
                f'<div class="tl-track"><svg class="tl-line" viewBox="0 0 1000 4" preserveAspectRatio="none"><path d="M0 2H1000" pathLength="1"/></svg>'
                f'{pins}</div><div class="tl-years mono">{years}</div></div>')

    def home(self) -> None:
        s = self.stats
        repo = self.cfg["site"]["repo"]
        arrow = icon("arrow", 18, 2.5)

        # Live log: most recently verified tools first, then most recently checked.
        def key(t):
            st = self.st(t)
            return (bool(st.get("verified")), st.get("verified") or "", st.get("checked") or "")
        recent = sorted(self.tools, key=key, reverse=True)[:7]
        log_rows = "".join(
            f'<a class="log-row" style="--i:{i}" href="{self.href("/tool/" + t["slug"] + "/")}">{self.logo(t, "sm")}'
            f'<span class="l-name">{e(t["name"])}</span><span class="l-free">{e(t["free_tier"])}</span>'
            f'{self.status_tag(t)}<time class="l-when mono" datetime="{e(self.st(t).get("verified") or self.st(t).get("checked") or "")}">'
            f'{e(short_date(self.st(t).get("verified") or self.st(t).get("checked")))}</time></a>'
            for i, t in enumerate(recent))

        featured = [self.by_slug[x] for x in FEATURED if x in self.by_slug]
        wall_tools = [self.by_slug[x] for x in POPULAR if x in self.by_slug][:40]
        wall = "".join(f'<a class="wall-item" style="--i:{i % 10}" href="{self.href("/tool/" + t["slug"] + "/")}">{self.brand(t)}'
                       f'<span class="w-name">{e(t["name"])}</span><span class="w-free mono">{"No card" if t.get("card_required") is False else "Free plan"}</span></a>'
                       for i, t in enumerate(wall_tools))
        others = [t for t in self.tools if t["slug"] not in POPULAR][:48]
        others_html = "".join(f'<a class="brandlogo" href="{self.href("/tool/" + t["slug"] + "/")}">{self.logo(t, "sm")}<span>{e(t["name"])}</span></a>' for t in others)
        reads = self.reads()
        lead_read = reads[0] if reads else None
        rest = [r for r in reads if r is not lead_read]
        mix = ([r for r in rest if r["kind"] == "Compare"][:3] + [r for r in rest if r["kind"] in ("Story", "Report")][:1]
               + [r for r in rest if r["kind"] == "Guide"][:2])
        reads_html = ((self.read_card(lead_read, big=True) if lead_read else "")
                      + f'<div class="read-grid">{"".join(self.read_card(r, i=i) for i, r in enumerate(mix))}</div>')
        logos = "".join(f'<a class="brandlogo" href="{self.href("/tool/" + t["slug"] + "/")}">{self.logo(t, "sm")}<span>{e(t["name"])}</span></a>'
                        for t in featured)
        marquee = f'<div class="marquee" aria-label="Some of the tools tracked"><div class="marquee-track">{logos}{logos.replace("<a ", "<a aria-hidden=true tabindex=-1 ")}</div></div>'
        floaters = "".join(f'<a class="float f{i + 1}" href="{self.href("/tool/" + t["slug"] + "/")}" tabindex="-1" aria-hidden="true">{self.logo(t, "xl")}</a>'
                           for i, t in enumerate(featured[:6]))

        # "How it works" visuals use real data from the latest checks.
        demo = next((t for t in self.tools if (self.st(t).get("audit") or {}).get("evidence")), None) \
            or self.by_slug.get("supabase") or self.tools[0]
        demo_lines = self._snapshot_lines(demo["slug"]) or [demo["free_tier"]]
        nums = set(re.findall(r"\d[\d,.]*", demo["free_tier"]))

        def score(ln):  # lines sharing the listing's numbers (longer numbers count more) make the best demo
            shared = nums & set(re.findall(r"\d[\d,.]*", ln))
            return (len(shared), sum(len(n) for n in shared), bool(re.search(r"\d", ln)))
        quote = (self.st(demo).get("audit") or {}).get("evidence") or max(demo_lines, key=score)
        page_lines = "".join(f'<li{" class=hit" if ln in quote or quote in ln else ""}>{e(ln)}</li>' for ln in demo_lines)
        g1 = self.graveyard[0]["name"] if self.graveyard else "A tool"
        latest = self.graveyard[0] if self.graveyard else None
        announce = (f'<a class="announce" href="{self.href("/graveyard/")}"><span class="badge">Graveyard</span>'
                    f'<span>{e(latest["name"])} ended its free plan · {e(short_date(latest["date"]))}</span>{icon("arrow", 14)}</a>') if latest else ""

        questions = [
            (f"/tool/{demo['slug']}/", f"Is {demo['name']} still free?", "One page per tool: the free plan, the limits, and the date it was last confirmed.", "Tool pages", "tag", "green"),
            ("/graveyard/", "Which free tiers died?", "Every free plan that was removed, with the date and what to use instead.", "Graveyard", "tomb", "pink"),
            ("/changes/", "What changed this week?", "Every free plan we saw grow, shrink or disappear, as it happened.", "Changelog", "pulse", "blue"),
            ("/api/", "Can I use the data?", "Yes. Free JSON, no key, updated every hour, under CC BY 4.0.", "API", "braces", "violet"),
        ]
        qs = "".join(f'<li style="--i:{i}"><a href="{self.href(p)}"><span class="q"><span class="cat-ico cc-{c}">{icon(ic, 20, 2)}</span>{e(q)}</span>'
                     f'<span class="q-text">{e(t)}</span><span class="q-where">{e(w)} {arrow}</span></a></li>'
                     for i, (p, q, t, w, ic, c) in enumerate(questions))

        cat_cards = "".join(
            f'<a class="cat-card cc-{self.cat_color[c["slug"]]}" style="--i:{i}" href="#{c["slug"]}">{self.cat_tile(c["slug"], "lg")}'
            f'<span class="cat-name">{e(c["name"])}</span><span class="cat-meta"><span class="stack">'
            + "".join(self.logo(t, "sm") for t in c["tools"][:3])
            + f'</span><span class="mono">{len(c["tools"])} tools</span></span><span class="cat-go">{icon("arrow", 16, 2.4)}</span></a>'
            for i, c in enumerate(self.categories))

        hero = f"""
<section class="hero-wrap wrap"><div class="stage">
<span class="ghost" aria-hidden="true">$0</span>
<div class="floaters">{floaters}</div>
<div class="hero-center">
{announce}
<h1 class="h1"><span class="line"><span>Free dev tools,</span></span><span class="line lead"><span>still free today.</span></span></h1>
<p class="lede">The free plans of {s['tools']} developer tools, from hosting and databases to AI APIs. Every plan is re-checked
{self.checks_per_day} times a day against the official pricing page, so what you read here is what you get.</p>
<div class="cta">
<button class="go" type="button" data-cmdk>Search {s['tools']} tools <span class="go-tile">{icon("search", 18, 2.5)}</span></button>
<a class="textlink" href="#reads">Read the guides</a>
</div>
<div class="odo-wrap"><div class="odo" data-value="{s['tools']}" role="img" aria-label="{s['tools']} free plans tracked"></div>
<p class="odo-cap">free plans tracked and re-checked every {24 // self.checks_per_day} hours</p></div>
</div>
<div class="vs"><div class="vs-pill">
<span class="vs-cell">Free plans verified <b data-count="{s['verified']}">{s['verified']}</b></span>
<span class="vs-cell">Updated <b class="mono">{e(self._hhmm(s['last_run']))}</b></span>
<span class="vs-cell is-live"><i class="pulse"></i>Next update in <b id="nextRun" class="mono" data-every="{self.run_every}" data-minute="{self.run_minute}">soon</b></span>
</div></div>
</div></section>"""

        body = f"""
<section class="wall-sec wrap rv"><div class="sec-intro"><p class="eyebrow">Free plans from the tools you already use</p>
<h2 class="h2">The big names, and the<br>{s['tools'] - len(wall_tools)} you haven't found yet.</h2></div>
<div class="wall">{wall}</div>
<div class="marquee" aria-label="More tools tracked"><div class="marquee-track">{others_html}{others_html.replace("<a ", "<a aria-hidden=true tabindex=-1 ")}</div></div></section>

<section class="reads-home wrap rv" id="reads"><div class="browse-head"><div><p class="eyebrow">Reads</p><h2 class="h2">Read this before<br>you sign up.</h2></div>
<a class="go" href="{self.href('/reads/')}">All reads <span class="go-tile">{arrow}</span></a></div>
{reads_html}</section>

<section class="made wrap rv" id="how">
<div class="made-copy">
<p class="eyebrow">Why trust it</p>
<h2 class="h2">Free plans change quietly.<br>We notice.</h2>
<ul class="made-list">
<li class="cc-blue">Every listing comes from the tool's official pricing page, re-checked {self.checks_per_day} times a day.</li>
<li class="cc-violet">Each free plan is backed by a quote from that page. If we can't quote it, we don't claim it.</li>
<li class="cc-pink">When a free plan disappears, we confirm it on two different days, then tell everyone.</li>
</ul>
<a class="textlink" href="{self.href('/about/')}">How we check</a>
</div>
<div class="draw">{ART}</div>
</section>

<section class="band rv"><div class="wrap">
<div class="band-head"><div><p class="eyebrow">Live</p><h2 class="h2">Checked today, confirmed today.</h2></div>
<a class="go is-light" href="{self.href('/changes/')}">What changed <span class="go-tile">{arrow}</span></a></div>
<div class="window">
<div class="win-bar"><span class="dots"><i></i><i></i><i></i></span><span class="mono win-title">freedevtools / latest checks</span><span class="live mono"><i class="pulse"></i>Live</span></div>
<div class="win-body">
<div class="log"><div class="log-head mono"><span>Tool</span><span>Free plan</span><span>Status</span><span>When</span></div>{log_rows}</div>
<aside class="win-side">
<div class="kpi"><span>Tools tracked</span><strong data-count="{s['tools']}">{s['tools']}</strong></div>
<div class="kpi"><span>Verified</span><strong data-count="{s['verified']}">{s['verified']}</strong></div>
<div class="kpi"><span>No credit card</span><strong data-count="{s['no_card']}">{s['no_card']}</strong></div>
<div class="kpi"><span>In the graveyard</span><strong data-count="{len(self.graveyard)}">{len(self.graveyard)}</strong></div>
</aside>
</div></div>
<div class="steps">
<article class="step cc-blue rv"><div class="viz snap"><div class="viz-bar mono">{e(demo['pricing_url'].split('//', 1)[-1].rstrip('/'))}</div><ul class="mono">{page_lines}</ul></div>
<h3><span class="num">1</span>Straight from the source</h3><p>We read the official pricing page, not reviews or old blog posts.</p></article>
<article class="step cc-violet rv"><div class="viz quote"><p class="q">“{e(quote)}”</p><p class="found mono">{icon("check", 12, 3)} Found word for word on {e(domain(demo['pricing_url']))}</p></div>
<h3><span class="num">2</span>Quoted, not guessed</h3><p>Every free plan is backed by the exact words on the pricing page.</p></article>
<article class="step cc-amber rv"><div class="viz steps-viz mono"><div><i class="s1"></i>Day 1 · free plan not found <span>flagged</span></div><div><i class="s2"></i>Day 2 · checked again <span>confirmed</span></div><div><i class="s3"></i>{e(g1)} · Graveyard <span>public</span></div></div>
<h3><span class="num">3</span>Confirmed twice</h3><p>A free plan is only marked gone after two checks on different days.</p></article>
</div>
</div></section>

<section class="browse wrap rv"><div class="browse-head"><div><p class="eyebrow">Browse</p><h2 class="h2">{len(self.categories)} categories, one rule:<br>it has to be free.</h2></div>
<button class="go" type="button" data-cmdk>Search everything <span class="go-tile"><kbd class="k">⌘K</kbd></span></button></div>
<div class="cat-grid">{cat_cards}</div></section>

<section class="ask wrap rv"><p class="eyebrow">Ask us anything free</p><h2 class="h2">Four questions, answered every day.</h2><ul class="qs">{qs}</ul></section>

<section id="tools" class="dir wrap">
<aside class="side"><p class="eyebrow">Categories</p><nav aria-label="Categories">
{''.join(f'<a href="#{c["slug"]}" class="cc-{self.cat_color[c["slug"]]}"><span><i class="dot"></i>{e(c["name"])}</span><span class="mono">{len(c["tools"])}</span></a>' for c in self.categories)}
</nav></aside>
<div class="dir-main">
<div class="dir-head rv"><p class="eyebrow">The list</p><h2 class="h2">All {s['tools']} free tools.</h2></div>
<div class="toolbar"><label class="search">{icon("search", 18)}<input id="q" type="search" placeholder="Filter the list: postgres, 10 GB, llm…" aria-label="Filter tools" autocomplete="off"></label>
<div class="filters" role="group" aria-label="Filters"><label class="toggle"><input type="checkbox" id="f-card"><span>No credit card</span></label><label class="toggle"><input type="checkbox" id="f-verified"><span>Verified</span></label></div></div>
<p id="count" class="count-line mono" aria-live="polite"></p>
{''.join(self.grid(c) for c in self.categories)}
<p id="none" class="empty" hidden>No tools match. <a href="https://github.com/{repo}/issues/new?template=suggest-tool.yml">Suggest one →</a></p>
</div>
</section>

<section class="band grave-band rv"><div class="wrap">
<div class="band-grid">
<div><p class="eyebrow">The Free Tier Graveyard</p><h2 class="h2">Free plans don't last forever.</h2>
<p class="band-lede">When a free tier is removed, it moves here with the date, what happened and what to use instead.</p>
<a class="go is-light" href="{self.href('/graveyard/')}">Visit the Graveyard <span class="go-tile">{arrow}</span></a></div>
<div class="grave-art">{GRAVE_ART}</div>
</div>
{self.timeline()}
<ul class="tombs">{''.join(f'<li style="--i:{i}"><time class="mono">{e(short_date(g["date"]) or g["date"])}</time><strong>{e(g["name"])}</strong><span>{e(g["what_happened"])}</span></li>' for i, g in enumerate(self.graveyard[:4]))}</ul>
<div class="changes-box"><div class="group-head"><h2>Latest changes</h2><a class="more" href="{self.href('/changes/')}">Full changelog {icon("arrow", 14)}</a></div>
{self.change_list(self.changes[::-1], limit=5) or '<p class="empty">No changes yet. When a free plan changes, it shows up here within hours.</p>'}</div>
</div></section>

<section class="close wrap rv"><div class="stage stage-close">
<div class="close-copy">
<p class="eyebrow">Stay in the loop</p>
<h2 class="h2">Never get surprised<br>by a bill again.</h2>
<p class="lede">Follow the feed and hear about every free plan change, every new comparison and every plan that ends.</p>
<div class="cta"><a class="go" href="{self.abs('/feed.xml')}">Subscribe <span class="go-tile">{icon("rss", 18, 2.2)}</span></a>
<a class="textlink" href="{self.href('/reads/')}">Browse the reads</a></div>
</div>
<div class="close-art">{CLOSE_ART}</div>
</div></section>

<script>
(()=>{{const q=document.getElementById('q'),fc=document.getElementById('f-card'),fv=document.getElementById('f-verified'),
cards=[...document.querySelectorAll('.dir .card')],groups=[...document.querySelectorAll('.dir .group')],count=document.getElementById('count'),
none=document.getElementById('none'),links=[...document.querySelectorAll('.side a')];
function run(){{const words=q.value.trim().toLowerCase().split(/\\s+/).filter(Boolean);let n=0;
cards.forEach(r=>{{const ok=words.every(w=>r.dataset.search.includes(w))&&(!fc.checked||r.dataset.card==='no')&&(!fv.checked||r.dataset.state==='verified');r.hidden=!ok;if(ok)n++}});
groups.forEach((g,i)=>{{const vis=cards.filter(r=>!r.hidden&&g.contains(r)).length;g.hidden=!vis;g.classList.add('in');g.querySelector('.count').textContent=vis;if(links[i])links[i].classList.toggle('off',!vis)}});
const active=words.length||fc.checked||fv.checked;count.textContent=active?n+' matching tools':'';none.hidden=n>0}}
[q,fc,fv].forEach(x=>x.addEventListener('input',run));
const io=new IntersectionObserver(es=>es.forEach(en=>{{if(en.isIntersecting){{links.forEach(a=>a.classList.toggle('on',a.getAttribute('href')==='#'+en.target.id))}}}}),{{rootMargin:'-30% 0px -60% 0px'}});
groups.forEach(g=>io.observe(g));}})();
</script>"""
        self.write("/", body, hero=hero, bare=True,
                   title=f"{self.cfg['site']['name']}: {s['tools']} free developer tools, verified daily",
                   description=self.cfg["site"]["description"],
                   jsonld=[{"@context": "https://schema.org", "@type": "ItemList", "name": "Free developer tools",
                            "numberOfItems": s["tools"],
                            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": t["name"],
                                                 "url": self.abs(f"/tool/{t['slug']}/")}
                                                for i, t in enumerate(self.tools)]}])

    @staticmethod
    def _hhmm(value: str | None) -> str:
        dt = parse_iso(value)
        return dt.strftime("%b %-d, %H:%M UTC") if dt else "not yet"

    def category(self, cat: dict) -> None:
        meta, md = self.guide(cat)
        month = self.now.strftime("%B %Y")
        title = meta.get("title") or f"Best free {cat['name'].lower()} for developers ({month})"
        intro_md, _, rest_md = md.partition("## ")
        rest_md = ("## " + rest_md) if rest_md else ""
        lead = e(cat["description"])
        intro = self._content_html(intro_md) if intro_md.strip() else ""
        updated = short_date(meta.get("updated")) or short_date(self.stats["last_run"]) or month
        hero = self.page_hero(e(title), lead, [("/", "Free Dev Tools"), ("/#tools", "Categories")],
                              f'<p class="meta mono">{len(cat["tools"])} tools · free plans re-checked daily · updated {e(updated)}</p>',
                              ghost=str(len(cat["tools"])))
        body = (f'<div class="wrap page">' + (f'<div class="prose panel pad rv">{intro}</div>' if intro else "")
                + self.grid(cat, link=False, heading="All tools in this category")
                + (f'<div class="prose panel pad rv">{self._content_html(rest_md)}</div>' if rest_md.strip() else "") + "</div>")
        self.write(f"/category/{cat['slug']}/", body, hero=hero, bare=True, title=f"{title} | Free Dev Tools",
                   description=meta.get("description") or cat["description"],
                   jsonld=[{"@context": "https://schema.org", "@type": "CollectionPage", "name": title,
                            "author": self.person(), "dateModified": str(meta.get("updated") or self.now.date()),
                            "mainEntity": {"@type": "ItemList", "itemListElement": [
                                {"@type": "ListItem", "position": i + 1, "name": t["name"],
                                 "url": self.abs(f"/tool/{t['slug']}/")} for i, t in enumerate(cat["tools"])]}}],
                   lastmod=meta.get("updated"))

    def tool(self, cat: dict, tool: dict) -> None:
        st = self.st(tool)
        state = tool_state(st)
        verified = st.get("verified")
        month = (parse_iso(verified) or self.now).strftime("%B %Y")
        short = {"verified": "Yes", "review": "Possibly not anymore", "dead": "Unknown"}.get(state, "Yes")
        answer = {
            "verified": f"Yes. {tool['name']} has a free plan: {tool['free_tier']}",
            "review": f"Possibly not anymore. Our latest check could not find {tool['name']}'s free plan and it is under review. Last listed free plan: {tool['free_tier']}",
            "dead": f"Unknown. {tool['name']}'s website has been unreachable during recent checks. Last listed free plan: {tool['free_tier']}",
        }.get(state, f"Yes, {tool['name']} lists a free plan: {tool['free_tier']}")
        sub = {
            "verified": f"Confirmed against {tool['name']}'s own plans page on {short_date(verified)}.",
            "review": "Our latest check could not find the free plan on the plans page. A second check on another day decides.",
            "dead": "The website was unreachable in recent checks. This is often temporary.",
        }.get(state, f"Listed from {tool['name']}'s plans page. Its link was last checked on {short_date(st.get('checked')) or 'the next run'}; a full check of the free plan is scheduled.")
        card = {True: "Required to sign up", False: "Not needed", None: "Not stated"}[tool.get("card_required")]
        card_long = {True: "Yes, a credit card is required to sign up.", False: "No credit card is needed.",
                     None: "Not stated."}[tool.get("card_required")]
        history = [c for c in self.changes if c.get("slug") == tool["slug"]][::-1]
        alts = [t for t in cat["tools"] if t["slug"] != tool["slug"]][:6]
        evidence = (st.get("flag") or {}).get("checks", [{}])[-1].get("evidence") or (st.get("audit") or {}).get("evidence")
        pricing_host = tool["pricing_url"].split("//")[1].rstrip("/")
        side_rows = [("Status", self.status_tag(tool, long=True)), ("Credit card", e(card)),
                     ("Last checked", f'<span class="mono">{e(stamp(st.get("checked")))}</span>'),
                     ("Category", f'<a href="{self.href("/category/" + cat["slug"] + "/")}">{e(cat["name"])}</a>')]
        side = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in side_rows)
        tags = " ".join(f'<span class="tag">{e(t)}</span>' for t in tool.get("tags", []))
        title = f"Is {tool['name']} free? Free plan limits ({month})"
        hero = self.page_hero(f"Is {e(tool['name'])} free?", e(tool["description"]),
                              [("/", "Free Dev Tools"), (f"/category/{cat['slug']}/", cat["name"])],
                              icon_html=self.logo(tool, "lg"))
        repo = self.cfg["site"]["repo"]
        vs = [c for c in self.compares if tool["slug"] in (c["a"], c["b"])][:8]
        vs_html = (f'<section class="panel pad rv"><div class="group-head"><h2>{e(tool["name"])} compared</h2></div><ul class="link-list">'
                   + "".join(f'<li><a href="{self.href("/compare/" + c["slug"] + "/")}">{e(c["title"])}</a></li>' for c in vs)
                   + "</ul></section>") if vs else ""
        body = f"""<div class="wrap page tool-page">
<div class="tool-main">
<section class="answer {state} rv"><p class="verdict">{e(short)}.</p><p class="plan">{e(tool['free_tier'])}</p><p class="sub">{e(sub)}</p>
{f'<figure class="evidence"><blockquote>“{e(evidence)}”</blockquote><figcaption class="mono">Quoted from {e(pricing_host)}</figcaption></figure>' if evidence else ''}</section>
<section class="panel pad rv"><div class="group-head"><h2>Change history</h2></div>
{self.change_list(history) or '<p class="empty">No changes recorded since this tool was added. When the free plan changes, it shows up here.</p>'}</section>
{vs_html}
{self.grid(cat, alts, heading=f"Free alternatives to {tool['name']}", link=False) if alts else ''}
<p class="note">How we check: we re-read {e(tool['name'])}'s official pricing page several times a day and compare it with this
listing. A free plan is only shown as confirmed when it is quoted from that page.
<a href="{self.href('/about/')}">More about how we check →</a></p>
</div>
<aside class="tool-side"><div class="panel pad sticky rv">
<a class="go block" href="{e(tool['url'])}" rel="nofollow noopener">Visit {e(domain(tool['url']))} <span class="go-tile">{icon("arrow-up-right", 16, 2.5)}</span></a>
<a class="ghost-btn" href="{e(tool['pricing_url'])}" rel="nofollow noopener">See the plans page</a>
<dl class="facts">{side}</dl>
{f'<div class="tags">{tags}</div>' if tags else ''}
<a class="report" href="https://github.com/{repo}/issues/new?title={e(tool['name'])}%3A%20free%20plan%20changed">Something wrong? Report it</a>
</div></aside>
</div>"""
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
                   description=f"{answer[:150]}. Verified automatically against {tool['name']}'s plans page.",
                   jsonld=jsonld, lastmod=(verified or st.get("checked") or "")[:10] or None)

    def compare_pages(self) -> None:
        """'X vs Y' free plan comparisons: facts table from data, short grounded prose from the writer."""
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
            crumbs = [("/", "Free Dev Tools"), ("/compare/", "Comparisons")]
            hero = self.page_hero(f"{e(a['name'])} vs {e(b['name'])}", "Free plans compared, checked against both plans pages.",
                                  crumbs, icon_html=f'<span class="vs-logos">{self.logo(a, "lg")}{self.logo(b, "lg")}</span>')
            more = [o for o in self.compares if o is not c and ({o["a"], o["b"]} & {c["a"], c["b"]})][:6]
            more_html = "".join(f'<li><a href="{self.href("/compare/" + o["slug"] + "/")}">{e(o["title"])}</a></li>' for o in more)
            body = (f'<section class="panel pad rv">{table}</section>'
                    f'<article class="prose panel pad rv">{self._content_html(c["body"])}'
                    f'<p class="muted small">Written {e(short_date(c["date"]))} from both official pricing pages. Every number was checked '
                    f'against those pages before publishing, and the table above stays current.</p></article>'
                    + (f'<section class="panel pad rv"><h2>Related comparisons</h2><ul class="link-list">{more_html}</ul></section>' if more_html else "")
                    + (f'<p class="note"><a href="{self.href("/category/" + cat["slug"] + "/")}">All free {e(cat["name"].lower())} →</a></p>' if cat else ""))
            faq = [{"@type": "Question", "name": f"Is {t['name']} free?",
                    "acceptedAnswer": {"@type": "Answer", "text": f"Yes. {t['name']} has a free plan: {t['free_tier']}"}} for t in (a, b)]
            self.write(f"/compare/{c['slug']}/", body, hero=hero, title=f"{c['title']} | Free Dev Tools",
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
                groups.append(f'<section class="panel pad rv"><div class="group-head">{self.cat_tile(cat["slug"], "sm")}<h2>{e(cat["name"])}</h2></div><ul class="link-list">{lis}</ul></section>')
        hero = self.page_hero("Free plan comparisons", "Two tools, side by side: limits, credit card and which to pick. "
                                                       "Every number is checked against both official pricing pages.", ghost="vs")
        self.write("/compare/", "".join(groups) or '<section class="panel pad"><p class="empty">The first comparisons are on their way. New ones are added every day.</p></section>',
                   hero=hero, title="Free tier comparisons: developer tools side by side",
                   description="Side-by-side comparisons of developer tool free plans (databases, hosting, AI APIs and more), verified against each plans page.")

    def changes_page(self) -> None:
        repo = self.cfg["site"]["repo"]
        hero = self.page_hero("Changelog", "Every free plan change we have detected, newest first.")
        body = (f'<section class="panel pad">{self.change_list(self.changes[::-1][:500]) or "<p class=empty>No changes recorded yet. Every change shows up here within hours.</p>"}</section>')
        self.write("/changes/", body, hero=hero, title="Free tier changelog: what changed in free developer plans",
                   description="A live log of free plan changes, removals and corrections for developer tools.")

    def graveyard_page(self) -> None:
        rows = []
        for g in self.graveyard:
            alts = ", ".join(e(a) for a in g.get("alternatives") or [])
            src = f'<a href="{e(g["source"])}" rel="nofollow noopener">Source ↗</a>' if g.get("source") else ""
            rows.append(f'<article class="grave"><time class="mono">{e(short_date(g["date"]) or g["date"])}</time>'
                        f'<div><h2>{e(g["name"])}</h2><p class="muted">{e(self.cat_names.get(g.get("category"), g.get("category", "")))}</p>'
                        f'<p>{e(g["what_happened"])} {src}</p>'
                        + (f'<p class="alts"><span class="mono">Use instead</span> {alts}</p>' if alts else "") + "</div></article>")
        hero = self.page_hero("The Free Tier Graveyard", "Free plans that were removed, cut or shut down, with dates and free "
                                                         "alternatives. New entries are added automatically after two independent "
                                                         "checks on different days agree.", ghost="RIP")
        self.write("/graveyard/", f'<section class="panel">{"".join(rows)}</section>', hero=hero,
                   title="The Free Tier Graveyard: free plans that were removed",
                   description="Every developer free tier that was removed or shut down (Heroku, PlanetScale, GitHub Models and more), with dates and alternatives.")

    def blog(self) -> None:
        items = "".join(f'<li><time class="mono">{e(p["date"])}</time><span><a href="{self.href("/blog/" + p["slug"] + "/")}">{e(p["title"])}</a>'
                        f'<small>{e(p["description"])}</small></span></li>' for p in self.posts)
        hero = self.page_hero("Blog", "Weekly reports on what changed in free developer plans.")
        self.write("/blog/", f'<section class="panel pad"><ul class="feed">{items or "<li class=empty>The first weekly report is on its way.</li>"}</ul></section>',
                   hero=hero, title="Blog: weekly free developer tools reports", description="Weekly reports on free tier changes.")
        for p in self.posts:
            hero = self.page_hero(e(p["title"]), f'{e(short_date(p["date"]))} · by <a href="{self.href("/about/")}" rel="author">{e(self.author["name"])}</a>',
                                  [("/blog/", "Blog")])
            body = f'<article class="prose panel pad">{self._content_html(p["body"])}</article>'
            self.write(f"/blog/{p['slug']}/", body, hero=hero, title=f"{p['title']} | Free Dev Tools", description=p["description"],
                       jsonld=[{"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
                                "datePublished": p["date"], "author": self.person(),
                                "mainEntityOfPage": self.abs(f"/blog/{p['slug']}/")}], lastmod=p["date"])

    def about(self) -> None:
        a, site = self.author, self.cfg["site"]
        links = "".join(f'<a class="chip" href="{e(u)}" rel="me">{e(u.split("//")[1].split("/")[0].removeprefix("www."))}</a>'
                        for u in a.get("same_as", []))
        hero = self.page_hero("About Free Dev Tools", e(site["description"]))
        body = f"""<article class="prose panel pad">
<h2>Who maintains it</h2>
<p><strong>{e(a['name'])}</strong>. {e(' '.join(a.get('bio', '').split()))}</p>
<div class="chips left">{links}</div>
<h2>How we check</h2>
<ol>
<li>Every tool's official pricing page is re-read {self.checks_per_day} times a day. We never rely on reviews or old blog posts.</li>
<li>A free plan is only shown as confirmed when it can be quoted, word for word, from that page.</li>
<li>When a plan changes, the listing is updated and the change appears in the <a href="{self.href('/changes/')}">changelog</a>.</li>
<li>A free plan is only marked gone after two checks on different days agree. Then it moves to the <a href="{self.href('/graveyard/')}">Graveyard</a>.</li>
<li>A site that is slow or blocks automated visits is never marked dead. Only repeated "page not found" errors count.</li>
</ol>
<h2>What we write</h2>
<p>Alongside the list we publish <a href="{self.href('/reads/')}">reads</a>: side-by-side comparisons and category guides. Every number in
them is checked against the official pricing pages before it goes live.</p>
<h2>Independent and free</h2>
<p>No sponsored listings, no affiliate links, no sign-up. A tool is listed because its free plan is real and useful.</p>
<h2>Use the data</h2>
<p>The list is open data under CC BY 4.0, available as <a href="{self.href('/api/')}">JSON</a> and on
<a href="https://github.com/{site['repo']}">GitHub</a>. Please credit “Free Dev Tools by {e(a['name'])}” with a link.</p>
</article>"""
        self.write("/about/", body, hero=hero, title=f"About Free Dev Tools and {a['name']}",
                   description=f"Free Dev Tools is built and maintained by {a['name']}. How the daily verification works.",
                   jsonld=[{"@context": "https://schema.org", "@type": "ProfilePage", "mainEntity": self.person()}])

    def api(self) -> None:
        api_dir = OUT / "api"
        api_dir.mkdir(parents=True, exist_ok=True)
        tools = []
        for c in self.categories:
            for t in c["tools"]:
                st = self.st(t)
                tools.append({k: t.get(k) for k in ("slug", "name", "url", "pricing_url", "description", "free_tier",
                                                     "card_required", "tags", "category")} |
                             {"status": tool_state(st), "verified_at": st.get("verified"), "checked_at": st.get("checked"),
                              "page": self.abs(f"/tool/{t['slug']}/")})
        meta = {"name": self.cfg["site"]["name"], "author": self.author["name"], "license": "CC BY 4.0",
                "generated_at": self.now.strftime("%Y-%m-%dT%H:%M:%SZ"), "source": f"https://github.com/{self.cfg['site']['repo']}"}
        (api_dir / "tools.json").write_text(json.dumps({"meta": meta, "tools": tools}, ensure_ascii=False, indent=1))
        (api_dir / "changes.json").write_text(json.dumps({"meta": meta, "changes": self.changes[::-1][:1000]}, ensure_ascii=False))
        (api_dir / "graveyard.json").write_text(json.dumps({"meta": meta, "graveyard": self.graveyard}, ensure_ascii=False, indent=1))
        week = [c for c in self.changes if parse_iso(c.get("time")) and (self.now - parse_iso(c["time"])).days < 7]
        index = {"tools": [{"n": t["name"], "u": f"/tool/{t['slug']}/", "d": domain(t["url"]), "c": self.cat_names.get(t["category"], ""),
                            "cc": self.cat_color.get(t["category"], "green"), "f": t["free_tier"][:120],
                            "v": tool_state(self.st(t)) == "verified", "k": " ".join(t.get("tags", []))} for t in self.tools],
                 "cats": [{"n": c["name"], "u": f"/category/{c['slug']}/", "cc": self.cat_color[c["slug"]], "i": cat_icon(c["slug"]),
                           "count": len(c["tools"])} for c in self.categories],
                 "pages": [{"n": n, "u": u} for n, u in [("Reads", "/reads/"), ("Graveyard", "/graveyard/"), ("Comparisons", "/compare/"), ("Changelog", "/changes/"), ("JSON API", "/api/"),
                                                          ("About and method", "/about/"), ("Weekly reports", "/blog/")]]}
        (OUT / "search.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
        (api_dir / "stats.json").write_text(json.dumps({"meta": meta, **self.stats, "graveyard": len(self.graveyard),
                                                        "changes_7d": len(week)}, indent=1))
        hero = self.page_hero("JSON API", "Free, no key, static JSON refreshed every hour. License: CC BY 4.0.", ghost="{ }")
        body = f"""<section class="panel pad prose">
<ul class="endpoints">
<li><a href="{self.href('/api/tools.json')}"><code>/api/tools.json</code></a> Every tool with its free plan and verification status</li>
<li><a href="{self.href('/api/changes.json')}"><code>/api/changes.json</code></a> The latest 1,000 detected changes</li>
<li><a href="{self.href('/api/graveyard.json')}"><code>/api/graveyard.json</code></a> Removed free tiers</li>
<li><a href="{self.href('/api/stats.json')}"><code>/api/stats.json</code></a> Summary numbers</li>
</ul>
<pre><code>curl {self.abs('/api/stats.json')}</code></pre></section>"""
        self.write("/api/", body, hero=hero, title="Free Dev Tools JSON API",
                   description="Free JSON API with every free developer tool and its verification status.")

    def feed(self) -> None:
        items = []
        for p in self.posts[:20]:
            link = self.abs(f"/blog/{p['slug']}/")
            items.append((p["date"], p["title"], link, p["description"] or plain(p["body"])[:300]))
        for c in self.compares[:20]:
            items.append((c["date"], c["title"], self.abs(f"/compare/{c['slug']}/"), c["description"]))
        for ev in self.changes[::-1][:40]:
            if ev["type"] in ("removed", "reduced", "improved", "flagged", "added"):
                link = self.abs(f"/tool/{ev['slug']}/")
                desc = ev.get("new") or ev.get("evidence") or ""
                items.append((ev["time"], f"{ev['name']}: {EVENT_LABELS[ev['type']]}", link + f"#{ev['time']}", desc))
        items.sort(key=lambda i: i[0], reverse=True)

        def rfc(value):
            dt = parse_iso(value if "T" in value else value + "T08:00:00Z") or self.now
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
        gfile = self.cfg.get("seo", {}).get("google_verification_file")  # e.g. google1234abcd.html from Search Console
        if gfile:
            (OUT / gfile).write_text(f"google-site-verification: {gfile}")
        key = self.cfg.get("seo", {}).get("indexnow_key")
        if key:
            (OUT / f"{key}.txt").write_text(key)
        (OUT / ".nojekyll").write_text("")
        self.write("/404.html", f'<section class="panel pad"><p>Try the <a href="{self.href("/")}">full list of free tools</a>.</p></section>',
                   hero=self.page_hero("Page not found"), title="Not found | Free Dev Tools", description="Page not found.",
                   noindex=True)

    def build(self) -> int:
        if OUT.exists():
            shutil.rmtree(OUT)
        (OUT / "assets").mkdir(parents=True)
        for f in ASSETS.iterdir():
            shutil.copy(f, OUT / "assets" / f.name)
        self.home()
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
        self.api()
        self.feed()
        self.seo_files()
        return len(self.pages)
