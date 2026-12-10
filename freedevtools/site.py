"""Static website generator.

Pages: home, directory, 18 categories, 181 tools, alternatives per tool, topic pages (/free/…), no-card hub,
comparisons, guides (blog), changelog + monthly reports, graveyard + one page per ended plan, methodology,
legal pages, search index, RSS, sitemap index, robots, share images.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
from collections import OrderedDict
from datetime import date, datetime
from email.utils import format_datetime
from pathlib import Path

from . import og
from .catalog import DATA, ROOT, domain, load_changes, load_graveyard, now_utc, parse_iso, slugify
from .content import BLOG, COMPARE, EVENT_LABELS, GUIDES
from .markdown import plain, split_front_matter, to_html
from .seo import CAT_SEO, TOPICS, clip, describe, first_clause, fit, sentence, short_title
from .view import short_date, stamp, summary, tool_state

OUT = ROOT / "site"
ASSETS = Path(__file__).parent / "assets"
e = html.escape

# Static pages that change only when this file changes.
STATIC_UPDATED = "2026-12-10"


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


def _asset_version() -> str:
    h = hashlib.sha1()
    for name in ("style.css", "app.js"):
        path = ASSETS / name
        if path.exists():
            h.update(path.read_bytes())
    return h.hexdigest()[:8]


ASSET_VERSION = _asset_version()
FONTS = ("https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400..700"
         "&family=JetBrains+Mono:wght@400;500&display=swap")

STATE_TEXT = {"verified": "Verified", "review": "Under review", "dead": "Unreachable",
              "link_ok": "Link checked", "pending": "Queued"}

POST_KINDS = {"guide": "Guide", "deep-dive": "Deep dive", "weekly": "Weekly report", "report": "Weekly report"}

STACK_PRESETS = [
    ("saas", "Full-stack SaaS", ["vercel", "neon", "clerk", "resend", "sentry", "posthog"]),
    ("ai", "AI app", ["cloudflare-pages", "cloudflare-workers", "groq", "supabase", "langfuse-cloud"]),
    ("edge", "Static + edge API", ["cloudflare-pages", "cloudflare-workers", "turso", "upstash-redis", "github-actions"]),
    ("oss", "Open-source core", ["github-pages", "pocketbase", "better-auth", "novu", "umami-cloud"]),
]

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

ICONS = {
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "up-right": '<path d="M7 17 17 7M8 7h9v9"/>',
    "check": '<path d="M5 12.5l5 5 9-10"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="M20.5 20.5 16 16"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    "moon": '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
    "chev": '<path d="m6 9 6 6 6-6"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "rss": '<path d="M5 11a8 8 0 0 1 8 8M5 5a14 14 0 0 1 14 14"/><circle cx="6" cy="18" r="1.4"/>',
    "copy": '<rect x="8" y="8" width="12" height="12"/><path d="M16 8V4H4v12h4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
}


def icon(name: str, size: int = 16, stroke: float = 1.8) -> str:
    return (f'<svg class="i" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def cat_icon(slug: str, size: int = 20) -> str:
    body = CAT_ICONS.get(slug, CAT_ICONS["dev-tools"])
    return (f'<svg class="ci" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.6" stroke-linecap="square" aria-hidden="true">{body}</svg>')


MARK = ('<svg class="mark" width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">'
        '<path d="M4 20V12a8 8 0 0 1 16 0v8" fill="none" stroke="currentColor" stroke-width="3"/>'
        '<circle cx="12" cy="12" r="2.6" fill="var(--accent)"/></svg>')


_UNIT = re.compile(r"(\$?\d[\d,.]*\s?(?:GB|MB|TB|GiB|MiB|K|M|k|hours?|hrs?|ms|vCPU|CPU|GPU))\b\s*([A-Za-z][A-Za-z \-/]{0,28})")
_BIG = re.compile(r"(\d{1,3}(?:,\d{3})+|\d{3,})\s+([A-Za-z][A-Za-z \-/]{0,28})")


def metric(free_tier: str) -> tuple[str, str]:
    """The headline number of a free plan and the words after it: ("100 GB", "fast data transfer")."""
    found = [m for m in (_UNIT.search(free_tier), _BIG.search(free_tier)) if m]
    for m in sorted(found, key=lambda m: m.start())[:1]:
        if m:
            words = re.split(r"\b(?:and|with|per|for|on|in|or|plus|of)\b|[,;.]", m.group(2).strip())[0].strip()
            tail = re.search(r"\bper (day|month|minute|hour|user|project)\b", m.group(2))
            label = (words + (" / " + tail.group(1) if tail else "")).strip() or "free"
            return m.group(1).strip(), label[:30]
    return "$0", "free plan"

BRAND_BAND = (
    ("supabase", "supabase"), ("github-pages", "github"), ("figma", "figma"), ("discord", "discord"),
    ("cloudflare-workers", "cloudflare"), ("vercel", "vercel"), ("mongodb-atlas", "mongodb"), ("netlify", "netlify"),
    ("firebase-firestore", "firebase"), ("google-gemini-api", "googlegemini"), ("neon", "neon"), ("sentry", "sentry"),
    ("postman", "postman"), ("redis-cloud", "redis"), ("clerk", "clerk"), ("gitlab-ci-cd", "gitlab"),
    ("hugging-face-inference-providers", "huggingface"), ("render", "render"), ("auth0", "auth0"), ("posthog", "posthog"),
    ("mistral-ai", "mistralai"), ("notion", "notion"), ("grafana-cloud", "grafana"), ("replit", "replit"),
)
BRAND_DARK = {"github", "vercel", "render", "sentry", "notion", "posthog", "resend", "deno", "circleci", "codesandbox", "betterstack", "koyeb"}
SIMPLE = dict(BRAND_BAND) | {"resend": "resend", "upstash-redis": "upstash", "turso": "turso", "auth0": "auth0",
                             "cloudflare-pages": "cloudflarepages", "github-actions": "githubactions", "brevo": "brevo", "mailgun": "mailgun"}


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
        self.by_name = {t["name"].lower(): t for t in self.tools}
        self.cat_by_slug = {c["slug"]: c for c in categories}
        self.changes = load_changes()
        self.graveyard = load_graveyard()
        for g in self.graveyard:
            g.setdefault("slug", slugify(g.get("name") or ""))
        self.pages: list[tuple[str, str, str]] = []   # (path, lastmod, sitemap group)
        self.meta: list[tuple[str, str, str]] = []    # (path, title, description) for checks
        self.now = now_utc()
        self.year = self.now.year
        self.stats = summary(categories, status)
        self.posts = self._load_posts()
        self.compares = self._load_compares()
        self.cat_names = {c["slug"]: c["name"] for c in categories}
        checks = cfg["checks"]
        self.run_every = int(checks.get("every_hours", 6))
        self.checks_per_day = max(1, 24 // (self.run_every * checks["shards"]))
        self.topics = self._topics()
        self.og_ok = og.available()

    # --- helpers ------------------------------------------------------------------------------
    def href(self, path: str) -> str:
        return f"{self.base}{path}"

    def abs(self, path: str) -> str:
        return f"{self.url}{path}"

    def st(self, tool: dict) -> dict:
        return self.status["tools"].get(tool["slug"], {})

    def state(self, tool: dict) -> str:
        return tool_state(self.st(tool))

    def _content_html(self, md: str) -> str:
        return to_html(md).replace('href="/', f'href="{self.base}/')

    def _load_posts(self) -> list[dict]:
        posts = []
        for path in sorted(BLOG.glob("*.md"), reverse=True) if BLOG.exists() else []:
            meta, body = split_front_matter(path.read_text(encoding="utf-8"))
            default_kind = "weekly" if "weekly-report" in path.stem else "guide"
            tags = meta.get("tags") or []
            if not isinstance(tags, list):
                tags = [str(tags)]
            posts.append({"slug": path.stem, "title": str(meta.get("title") or path.stem),
                          "date": _date_str(meta.get("date")), "kind": str(meta.get("kind") or default_kind).lower(),
                          "tags": [str(t) for t in tags], "description": str(meta.get("description") or ""), "body": body})
        return sorted(posts, key=lambda p: p["date"], reverse=True)

    def _load_compares(self) -> list[dict]:
        out = []
        for path in sorted(COMPARE.glob("*.md")) if COMPARE.exists() else []:
            meta, body = split_front_matter(path.read_text(encoding="utf-8"))
            if meta.get("a") in self.by_slug and meta.get("b") in self.by_slug:
                out.append({"slug": path.stem, "title": str(meta.get("title") or path.stem),
                            "date": _date_str(meta.get("date")), "description": str(meta.get("description") or ""),
                            "a": meta["a"], "b": meta["b"], "category": str(meta.get("category") or ""), "body": body})
        return sorted(out, key=lambda c: c["date"], reverse=True)

    def _topics(self) -> list[dict]:
        out = []
        for slug, (tags, kw, h1, lead) in TOPICS.items():
            tools = [t for t in self.tools if tags & {x.lower() for x in t.get("tags") or []}]
            if len(tools) >= 3:
                out.append({"slug": slug, "kw": kw, "h1": h1, "lead": lead, "tools": tools})
        return out

    def guide(self, cat: dict) -> tuple[dict, str]:
        path = GUIDES / f"{cat['slug']}.md"
        return split_front_matter(path.read_text(encoding="utf-8")) if path.exists() else ({}, "")

    def person(self) -> dict:
        a = self.author
        return {"@type": "Person", "name": a["name"], "url": a["url"], "sameAs": a.get("same_as", []),
                "description": " ".join(a.get("bio", "").split())}

    def logo(self, tool: dict, size: str = "") -> str:
        d = domain(tool["url"])
        return (f'<span class="lg{" lg-" + size if size else ""}" data-l="{e(tool["name"][:1].upper())}" aria-hidden="true">'
                f'<img src="https://www.google.com/s2/favicons?domain={e(d)}&amp;sz=64" alt="" width="32" height="32" '
                f'loading="lazy" decoding="async" onload="this.parentNode.classList.add(&quot;ok&quot;)" onerror="this.remove()"></span>')

    def brand(self, tool: dict, white: bool = False) -> str:
        """Full-colour brand mark from Simple Icons when known, else the favicon on a white tile."""
        si = SIMPLE.get(tool["slug"])
        if not si:
            return self.logo(tool, "xl")
        tint = "-white" if white else ""
        return (f'<img class="bm" src="{self.href(f"/assets/brands/{si}{tint}.svg")}" alt="" width="64" height="64" loading="lazy" decoding="async">')

    def tool_href(self, tool: dict) -> str:
        return self.href(f"/tool/{tool['slug']}/")

    def card_text(self, tool: dict) -> str:
        return {True: "Card required", False: "No card", None: "Card not stated"}[tool.get("card_required")]

    def pill_card(self, tool: dict) -> str:
        c = tool.get("card_required")
        cls = {True: "pill-warn", False: "pill-ok", None: "pill-mute"}[c]
        return f'<span class="pill {cls}">{e(self.card_text(tool))}</span>'

    def status_tag(self, tool: dict, long: bool = False) -> str:
        st = self.st(tool)
        state = tool_state(st)
        text = STATE_TEXT[state]
        if state == "verified" and st.get("verified") and long:
            text = f"Verified {short_date(st['verified'])}"
        cls = {"verified": "pill-ok", "review": "pill-warn", "dead": "pill-bad"}.get(state, "pill-mute")
        mark = icon("check", 12, 2.4) if state == "verified" else '<i class="dot"></i>'
        return f'<span class="pill {cls}">{mark}{e(text)}</span>'

    def checked_date(self, tool: dict) -> str:
        st = self.st(tool)
        return _short(_date_str(st.get("verified") or st.get("checked"))[:10])

    def compare_for(self, a: str, b: str) -> dict | None:
        return next((c for c in self.compares if {c["a"], c["b"]} == {a, b}), None)

    def grave_for(self, name: str) -> dict | None:
        return next((g for g in self.graveyard if g["name"].lower() == name.lower()), None)

    # --- page shell ---------------------------------------------------------------------------
    def write(self, path: str, body: str, *, title: str, description: str, jsonld: list | None = None,
              lastmod: str | None = None, noindex: bool = False, crumbs: list[tuple[str, str]] | None = None,
              share: dict | None = None, group: str = "pages", hero: str = "", bare: bool = True) -> None:
        jsonld = list(jsonld or [])
        if crumbs:
            jsonld.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": n, "item": self.abs(p)} for i, (p, n) in enumerate(crumbs)]})
        image = self.abs("/assets/og.png")
        if share and self.og_ok and not noindex:
            name = og.name_for(path)
            if og.draw(OUT / "og" / name, share.get("kicker", ""), share.get("title", title), share.get("answer", ""),
                       share.get("tone", "ok"), share.get("footer", "")):
                image = self.abs(f"/og/{name}")
        target = OUT / path.lstrip("/")
        if path.endswith("/"):
            target = target / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.layout(path, hero + body, title, description, jsonld, noindex, image), encoding="utf-8")
        if not noindex:
            self.pages.append((path, (lastmod or self.now.strftime("%Y-%m-%d"))[:10], group))
            self.meta.append((path, title, description))

    def layout(self, path: str, body: str, title: str, description: str, jsonld: list, noindex: bool, image: str) -> str:
        site, a = self.cfg["site"], self.author
        canonical = self.abs(path)
        verification = self.cfg.get("seo", {}).get("google_site_verification")
        ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": site["name"], "url": self.url + "/",
               "description": site["description"], "inLanguage": site.get("language", "en"),
               "publisher": self.person(),
               "potentialAction": {"@type": "SearchAction", "target": f"{self.url}/tools/?q={{search_term_string}}",
                                   "query-input": "required name=search_term_string"}}] + jsonld
        v = ASSET_VERSION
        robots = "noindex, follow" if noindex else "index, follow, max-image-preview:large, max-snippet:-1"
        return f"""<!doctype html>
<html lang="{site.get('language', 'en')}" data-type="software" data-radius="sharp">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{canonical}">
<meta name="page-type" content="software"><meta name="site-kind" content="software">
<meta name="author" content="{e(a['name'])}">
<meta name="color-scheme" content="light dark">
<meta name="theme-color" content="#eef0f3" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#0b0c0e" media="(prefers-color-scheme: dark)">
{f'<meta name="google-site-verification" content="{e(verification)}">' if verification else ''}
<link rel="alternate" type="application/rss+xml" title="{e(site['name'])}: free tier changes" href="{self.abs('/feed.xml')}">
<link rel="icon" href="{self.href('/assets/favicon.svg')}" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="preconnect" href="https://www.google.com">
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="{self.href('/assets/style.css')}?v={v}">
<script>(function(d){{var t;try{{t=localStorage.getItem('theme')}}catch(e){{}}d.dataset.theme=t||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light')}})(document.documentElement)</script>
<meta property="og:type" content="{'article' if path.startswith(('/blog/', '/compare/')) and path.count('/') > 2 else 'website'}">
<meta property="og:site_name" content="{e(site['name'])}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{image}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:creator" content="@{e(a.get('twitter', 'SaiDixitNaidu'))}">
<meta name="twitter:image" content="{image}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")}</script>
</head>
<body data-base="{self.base}">
<a class="skip" href="#main">Skip to content</a>
{self.header(path)}
<main id="main">
{body}
</main>
{self.footer()}
{self.cmdk()}
<script src="{self.href('/assets/app.js')}?v={v}" defer></script>
</body>
</html>
"""

    NAV = [("/tools/", "Directory"), ("/compare/", "Compare"), ("/blog/", "Guides"), ("/graveyard/", "Graveyard")]

    def header(self, path: str) -> str:
        def cur(p: str) -> str:
            return ' aria-current="page"' if path == p or (p != "/" and path.startswith(p)) else ""
        links = "".join(f'<a class="nl" href="{self.href(p)}"{cur(p)}>{n}</a>' for p, n in self.NAV)
        mega = "".join(
            f'<a class="mg-item" href="{self.href("/category/" + c["slug"] + "/")}">{cat_icon(c["slug"], 18)}'
            f'<span>{e(c["name"])}</span><small>{len(c["tools"])}</small></a>' for c in self.categories)
        topics = "".join(f'<a href="{self.href("/free/" + t["slug"] + "/")}">{e(t["h1"].replace("Free ", "").capitalize())}</a>'
                         for t in self.topics[:8])
        sheet_cats = "".join(f'<a href="{self.href("/category/" + c["slug"] + "/")}">{e(c["name"])}<small>{len(c["tools"])}</small></a>'
                             for c in self.categories)
        sheet_links = "".join(f'<a class="sh-big" href="{self.href(p)}"{cur(p)}>{n}</a>' for p, n in
                              self.NAV + [("/no-credit-card/", "No credit card"), ("/changes/", "Changelog")])
        return f"""<header class="hd" id="top"><div class="wrap hd-in">
<a class="brand" href="{self.href('/')}" aria-label="freedevtools home">{MARK}<span>freedevtools</span></a>
<nav class="hd-nav" aria-label="Main">
<div class="mega"><button class="nl" type="button" aria-expanded="false" aria-controls="mega" data-mega>Categories{icon("chev", 14)}</button>
<div class="mg-panel" id="mega" hidden><div class="mg-grid">{mega}</div>
<div class="mg-foot"><span class="mono">Popular</span>{topics}<a class="mg-all" href="{self.href('/tools/')}">All {self.stats['tools']} tools {icon("arrow", 14)}</a></div></div></div>
{links}
</nav>
<div class="hd-acts">
<button class="kbtn" type="button" data-cmdk aria-label="Search tools">{icon("search", 15)}<span>Search</span><kbd>/</kbd></button>
<button class="ibtn" type="button" data-theme-toggle aria-label="Switch between light and dark theme"><span class="i-sun">{icon("sun")}</span><span class="i-moon">{icon("moon")}</span></button>
<a class="btn btn-sm hd-cta" href="{self.href('/submit/')}">Submit a tool</a>
<button class="ibtn menu-btn" type="button" aria-expanded="false" aria-controls="sheet" data-menu aria-label="Open menu"><span class="i-open">{icon("menu", 20)}</span><span class="i-x">{icon("close", 20)}</span></button>
</div></div></header>
<div class="sheet" id="sheet" hidden><div class="wrap">
<button class="sh-search" type="button" data-cmdk>{icon("search", 18)}Search {self.stats['tools']} tools</button>
<nav class="sh-nav" aria-label="Mobile">{sheet_links}</nav>
<p class="sh-label mono">Categories</p><nav class="sh-cats" aria-label="Categories">{sheet_cats}</nav>
<a class="btn sh-cta" href="{self.href('/submit/')}">Submit a tool</a>
</div></div>"""

    def footer(self) -> str:
        s = self.stats
        cats = "".join(f'<li><a href="{self.href("/category/" + c["slug"] + "/")}">{e(c["name"])}</a></li>' for c in self.categories)
        popular_slugs = ("supabase", "vercel", "neon", "cloudflare-workers", "netlify", "render", "groq", "resend")
        popular = "".join(f'<li><a href="{self.tool_href(self.by_slug[x])}">Is {e(self.by_slug[x]["name"])} free?</a></li>'
                          for x in popular_slugs if x in self.by_slug)
        popular += "".join(f'<li><a href="{self.href("/compare/" + c["slug"] + "/")}">{e(self.by_slug[c["a"]]["name"])} vs {e(self.by_slug[c["b"]]["name"])}</a></li>'
                           for c in self.compares[:4])
        res = [("/tools/", "Directory"), ("/no-credit-card/", "No credit card needed"), ("/compare/", "Comparisons"),
               ("/blog/", "Guides"), ("/changes/", "Changelog"), ("/graveyard/", "Free Tier Graveyard"), ("/feed.xml", "RSS feed")]
        about = [("/about/", "Methodology"), ("/editorial-policy/", "Editorial policy"), ("/submit/", "Submit a tool"),
                 ("/contact/", "Contact"), ("/privacy/", "Privacy"), ("/terms/", "Terms")]
        col = lambda items: "".join(f'<li><a href="{self.href(p)}">{n}</a></li>' for p, n in items)  # noqa: E731
        topics = "".join(f'<li><a href="{self.href("/free/" + t["slug"] + "/")}">{e(t["h1"])}</a></li>' for t in self.topics)
        return f"""<footer class="ft"><div class="wrap">
<div class="ft-top"><p class="ft-say">Ship on $0. Hear about it first when a free tier changes.</p>
<div class="ft-acts"><a class="btn btn-inv" href="{self.href('/tools/')}">Browse {s['tools']} tools</a>
<a class="btn btn-ghost-inv" href="{self.href('/feed.xml')}">{icon("rss", 15)}RSS feed</a></div></div>
<div class="ft-cols">
<div><h2 class="ft-h">Categories</h2><ul class="ft-list ft-two">{cats}</ul></div>
<div><h2 class="ft-h">Popular</h2><ul class="ft-list">{popular}</ul></div>
<div><h2 class="ft-h">Topics</h2><ul class="ft-list">{topics}</ul></div>
<div><h2 class="ft-h">Resources</h2><ul class="ft-list">{col(res)}</ul><h2 class="ft-h ft-h2">About</h2><ul class="ft-list">{col(about)}</ul></div>
</div>
<div class="ft-base"><span>© {self.year} freedevtools · by <a href="{e(self.author['url'])}" rel="author">{e(self.author['name'])}</a></span>
<span class="mono">{s['tools']} free tiers · read {self.checks_per_day}× a day · last check {e(stamp(s['last_run']))}</span>
<span>Not affiliated with any listed company. Names and logos belong to their owners.</span>
<a class="ft-top-link" href="#top">Back to top</a></div>
</div></footer>"""

    def cmdk(self) -> str:
        return (f'<div class="cmdk" id="cmdk" hidden><div class="cmdk-bg" data-close></div>'
                f'<div class="cmdk-panel" role="dialog" aria-modal="true" aria-label="Search">'
                f'<label class="cmdk-in">{icon("search", 18)}<span class="sr">Search</span>'
                f'<input id="cmdk-q" type="search" placeholder="Search {self.stats["tools"]} tools: postgres, email, no card…" '
                f'autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="cmdk-list">'
                f'<kbd>esc</kbd></label><ul class="cmdk-list" id="cmdk-list" role="listbox"></ul>'
                f'<p class="cmdk-foot mono"><span>↑↓ move</span><span>↵ open</span><span>esc close</span></p></div></div>')

    # --- building blocks ----------------------------------------------------------------------
    def crumbs_html(self, crumbs: list[tuple[str, str]]) -> str:
        items = "".join((f'<li><a href="{self.href(p)}">{e(n)}</a></li>' if i < len(crumbs) - 1
                         else f'<li aria-current="page">{e(n)}</li>') for i, (p, n) in enumerate(crumbs))
        return f'<nav class="crumbs" aria-label="Breadcrumb"><ol>{items}</ol></nav>'

    def phead(self, crumbs: list[tuple[str, str]] | None, kicker: list[str], h1: str, lede: str = "",
              extra: str = "", aside: str = "", cls: str = "") -> str:
        kick = '<span class="sep">·</span>'.join(f"<span>{e(k)}</span>" for k in kicker if k)
        return (f'<section class="ph {cls}" data-enter><div class="wrap ph-in"><div class="ph-main">'
                + (self.crumbs_html(crumbs) if crumbs else "")
                + (f'<p class="kicker mono">{kick}</p>' if kick else "")
                + f'<h1 class="ph-h">{h1}</h1>'
                + (f'<p class="ph-lede">{lede}</p>' if lede else "") + extra + "</div>"
                + (f'<div class="ph-aside">{aside}</div>' if aside else "") + "</div></section>")

    def card(self, tool: dict, i: int = 0, me: bool = False) -> str:
        """One tool as a list row (directory, categories, alternatives)."""
        state = self.state(tool)
        card = tool.get("card_required")
        card_attr = "yes" if card is True else "no" if card is False else "unknown"
        tags = tool.get("tags") or []
        search = " ".join([tool["name"], tool["description"], tool["free_tier"], " ".join(tags),
                           self.cat_names.get(tool["category"], ""), "no card no credit card" if card is False else ""]).lower()
        status = self.status_tag(tool) if state in ("verified", "review", "dead") else ""
        return (f'<article class="row{" is-me" if me else ""}" data-slug="{e(tool["slug"])}" data-name="{e(tool["name"])}" '
                f'data-cat="{e(tool["category"])}" data-cat-name="{e(self.cat_names.get(tool["category"], ""))}" '
                f'data-search="{e(search)}" data-card="{card_attr}" data-state="{state}" data-rank="{i}" '
                f'data-free="{e(tool["free_tier"])}" data-url="{e(tool["url"])}">'
                f'<a class="row-name" href="{self.tool_href(tool)}">{self.logo(tool)}<span><b>{e(tool["name"])}</b>'
                f'<small class="mono">{"You are here" if me else e(domain(tool["url"]))}</small></span></a>'
                f'<p class="row-free">{e(tool["free_tier"])}</p>'
                f'<p class="row-meta">{self.pill_card(tool)}{status}</p>'
                f'<p class="row-acts"><button class="mini" type="button" data-copy-free aria-label="Copy the {e(tool["name"])} free plan">{icon("copy", 14)}</button>'
                f'<button class="mini" type="button" data-stack-toggle aria-label="Add {e(tool["name"])} to your $0 stack">{icon("plus", 14)}</button></p>'
                f'</article>')

    def rows(self, tools: list[dict], me: str = "", head: bool = True) -> str:
        top = ('<div class="rows-head mono" aria-hidden="true"><span>Tool</span><span>Free plan</span><span>Card · status</span><span></span></div>'
               if head else "")
        return f'<div class="rows">{top}{"".join(self.card(t, i, t["slug"] == me) for i, t in enumerate(tools))}</div>'

    def tile(self, tool: dict) -> str:
        return (f'<a class="tile" href="{self.tool_href(tool)}"><span class="tile-top">{self.logo(tool)}'
                f'<span><b>{e(tool["name"])}</b><small class="mono">{e(self.cat_names.get(tool["category"], ""))}</small></span></span>'
                f'<span class="tile-free">{e(first_clause(tool["free_tier"]))}</span>'
                f'<span class="tile-foot">{self.pill_card(tool)}<span class="go">{icon("arrow", 15)}</span></span></a>')

    def link_list(self, items: list[tuple[str, str, str]]) -> str:
        """(href, title, meta) rows with an arrow."""
        return '<ul class="links">' + "".join(
            f'<li><a href="{self.href(h)}"><span>{e(t)}</span><small class="mono">{e(m)}</small>{icon("arrow", 15)}</a></li>'
            for h, t, m in items) + "</ul>"

    def faq(self, items: list[tuple[str, str]], heading: str = "Questions") -> tuple[str, dict]:
        html_out = (f'<section class="sec" id="faq"><div class="wrap narrow"><h2 class="h2">{e(heading)}</h2><div class="faq">'
                    + "".join(f'<details><summary>{e(q)}{icon("plus", 18)}</summary><p>{e(a)}</p></details>' for q, a in items)
                    + "</div></div></section>")
        ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in items]}
        return html_out, ld

    def change_list(self, events: list[dict], limit: int | None = None) -> str:
        """Free-plan changes: date, tool, label, before -> after and the quoted pricing-page line."""
        items = []
        for ev in events:
            if ev["type"] not in EVENT_LABELS:
                continue
            tool = self.by_slug.get(ev["slug"])
            grave = self.grave_for(ev.get("name", ""))
            if ev["type"] == "removed" or not tool:
                target = f"/graveyard/{grave['slug']}/" if grave else "/graveyard/"
            else:
                target = f"/tool/{ev['slug']}/"
            d_str = _date_str(ev.get("date"))
            if ev.get("old") and ev.get("new"):
                detail = (f'<div class="diff"><p class="diff-old"><i aria-hidden="true">−</i><span>{e(ev["old"])}</span></p>'
                          f'<p class="diff-new"><i aria-hidden="true">+</i><span>{e(ev["new"])}</span></p></div>')
            elif ev.get("new"):
                detail = f'<p class="log-now">Now: {e(ev["new"])}</p>'
            else:
                detail = ""
            if ev.get("evidence"):
                src = domain(tool["pricing_url"]) if tool and tool.get("pricing_url") else "the pricing page"
                detail += (f'<blockquote class="quote"><p>“{e(" ".join(ev["evidence"].split()))}”</p>'
                           f'<cite class="mono">{e(src)}</cite></blockquote>')
            kind_cls = {"reduced": "bad", "removed": "bad", "flagged": "warn", "link_dead": "warn",
                        "improved": "ok", "added": "ok", "link_recovered": "ok", "flag_cleared": "ok"}.get(ev["type"], "mute")
            items.append(f'<li class="log-item" id="{e(ev.get("time", ""))}"><time class="mono" datetime="{e(d_str)}">{e(_short(d_str) or d_str)}</time>'
                         f'<div class="log-body"><p class="log-head">{self.logo(tool, "sm") if tool else ""}'
                         f'<a href="{self.href(target)}">{e(ev["name"])}</a><span class="pill pill-{kind_cls}">{EVENT_LABELS[ev["type"]]}</span></p>'
                         f'{detail}</div></li>')
            if limit and len(items) >= limit:
                break
        return f'<ol class="log">{"".join(items)}</ol>' if items else ""

    def timeline(self) -> str:
        dated = sorted(((g, _date_str(g.get("date"))) for g in self.graveyard if g.get("date")), key=lambda p: p[1])
        dated = [(g, d) for g, d in dated if re.match(r"^\d{4}", d)]
        if not dated:
            return ""
        start = min(int(d[:4]) for _, d in dated)
        end = max(int(d[:4]) for _, d in dated) + 1
        span = (end - start) * 12

        def x(d_str: str) -> float:
            p = d_str.split("-")
            m = int(p[1]) if len(p) > 1 and p[1].isdigit() else 1
            return round(((int(p[0]) - start) * 12 + m - 1) / span * 100, 2)

        years = "".join(f'<span style="left:{(y - start) * 12 / span * 100:.2f}%">{y}</span>' for y in range(start, end + 1))
        pins = "".join(f'<a class="tl-pin{" up" if i % 2 else ""}" style="--x:{x(d)}%" href="{self.href("/graveyard/" + g["slug"] + "/")}">'
                       f'<b>{e(g["name"])}</b><time class="mono">{e(_short(d) or d)}</time></a>' for i, (g, d) in enumerate(dated))
        return (f'<div class="tl" role="img" aria-label="Timeline of ended free tiers, {start} to {end - 1}">'
                f'<div class="tl-track">{pins}</div><div class="tl-years mono">{years}</div></div>')

    @staticmethod
    def _hhmm(value: str | date | datetime | None) -> str:
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, date):
            return f"{value.strftime('%b')} {value.day}, {value.year}"
        else:
            dt = parse_iso(value)
        return f"{dt.strftime('%b')} {dt.day}, {dt.strftime('%H:%M UTC')}" if dt else "not yet"

    @staticmethod
    def read_time(text: str) -> int:
        return max(2, round(len(text.split()) / 200) + 1)

    _FREE_HEAD = re.compile(r"^(free|hobby|free plan|free tier|free forever|spark|sandbox|personal|community|developer free)\b.{0,18}$", re.I)
    _PAID_HEAD = re.compile(r"^(pro|team|teams|business|enterprise|scale|growth|plus|premium|launch|startup)\b.{0,14}$", re.I)
    _NOISE = re.compile(r"licen[cs]e|sponsor|pull request|github|open[- ]source|issues|\bstars?\b|\bfork|copyright|cookie|privacy|terms", re.I)
    _SKIP = re.compile(r"^(start|get started|sign ?up|try|contact|learn more|see |choose|buy|upgrade)", re.I)

    def _free_block(self, slug: str) -> tuple[list[str], str]:
        """The free plan's own lines from the stored pricing page text, plus the first paid price after it."""
        path = DATA / "snapshots" / f"{slug}.txt"
        if not path.exists():
            return [], ""
        lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()[1:] if ln.strip()]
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

    def _with_toc(self, html_str: str) -> tuple[str, str]:
        used: dict[str, int] = {}
        found: list[tuple[int, str, str]] = []

        def repl(m: re.Match) -> str:
            lvl, inner = int(m.group(1)), m.group(2)
            txt = html.unescape(re.sub(r"<[^>]+>", "", inner)).strip()
            base = re.sub(r"[^a-z0-9]+", "-", txt.lower()).strip("-") or "section"
            used[base] = used.get(base, 0) + 1
            hid = base if used[base] == 1 else f"{base}-{used[base]}"
            found.append((lvl, hid, txt))
            return f'<h{lvl} id="{hid}">{inner}</h{lvl}>'

        if "<h2" not in html_str:
            html_str = re.sub(r"<(/?)h3([ >])", r"<\1h2\2", html_str)
        updated = re.sub(r"<h([234])>(.*?)</h\1>", repl, html_str, flags=re.S)
        h2s = [x for x in found if x[0] == 2]
        if len(h2s) < 2:
            return updated, ""
        lis = "".join(f'<li><a href="#{hid}">{e(re.sub(r"^[0-9]+[.)] +", "", txt))}</a></li>' for _, hid, txt in h2s)
        return updated, (f'<nav class="toc" aria-label="On this page"><p class="toc-h mono">On this page</p><ol>{lis}</ol></nav>')

    def article(self, raw_html: str, aside_extra: str = "") -> str:
        body, toc = self._with_toc(raw_html)
        return (f'<div class="wrap read"><aside class="read-side">{toc}{aside_extra}</aside>'
                f'<article class="prose">{body}</article></div>')

    def band(self, inner: str, cls: str = "") -> str:
        return f'<section class="band {cls}"><div class="wrap">{inner}</div></section>'

    # --- home ---------------------------------------------------------------------------------
    def home(self) -> None:
        s = self.stats
        pick = lambda slugs: [self.by_slug[x] for x in slugs if x in self.by_slug]
        # hero receipt: one real stack, every line read off its pricing page, total $0.00
        stack = [(lbl, self.by_slug[sl]) for lbl, sl in (("Hosting", "vercel"), ("Database", "supabase"), ("Auth", "auth0"),
                                                         ("Email", "resend"), ("AI API", "groq"), ("Edge", "cloudflare-workers"))
                 if sl in self.by_slug][:5]

        def limit(t: dict) -> str:
            num, lbl = metric(t["free_tier"])
            return f"{num} {lbl}" if num != "$0" else clip(first_clause(t["free_tier"]), 44)

        rc_lines = "".join(
            f'<li><a href="{self.tool_href(t)}"><span class="rc-cat">{i + 1:02d} · {e(lbl)}</span>'
            f'<span class="rc-tool">{self.logo(t, "sm")}<b>{e(t["name"])}</b></span>'
            f'<span class="rc-lim">{e(limit(t))}</span><span class="rc-amt">$0.00</span></a></li>'
            for i, (lbl, t) in enumerate(stack))
        need_card = sum(1 for _, t in stack if t.get("card_required"))
        card_line = "Not required" if not need_card else f"Required for {need_card}"
        run = _date_str(s["last_run"])
        seed = hashlib.sha1(run.encode()).digest() * 3
        bars, x = [], 0
        for b in seed[:44]:
            w = 1 + b % 3
            bars.append(f'<rect x="{x}" width="{w}" height="40"/>')
            x += w + 1 + (b >> 4) % 3
        barcode = f'<svg class="rc-bar" viewBox="0 0 {x} 40" preserveAspectRatio="none" aria-hidden="true">{"".join(bars)}</svg>'
        chips = "".join(f'<a class="chip" href="{self.href(h)}">{e(t)}</a>' for h, t in [
            ("/category/databases/", "Postgres & databases"), ("/category/app-hosting/", "Backend hosting"),
            ("/category/ai-apis/", "LLM APIs"), ("/category/email/", "Email APIs"), ("/no-credit-card/", "No credit card")])
        hero = f"""<section class="hero hero-rc" data-enter><div class="wrap hero-in">
<div class="hero-copy">
<p class="kicker mono"><span class="live"></span>Developer free tiers · checked {self.checks_per_day}× a day</p>
<h1 class="hero-h">Ship the whole stack <span class="hero-zero">for&nbsp;$0.</span></h1>
<p class="hero-lede">Hosting, databases, auth, email and AI APIs with a real free plan, each limit read straight off the official pricing page. {s['no_card']} of {s['tools']} need no credit card.</p>
<form class="hero-search" action="{self.href('/tools/')}" method="get" role="search">
<label for="hero-q" class="sr">Search free tools</label>{icon("search", 20)}
<input id="hero-q" name="q" type="search" placeholder="Try “postgres”, “10 GB” or “no card”" autocomplete="off">
<button class="btn" type="submit">Search</button></form>
<nav class="chips" aria-label="Popular searches">{chips}</nav>
<dl class="hero-stats"><div><dt>Tools tracked</dt><dd>{s['tools']}</dd></div><div><dt>No card needed</dt><dd>{s['no_card']}</dd></div>
<div><dt>Quoted word for word</dt><dd>{s['verified']}</dd></div></dl>
</div>
<figure class="rc" aria-label="A full stack on free plans, totalling $0 a month">
<div class="rc-slot mono"><span class="live"></span>Read {e(stamp(s['last_run']))}<i aria-hidden="true"></i></div>
<div class="rc-feed"><div class="rc-paper mono">
<p class="rc-head"><b>freedevtools</b><span>Stack receipt · No. {e(run[:10].replace("-", ""))}</span></p>
<ol class="rc-lines">{rc_lines}</ol>
<dl class="rc-sum"><div><dt>Subtotal</dt><dd>$0.00</dd></div><div><dt>Credit card</dt><dd>{card_line}</dd></div>
<div class="rc-total"><dt>Total / month</dt><dd>$0.00</dd></div></dl>
{barcode}
<p class="rc-foot">Limits quoted from {len(stack)} official pricing pages</p>
</div></div><span class="rc-stamp" aria-hidden="true">Checked<small>{self.checks_per_day}× a day</small></span>
</figure>
</div></section>"""

        brand_row = "".join(
            f'<a class="dz-brand" href="{self.tool_href(self.by_slug[sl])}" aria-label="{e(self.by_slug[sl]["name"])}">'
            f'<img src="{self.href("/assets/brands/" + ic + ("-white" if ic in BRAND_DARK else "") + ".svg")}" alt="" width="64" height="64" loading="lazy">'
            f'<span class="mono">{e(self.by_slug[sl]["name"])}</span></a>'
            for sl, ic in BRAND_BAND if sl in self.by_slug)

        covers = ("cv-dark", "cv-cobalt", "cv-warm", "cv-plum", "cv-emerald")
        feat = pick(("vercel", "supabase", "cloudflare-workers", "groq", "resend"))
        feat = (feat + [t for t in self.tools if t not in feat])[:5]

        def scene(t: dict, i: int) -> str:
            num, lbl = metric(t["free_tier"])
            pill = f"{num} {lbl} · $0" if num != "$0" else f"Free plan · {self.card_text(t)}"
            return (f'<a class="sc{" sc-wide" if i == 3 else ""}" href="{self.tool_href(t)}">'
                    f'<span class="sc-media {covers[i % 5]}" aria-hidden="true"><span class="sc-in"><span class="sc-tile">{self.brand(t)}</span>'
                    f'<span class="sc-pill mono"><i class="dot-ok"></i>{e(pill)}</span></span></span>'
                    f'<span class="sc-body"><b>{e(t["name"])}</b><span>{e(clip(first_clause(t["free_tier"]), 120))}</span>'
                    f'<small class="mono">{e(self.cat_names.get(t["category"], ""))} · {e(self.card_text(t))}</small></span></a>')

        feat_html = "".join(scene(t, i) for i, t in enumerate(feat))

        cat_cards = "".join(
            f'<a class="cat" href="{self.href("/category/" + c["slug"] + "/")}">'
            f'<span class="cat-top">{cat_icon(c["slug"], 22)}<small class="mono">{len(c["tools"])}</small></span>'
            f'<b>{e(c["name"])}</b><span class="cat-logos">{"".join(self.logo(t, "sm") for t in c["tools"][:4])}</span></a>'
            for c in self.categories)
        steps = [("01", "Read the pricing page", f"Each tool's official plans page is fetched {self.checks_per_day} times a day. No third-party reviews."),
                 ("02", "Quote the limit", "A plan is marked verified only when its key limit can be quoted word for word from that page."),
                 ("03", "Confirm a change twice", "A cut or removal is published only after two checks on different days agree."),
                 ("04", "Keep the record", "Every change lands in the public changelog. Ended plans move to the Graveyard.")]
        step_html = "".join(f'<li><span class="mono">{n}</span><h3>{t}</h3><p>{d}</p></li>' for n, t, d in steps)
        log = self.change_list(self.changes[::-1], limit=4)
        g0 = self.graveyard[0] if self.graveyard else None
        grave = (f'<a class="grave-card" href="{self.href("/graveyard/" + g0["slug"] + "/")}"><span class="grave-cover" aria-hidden="true">RIP</span>'
                 f'<span class="kicker mono">Latest in the Graveyard · {e(_short(_date_str(g0.get("date"))))}</span>'
                 f'<b>{e(g0["name"])}</b><span>{e(g0["what_happened"])}</span><span class="go">Free alternatives {icon("arrow", 15)}</span></a>') if g0 else ""

        def cmp_card(c: dict, i: int) -> str:
            a, b = self.by_slug[c["a"]], self.by_slug[c["b"]]
            return (f'<a class="sc" href="{self.href("/compare/" + c["slug"] + "/")}"><span class="sc-media sc-short {covers[(i + 1) % 5]}" aria-hidden="true">'
                    f'<span class="sc-in sc-vs"><span class="sc-tile">{self.brand(a)}</span><i>vs</i><span class="sc-tile">{self.brand(b)}</span></span></span>'
                    f'<span class="sc-body"><small class="mono">Comparison · {e(self.cat_names.get(c["category"], ""))}</small>'
                    f'<b>{e(a["name"])} vs {e(b["name"])}: which free plan is better?</b><span>{e(clip(c.get("description") or "", 130))}</span></span></a>')

        cmp_html = "".join(cmp_card(c, i) for i, c in enumerate(self.compares[:3]))
        reads = [(f"/blog/{p['slug']}/", p["title"], POST_KINDS.get(p["kind"], "Guide")) for p in self.posts[:5]]
        body = f"""<section class="dz-brands" aria-labelledby="dz-brands-h">
<div class="dz-brands-row">{brand_row}</div>
<h2 id="dz-brands-h" class="dz-brands-h">Every free plan you already use, in one list</h2>
<p class="dz-brands-dek">{s['tools']} tools across hosting, databases, auth, email and AI, each linked to its official pricing page.</p>
<div class="dz-brands-acts"><a class="dz-brands-btn" href="{self.href('/tools/')}">Browse all tools {icon("up-right", 14, 2)}</a>
<button type="button" class="dz-brands-link" data-cmdk>Search {icon("up-right", 14, 2)}</button></div>
</section>

<section class="dz-intro wrap">
<h2 class="dz-statement">Ship the host, the database, auth and email <span class="soft">before you pay for any of it.</span></h2>
<div class="dz-intro-acts"><a class="dz-dash" href="{self.href('/tools/')}">— Explore {s['tools']} tools</a><a class="dz-dash" href="{self.href('/compare/')}">— Compare free plans</a></div>
<dl class="dz-facts"><div><dt>Tools tracked</dt><dd>{s['tools']}</dd></div><div><dt>No card needed</dt><dd>{s['no_card']}</dd></div>
<div><dt>Quoted and verified</dt><dd>{s['verified']}</dd></div><div><dt>Free plans ended</dt><dd>{len(self.graveyard)}</dd></div></dl>
</section>

<section class="sec" id="popular"><div class="wrap">
<div class="sec-head"><h2 class="h2">Free tiers developers start with</h2><a class="more" href="{self.href('/tools/')}">All {s['tools']} tools {icon("arrow", 15)}</a></div>
<div class="scenes">{feat_html}</div></div></section>

<section class="sec" id="categories"><div class="wrap">
<div class="sec-head"><h2 class="h2">Pick what you are building on</h2><a class="more" href="{self.href('/tools/')}">Open the directory {icon("arrow", 15)}</a></div>
<div class="cats">{cat_cards}</div></div></section>

<section class="sec sec-band"><div class="wrap"><div class="band-card" data-spot>
<div class="band-grid"><div><p class="kicker mono">Method</p><h2 class="h2">How a listing stays true</h2>
<p class="band-lede">Free plans change without notice. These four rules decide what appears here.</p>
<a class="btn btn-inv" href="{self.href('/about/')}">Read the methodology</a></div>
<ol class="steps">{step_html}</ol></div></div></div></section>

<section class="sec"><div class="wrap split">
<div><div class="sec-head"><h2 class="h2">What changed this week</h2><a class="more" href="{self.href('/changes/')}">Full changelog {icon("arrow", 15)}</a></div>{log}</div>
<div class="split-side">{grave}<div class="sec-head sm"><h2 class="h3">Latest guides</h2><a class="more" href="{self.href('/blog/')}">All guides {icon("arrow", 15)}</a></div>{self.link_list(reads)}</div>
</div></section>

<section class="sec"><div class="wrap">
<div class="sec-head"><h2 class="h2">Comparisons</h2><a class="more" href="{self.href('/compare/')}">All comparisons {icon("arrow", 15)}</a></div>
<div class="scenes scenes-3">{cmp_html}</div></div></section>

<section class="close"><div class="wrap close-in"><p class="close-word" aria-hidden="true">$0</p>
<div><h2 class="h2">Build the whole stack before you pay for any of it</h2>
<p>{s['no_card']} tools on this list start without a credit card. Pick a host, a database, auth and email, then check what each free plan stops at.</p>
<div class="acts"><a class="btn" href="{self.href('/tools/')}">Open the directory</a><a class="btn btn-ghost" href="{self.href('/no-credit-card/')}">See no-card tools</a></div></div></div></section>"""
        self.write("/", body, hero=hero, group="pages",
                   title=fit(f"Free Developer Tools: {s['tools']} Free Tiers, Checked Daily",
                             "Free Developer Tools, Checked Daily"),
                   description=describe("", f"{s['tools']} free tiers for hosting, databases, auth, email and AI APIs. "
                                            f"Limits re-checked against each pricing page {self.checks_per_day}× a day",
                                        f"{s['no_card']} need no card."),
                   lastmod=_date_str(s["last_run"])[:10] or None,
                   share={"kicker": f"{s['tools']} free tiers · checked {self.checks_per_day}× a day",
                          "title": "Free tiers for developers, checked against the pricing page",
                          "answer": f"{s['no_card']} need no credit card. Hosting, databases, auth, email, AI APIs.",
                          "footer": "free developer tools"},
                   jsonld=[{"@context": "https://schema.org", "@type": "ItemList", "name": "Free developer tool categories",
                            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": c["name"],
                                                 "url": self.abs(f"/category/{c['slug']}/")} for i, c in enumerate(self.categories)]}])

    # --- directory ----------------------------------------------------------------------------
    def directory(self) -> None:
        s = self.stats
        pills = (f'<a href="#tools" data-cat-select="all" class="cpill on" aria-pressed="true">All <small>{s["tools"]}</small></a>'
                 + "".join(f'<a href="#{c["slug"]}" data-cat-select="{c["slug"]}" class="cpill" aria-pressed="false">'
                           f'{e(c["name"])} <small>{len(c["tools"])}</small></a>' for c in self.categories))
        presets = "".join(f'<button type="button" class="chip s-preset" data-preset="{pid}">{e(name)}</button>'
                          for pid, name, _ in STACK_PRESETS)
        presets_data = {pid: [{"slug": t["slug"], "name": t["name"], "cat": self.cat_names.get(t["category"], ""),
                               "free": t["free_tier"], "url": t["url"],
                               "card": "yes" if t.get("card_required") is True else "no" if t.get("card_required") is False else "unknown"}
                              for sl in slugs if (t := self.by_slug.get(sl))] for pid, _, slugs in STACK_PRESETS}
        groups = "".join(f'<section class="group" id="{c["slug"]}" data-group="{c["slug"]}"><div class="group-head">'
                         f'<h2 class="h3">{cat_icon(c["slug"])}{e(c["name"])} <small class="mono">{len(c["tools"])}</small></h2>'
                         f'<a class="more" href="{self.href("/category/" + c["slug"] + "/")}">Category guide {icon("arrow", 14)}</a></div>'
                         f'{self.rows(c["tools"])}</section>' for c in self.categories)
        finder = (f'<div class="finder"><label class="finder-q">{icon("search", 20)}<span class="sr">Search tools</span>'
                  f'<input id="q" type="search" placeholder="Search {s["tools"]} free plans: postgres, 10 GB, llm…" autocomplete="off"></label>'
                  f'<div class="finder-opts" role="group" aria-label="Filters">'
                  f'<label class="tog"><input type="checkbox" id="f-card"><span>No credit card</span></label>'
                  f'<label class="tog"><input type="checkbox" id="f-verified"><span>Quoted and verified</span></label>'
                  f'<label class="sel"><span class="sr">Sort</span><select id="sort-tools"><option value="recommended">Recommended order</option>'
                  f'<option value="name">Name A–Z</option><option value="verified">Verified first</option></select></label></div></div>')
        hero = self.phead([("/", "Home"), ("/tools/", "Directory")], ["Directory", f"Checked {_short(_date_str(s['last_run'])[:10])}"],
                          "Every free developer plan, in one list",
                          f"{s['tools']} free plans across {len(self.categories)} categories. {s['no_card']} need no credit card, "
                          f"{s['verified']} are quoted word for word from the pricing page.", finder)
        body = f"""<section class="sec sec-tight" id="tools"><div class="wrap">
<nav class="cat-pills" aria-label="Filter by category">{pills}</nav>
<p class="dir-bar"><span id="count" class="mono" aria-live="polite">{s['tools']} tools</span>
<button type="button" class="linkbtn" id="clear-filters" hidden>Clear filters</button></p>
{groups}
<p id="none" class="empty" hidden>No tools match. <button type="button" class="linkbtn" id="none-reset">Clear filters</button></p>
</div></section>
<aside class="stack-box is-collapsed" id="stack-builder" aria-label="$0 stack builder">
<div class="stack-bar"><p class="stack-title"><b>$0 stack</b><span class="mono" id="stack-count">0 tools · $0/mo</span></p>
<div class="stack-presets" role="group" aria-label="Starter stacks">{presets}</div>
<button type="button" class="btn btn-sm" id="stack-expand" aria-expanded="false" aria-controls="stack-drawer">Open</button></div>
<div class="stack-drawer" id="stack-drawer" hidden><div class="stack-slots" id="stack-slots"><p class="muted">Pick a starter stack or press + on any tool.</p></div>
<p class="stack-foot"><span class="mono" id="stack-summary">0 tools · $0/mo</span>
<button type="button" class="mini-text" id="stack-copy" hidden>Copy as Markdown</button><button type="button" class="mini-text" id="stack-clear" hidden>Clear</button></p></div>
</aside>
<script id="stack-presets" type="application/json">{json.dumps(presets_data, ensure_ascii=False).replace("</", "<\\/")}</script>"""
        self.write("/tools/", body, hero=hero, crumbs=[("/", "Home"), ("/tools/", "Directory")],
                   title=fit(f"All {s['tools']} Free Developer Tools, Searchable ({self.year})",
                             f"All {s['tools']} Free Developer Tools, Searchable"),
                   description=describe(f"Search and filter {s['tools']} free developer plans", "by category, credit card requirement and verification status",
                                        f"{s['no_card']} need no card."),
                   lastmod=_date_str(s["last_run"])[:10] or None,
                   share={"kicker": "Directory", "title": f"All {s['tools']} free developer tools",
                          "answer": f"Filter by category, no credit card ({s['no_card']}) and verified ({s['verified']}).",
                          "footer": "searchable directory"})

    # --- category -----------------------------------------------------------------------------
    def category(self, cat: dict) -> None:
        meta, md = self.guide(cat)
        kw, h1, noun = CAT_SEO.get(cat["slug"], (f"Free {cat['name']}", f"Free {cat['name'].lower()}", cat["name"].lower()))
        tools = cat["tools"]
        n = len(tools)
        no_card = [t for t in tools if t.get("card_required") is False]
        verified = [t for t in tools if self.state(t) == "verified"]
        updated = _date_str(meta.get("updated")) or _date_str(self.stats["last_run"])[:10]
        intro_md, _, rest_md = md.partition("## ")
        rest_md = ("## " + rest_md) if rest_md else ""
        intro = self._content_html(intro_md) if intro_md.strip() else ""
        top = next((t for t in tools if self.state(t) == "verified" and t.get("card_required") is False), tools[0])
        aside = (self.thumb(sorted(tools, key=lambda t: t["slug"] not in SIMPLE)[:4], self.cover_for(cat["slug"]), f"{n} tools", big=True)
                 + f'<a class="pick" href="{self.tool_href(top)}"><span class="kicker mono">Top pick</span>'
                 f'<span class="pick-name">{self.logo(top)}<b>{e(top["name"])}</b></span>'
                 f'<span class="pick-free">{e(first_clause(top["free_tier"]))}</span>'
                 f'<span class="pick-foot">{self.pill_card(top)}{self.status_tag(top)}</span></a>')
        hero = self.phead([("/", "Home"), ("/tools/", "Directory"), (f"/category/{cat['slug']}/", cat["name"])],
                          ["Category", f"{n} tools", f"Updated {_short(updated)}"],
                          f"{e(h1)} <span class=\"muted-h\">({self.year})</span>",
                          e(cat["description"]),
                          f'<p class="facts mono"><span>{len(no_card)} need no card</span><span>{len(verified)} quoted word for word</span>'
                          f'<span>Ranked by what you get for $0</span></p>', aside, cls="ph-post ph-cat")
        topics = [t for t in self.topics if any(x["category"] == cat["slug"] for x in t["tools"])]
        compares = [c for c in self.compares if c["category"] == cat["slug"]]
        lead = lambda ts: sorted(ts, key=lambda x: x["slug"] not in SIMPLE)[:4]
        related = ([self.post_card(f"/compare/{c['slug']}/", "Comparison", f"{self.by_slug[c['a']]['name']} vs {self.by_slug[c['b']]['name']}",
                                   c["description"], _short(c["date"]), "compare", [self.by_slug[c["a"]], self.by_slug[c["b"]]], self.cover_for(c["slug"]), vs=True)
                    for c in compares]
                   + [self.post_card(f"/free/{t['slug']}/", "Topic", t["h1"], t["lead"], f"{len(t['tools'])} tools", "topic",
                                     lead(t["tools"]), self.cover_for(t["slug"])) for t in topics[:4]]
                   + [self.post_card(f"/alternatives/{t['slug']}/", "Alternatives", f"Free {t['name']} alternatives",
                                     f"Other free {noun} compared with what {t['name']} gives you for $0.", f"{n - 1} options", "alt",
                                     [t] + lead([x for x in tools if x is not t])[:3], self.cover_for("alt-" + t["slug"])) for t in tools[:3]])[:6]
        guide_html = self.article(self._content_html(rest_md)) if rest_md.strip() else ""
        faq_items = [(f"What is the best free {noun.rstrip('s') if noun.endswith('s') else noun} for developers?",
                      f"{top['name']} is our top pick: {sentence(top['free_tier'])} "
                      f"It is {'verified against its pricing page' if self.state(top) == 'verified' else 'listed from its pricing page'} "
                      f"and {'needs no credit card' if top.get('card_required') is False else 'may ask for a card'}."),
                     (f"Which free {noun} need no credit card?",
                      (", ".join(t["name"] for t in no_card) + "." if no_card else "Every tool here asks for a card or does not say.")),
                     (f"How often are these {noun} checked?",
                      f"Each pricing page is re-read {self.checks_per_day} times a day. Changes appear in the changelog once a second check confirms them.")]
        faq_html, faq_ld = self.faq(faq_items)
        body = (f'<section class="sec sec-tight" id="cat-tools"><div class="wrap">'
                + (f'<div class="lead prose">{intro}</div>' if intro else "")
                + f'<div class="sec-head"><h2 class="h2">All {n} {e(noun)}, ranked</h2></div>{self.rows(tools)}</div></section>'
                + (f'<section class="sec sec-guide" id="guide"><div class="wrap"><h2 class="h2">How to choose</h2></div>{guide_html}</section>' if guide_html else "")
                + (f'<section class="sec"><div class="wrap"><h2 class="h2">Related guides and comparisons</h2><div class="scenes scenes-3">{"".join(related)}</div></div></section>' if related else "")
                + faq_html)
        title = fit(f"{n} {kw} ({self.year})", f"{kw} ({self.year})", kw)
        self.write(f"/category/{cat['slug']}/", body, hero=hero, group="categories",
                   crumbs=[("/", "Home"), ("/tools/", "Directory"), (f"/category/{cat['slug']}/", cat["name"])],
                   title=title,
                   description=describe("", f"{n} free {noun} compared: " + ", ".join(t["name"] for t in tools[:4]),
                                        f"{len(no_card)} need no card. Checked {_short(updated)}."),
                   share={"kicker": f"Category · {n} tools", "title": h1, "footer": f"updated {_short(updated)}",
                          "answer": f"Top pick: {top['name']}. {len(no_card)} of {n} need no credit card."},
                   lastmod=updated,
                   jsonld=[{"@context": "https://schema.org", "@type": "CollectionPage", "name": h1, "dateModified": updated,
                            "author": self.person(), "mainEntity": {"@type": "ItemList", "itemListElement": [
                                {"@type": "ListItem", "position": i + 1, "name": t["name"], "url": self.abs(f"/tool/{t['slug']}/")}
                                for i, t in enumerate(tools)]}}, faq_ld])

    # --- tool ---------------------------------------------------------------------------------
    def tool(self, cat: dict, tool: dict) -> None:
        st = self.st(tool)
        state = tool_state(st)
        name = tool["name"]
        verified = st.get("verified")
        checked = _short(_date_str(verified or st.get("checked"))[:10]) or "the next run"
        month = (parse_iso(_date_str(verified)) or self.now).strftime("%b %Y")
        card_val = tool.get("card_required")
        answer = {
            "verified": f"Yes. {name} has a free plan: {sentence(tool['free_tier'])}",
            "review": f"Possibly not anymore. Our latest check could not find {name}'s free plan and it is under review. Last listed free plan: {sentence(tool['free_tier'])}",
            "dead": f"Unknown. {name}'s website was unreachable in recent checks. Last listed free plan: {sentence(tool['free_tier'])}",
        }.get(state, f"Yes, {name} lists a free plan: {sentence(tool['free_tier'])}")
        card_long = {True: "Yes, a credit card is required to sign up.", False: "No credit card is needed.",
                     None: "The pricing page does not say."}[card_val]
        verdict = {"verified": "Yes.", "review": "Maybe not.", "dead": "Unknown."}.get(state, "Yes.")
        pricing_host = tool["pricing_url"].split("//", 1)[-1].rstrip("/")
        history = [c for c in self.changes if c.get("slug") == tool["slug"]][::-1]
        block, next_price = self._free_block(tool["slug"])
        main_part, _, caveat = tool["free_tier"].partition(";")
        if block:
            limits = "".join(f'<li>{e(ln)}</li>' for ln in block)
            limits_note = f'Lines as they appear on {e(pricing_host.split("/")[0])}, read {e(checked)}.'
        else:
            parts = [x.strip(" .") for x in re.split(r",\s*(?:and\s+)?|\s+and\s+(?=\S*\d)", main_part) if x.strip(" .")]
            limits = "".join(f'<li>{e(x[:1].upper() + x[1:])}</li>' for x in parts)
            limits_note = "From our listing of the free plan."
        checks_list = (st.get("flag") or {}).get("checks") or []
        evidence = (checks_list[-1].get("evidence") if checks_list else None) or (st.get("audit") or {}).get("evidence")
        if evidence and self._NOISE.search(evidence):
            evidence = None
        facts = [("Price", "$0 / month"), ("Credit card", self.card_text(tool).replace("No card", "Not needed")),
                 ("Status", self.status_tag(tool, long=True)), ("Last checked", f'<span class="mono">{e(stamp(st.get("checked")))}</span>'),
                 ("Category", f'<a href="{self.href("/category/" + cat["slug"] + "/")}">{e(cat["name"])}</a>')]
        if next_price:
            facts.insert(1, ("Next plan up", f"{e(next_price)} / month"))
        fact_html = "".join(f"<div><dt>{k}</dt><dd>{v if k in ('Status', 'Last checked', 'Category') else e(v)}</dd></div>" for k, v in facts)
        acts = (f'<a class="btn btn-inv" href="{e(tool["url"])}" rel="nofollow noopener">Visit {e(domain(tool["url"]))} {icon("up-right", 15)}</a>'
                f'<a class="btn btn-ghost-inv" href="{e(tool["pricing_url"])}" rel="nofollow noopener">Pricing page {icon("up-right", 15)}</a>'
                f'<button class="btn btn-ghost-inv" type="button" data-stack-toggle data-slug="{e(tool["slug"])}" data-name="{e(name)}" '
                f'data-cat-name="{e(cat["name"])}" data-free="{e(tool["free_tier"])}" data-url="{e(tool["url"])}" '
                f'data-card="{"yes" if card_val is True else "no" if card_val is False else "unknown"}">{icon("plus", 15)}Add to $0 stack</button>')
        caveat_html = f'<p class="watch"><b>Watch for:</b> {e(sentence(caveat.strip(" .").capitalize()))}</p>' if caveat.strip() else ""
        answer_band = (f'<div class="ans ans-{state}"><div class="ans-l"><p class="ans-v">{e(verdict)}</p>'
                       f'<p class="ans-plan">{e(sentence(main_part if caveat.strip() else tool["free_tier"]))}</p>{caveat_html}<div class="acts">{acts}</div></div>'
                       f'<dl class="ans-facts">{fact_html}</dl></div>')
        crumbs = [("/", "Home"), (f"/category/{cat['slug']}/", cat["name"]), (f"/tool/{tool['slug']}/", name)]
        hero = (self.phead(crumbs, ["Free plan", f"Checked {checked}", domain(tool["url"])], f"Is {e(name)} free?",
                           e(tool["description"]), aside=self.tool_thumb(tool, big=True), cls="ph-tool ph-post")
                + self.band(answer_band, "band-ans"))
        alts = [t for t in cat["tools"] if t["slug"] != tool["slug"]]
        alt_pick = sorted(alts, key=lambda t: (self.state(t) != "verified", t.get("card_required") is not False))[:3]
        vs = [c for c in self.compares if tool["slug"] in (c["a"], c["b"])]
        guides_ref = [p for p in self.posts if f"/tool/{tool['slug']}/" in p["body"]][:4]
        secs = [f'<section class="sec sec-tight"><div class="wrap two">'
                f'<div><h2 class="h2">What you get for $0</h2><ul class="limits">{limits}</ul><p class="note mono">{limits_note}</p></div>'
                + (f'<div><h2 class="h2">From the pricing page</h2><blockquote class="quote big"><p>“{e(evidence)}”</p>'
                   f'<cite class="mono"><a href="{e(tool["pricing_url"])}" rel="nofollow noopener">{e(pricing_host)}</a> · read {e(checked)}</cite></blockquote></div>'
                   if evidence else
                   f'<div><h2 class="h2">How this is checked</h2><p class="body">We re-read {e(pricing_host)} {self.checks_per_day} times a day '
                   f'and compare it with this listing. {"The free plan was last confirmed " + e(checked) + "." if state == "verified" else "A full check of the free plan is queued; until then this listing comes from the pricing page as written."}</p>'
                   f'<p class="note"><a href="{self.href("/about/")}">How verification works {icon("arrow", 14)}</a></p></div>')
                + '</div></section>']
        if alt_pick:
            secs.append(f'<section class="sec"><div class="wrap"><div class="sec-head"><h2 class="h2">Free alternatives to {e(name)}</h2>'
                        f'<a class="more" href="{self.href("/alternatives/" + tool["slug"] + "/")}">All {len(alts)} alternatives {icon("arrow", 15)}</a></div>'
                        f'<div class="scenes scenes-3">{"".join(self.tool_card(t) for t in alt_pick)}</div></div></section>')
        secs.append(f'<section class="sec"><div class="wrap"><div class="sec-head"><h2 class="h2">How {e(name)} compares in {e(cat["name"])}</h2>'
                    f'<a class="more" href="{self.href("/category/" + cat["slug"] + "/")}">All {len(cat["tools"])} {icon("arrow", 15)}</a></div>'
                    f'{self.rows(cat["tools"][:8] if tool in cat["tools"][:8] else cat["tools"][:7] + [tool], me=tool["slug"])}</div></section>')
        if history:
            secs.append(f'<section class="sec"><div class="wrap narrow"><h2 class="h2">Change history</h2>{self.change_list(history)}</div></section>')
        rel = ([(f"/compare/{c['slug']}/", f"{self.by_slug[c['a']]['name']} vs {self.by_slug[c['b']]['name']}: free plans compared", "Comparison") for c in vs]
               + [(f"/blog/{p['slug']}/", p["title"], "Guide") for p in guides_ref])
        if rel:
            secs.append(f'<section class="sec"><div class="wrap narrow"><h2 class="h2">Read next</h2>{self.link_list(rel)}</div></section>')
        faq_items = [(f"Is {name} free?", answer), (f"Does {name} need a credit card for the free plan?", card_long),
                     (f"What are the limits of the {name} free plan?", sentence(tool["free_tier"]))]
        if alt_pick:
            faq_items.append((f"What is a free alternative to {name}?",
                              f"{alt_pick[0]['name']}: {sentence(first_clause(alt_pick[0]['free_tier']))} "
                              f"Also see {', '.join(t['name'] for t in alt_pick[1:3])}." if len(alt_pick) > 1 else
                              f"{alt_pick[0]['name']}: {sentence(first_clause(alt_pick[0]['free_tier']))}"))
        faq_items.append(("How do you know this is current?",
                          f"We re-read {pricing_host} {self.checks_per_day} times a day and compare it with this listing. "
                          "When the free plan changes, the change and the quoted line appear in the change history."))
        faq_html, faq_ld = self.faq(faq_items)
        title = (fit(f"Is {name} Still Free? Free Plan Status ({month})", f"Is {name} Still Free? ({self.year})", f"Is {name} Free?")
                 if state in ("review", "dead") else
                 fit(f"{name} Free Tier: Limits & Pricing ({month})", f"{name} Free Tier Limits ({self.year})",
                     f"{name} Free Tier ({self.year})", f"{name} Free Tier"))
        card_bit = {True: "Card required.", False: "No card needed.", None: ""}[card_val]
        if state == "verified":
            desc = describe(f"Yes, {name} is free:", tool["free_tier"], f"{card_bit} Verified {checked}.".strip())
        elif state == "review":
            desc = describe(f"{name}'s free plan may have changed. Last listed:", tool["free_tier"], f"Under review since {checked}.")
        elif state == "dead":
            desc = describe(f"{name}'s site was unreachable in recent checks. Last listed free plan:", tool["free_tier"], "")
        else:
            desc = describe(f"{name} lists a free plan:", tool["free_tier"], f"{card_bit} Link checked {checked}.".strip())
        self.write(f"/tool/{tool['slug']}/", "".join(secs) + faq_html, hero=hero, group="tools", crumbs=crumbs,
                   title=title, description=desc,
                   share={"kicker": f"{cat['name']} · checked {checked}", "title": f"Is {name} free?",
                          "answer": f"{verdict} {first_clause(tool['free_tier'])}",
                          "tone": {"verified": "ok", "review": "warn", "dead": "warn"}.get(state, "ok"),
                          "footer": self.card_text(tool).lower()},
                   lastmod=_date_str(verified or st.get("checked"))[:10] or None,
                   jsonld=[faq_ld, {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": name,
                                    "url": tool["url"], "applicationCategory": "DeveloperApplication", "operatingSystem": "Web",
                                    "description": tool["description"],
                                    "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD", "description": tool["free_tier"]}}])

    # --- alternatives -------------------------------------------------------------------------
    def alternatives(self, cat: dict, tool: dict) -> None:
        name = tool["name"]
        alts = [t for t in cat["tools"] if t["slug"] != tool["slug"]]
        if len(alts) < 3:
            return
        ranked = sorted(alts, key=lambda t: (self.state(t) != "verified", t.get("card_required") is not False))
        no_card = [t for t in alts if t.get("card_required") is False]
        best = ranked[0]
        _, _, noun = CAT_SEO.get(cat["slug"], ("", "", cat["name"].lower()))
        path = f"/alternatives/{tool['slug']}/"
        crumbs = [("/", "Home"), (f"/category/{cat['slug']}/", cat["name"]), (f"/tool/{tool['slug']}/", name), (path, "Alternatives")]
        hero = self.phead(crumbs, ["Alternatives", f"{len(alts)} free options", f"Checked {_short(_date_str(self.stats['last_run'])[:10])}"],
                          f"Free {e(name)} alternatives",
                          f"{len(alts)} other {e(noun)} with a permanent free plan, compared with what {e(name)} gives you for $0.",
                          cls="ph-post ph-cat",
                          aside=(self.thumb(sorted(ranked, key=lambda t: t["slug"] not in SIMPLE)[:4], self.cover_for("alt-" + tool["slug"]), f"{len(alts)} alternatives", big=True)
                                 + f'<a class="pick" href="{self.tool_href(tool)}"><span class="kicker mono">{e(name)} today</span>'
                                 f'<span class="pick-name">{self.logo(tool)}<b>{e(name)}</b></span>'
                                 f'<span class="pick-free">{e(first_clause(tool["free_tier"]))}</span>'
                                 f'<span class="pick-foot">{self.pill_card(tool)}{self.status_tag(tool)}</span></a>'))
        vs = [c for c in self.compares if tool["slug"] in (c["a"], c["b"])]
        vs_html = (f'<section class="sec"><div class="wrap narrow"><h2 class="h2">Head-to-head</h2>'
                   + self.link_list([(f"/compare/{c['slug']}/", f"{self.by_slug[c['a']]['name']} vs {self.by_slug[c['b']]['name']}", "Comparison") for c in vs])
                   + "</div></section>") if vs else ""
        faq_items = [(f"What is the best free alternative to {name}?",
                      f"{best['name']}: {sentence(best['free_tier'])} {'No credit card needed.' if best.get('card_required') is False else ''}".strip()),
                     (f"Is there a free {name} alternative without a credit card?",
                      (f"Yes: {', '.join(t['name'] for t in no_card[:6])}." if no_card else "Every alternative listed asks for a card or does not say.")),
                     (f"Is {name} itself free?", f"{name} has a free plan: {sentence(tool['free_tier'])}")]
        faq_html, faq_ld = self.faq(faq_items)
        body = (f'<section class="sec sec-tight"><div class="wrap"><div class="sec-head"><h2 class="h2">{len(alts)} free alternatives, best first</h2></div>'
                f'{self.rows(ranked)}</div></section>{vs_html}{faq_html}')
        self.write(path, body, hero=hero, crumbs=crumbs, group="alternatives",
                   title=fit(f"{len(alts)} Free {name} Alternatives ({self.year})", f"Free {name} Alternatives ({self.year})",
                             f"Free {name} Alternatives"),
                   description=describe(f"{len(alts)} free alternatives to {name}:", ", ".join(t["name"] for t in ranked[:5]),
                                        f"{len(no_card)} need no card. Limits checked daily."),
                   share={"kicker": f"{cat['name']} · alternatives", "title": f"Free {name} alternatives",
                          "answer": f"Best pick: {best['name']}. {len(no_card)} of {len(alts)} need no credit card."},
                   lastmod=_date_str(self.stats["last_run"])[:10] or None,
                   jsonld=[faq_ld, {"@context": "https://schema.org", "@type": "ItemList", "name": f"Free {name} alternatives",
                                    "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": t["name"],
                                                         "url": self.abs(f"/tool/{t['slug']}/")} for i, t in enumerate(ranked)]}])

    # --- topics and no-card hub ---------------------------------------------------------------
    def topic_pages(self) -> None:
        for tp in self.topics:
            tools = tp["tools"]
            path = f"/free/{tp['slug']}/"
            no_card = [t for t in tools if t.get("card_required") is False]
            crumbs = [("/", "Home"), ("/tools/", "Directory"), (path, tp["h1"])]
            hero = self.phead(crumbs, ["Topic", f"{len(tools)} tools", f"{len(no_card)} need no card"],
                              f"{e(tp['h1'])} <span class=\"muted-h\">({self.year})</span>", e(tp["lead"]),
                              aside=self.thumb(sorted(tools, key=lambda t: t["slug"] not in SIMPLE)[:4], self.cover_for(tp["slug"]), f"{len(tools)} tools"),
                              cls="ph-post")
            others = [t for t in self.topics if t is not tp][:6]
            body = (f'<section class="sec sec-tight"><div class="wrap">{self.rows(tools)}</div></section>'
                    f'<section class="sec"><div class="wrap"><h2 class="h2">More topics</h2><div class="scenes scenes-3">'
                    + "".join(self.post_card(f"/free/{t['slug']}/", "Topic", t["h1"], t["lead"], f"{len(t['tools'])} tools", "topic",
                                             sorted(t["tools"], key=lambda x: x["slug"] not in SIMPLE)[:4], self.cover_for(t["slug"])) for t in others)
                    + "</div></div></section>")
            self.write(path, body, hero=hero, crumbs=crumbs, group="topics",
                       title=fit(f"{len(tools)} {tp['kw']} ({self.year})", f"{tp['kw']} ({self.year})", tp["kw"]),
                       description=describe(f"{len(tools)} {tp['h1'].lower()} options:", ", ".join(t["name"] for t in tools[:5]),
                                            f"{len(no_card)} need no card. Checked daily."),
                       share={"kicker": f"Topic · {len(tools)} tools", "title": tp["h1"], "answer": tp["lead"]},
                       lastmod=_date_str(self.stats["last_run"])[:10] or None,
                       jsonld=[{"@context": "https://schema.org", "@type": "ItemList", "name": tp["h1"], "itemListElement": [
                           {"@type": "ListItem", "position": i + 1, "name": t["name"], "url": self.abs(f"/tool/{t['slug']}/")}
                           for i, t in enumerate(tools)]}])

    def no_card_page(self) -> None:
        tools = [t for t in self.tools if t.get("card_required") is False]
        path = "/no-credit-card/"
        crumbs = [("/", "Home"), ("/tools/", "Directory"), (path, "No credit card")]
        groups = "".join(f'<section class="group" id="{c["slug"]}"><div class="group-head"><h2 class="h3">{cat_icon(c["slug"])}{e(c["name"])} '
                         f'<small class="mono">{len(ts)}</small></h2></div>{self.rows(ts)}</section>'
                         for c in self.categories if (ts := [t for t in c["tools"] if t.get("card_required") is False]))
        hero = self.phead(crumbs, ["No credit card", f"{len(tools)} of {self.stats['tools']} tools"],
                          "Free developer tools that need no credit card",
                          "Sign up with an email address and nothing else. When you hit the limit, these plans stop or pause instead of billing you.",
                          aside=self.thumb(sorted(tools, key=lambda t: t["slug"] not in SIMPLE)[:4], "cv-emerald", "No card"), cls="ph-post")
        self.write(path, f'<section class="sec sec-tight"><div class="wrap">{groups}</div></section>', hero=hero, crumbs=crumbs, group="topics",
                   title=fit(f"{len(tools)} Free Dev Tools With No Credit Card ({self.year})", f"Free Dev Tools With No Credit Card ({self.year})"),
                   description=describe(f"{len(tools)} free developer tools you can sign up for without a credit card:",
                                        "hosting, databases, auth, email and AI APIs", "Hard limits, no surprise bills."),
                   share={"kicker": "No credit card", "title": f"{len(tools)} free dev tools, no card needed",
                          "answer": "Hosting, databases, auth, email and AI APIs. Hard limits, no surprise bills."},
                   lastmod=_date_str(self.stats["last_run"])[:10] or None)

    # --- comparisons --------------------------------------------------------------------------
    def compare_pages(self) -> None:
        for c in self.compares:
            a, b = self.by_slug[c["a"]], self.by_slug[c["b"]]
            path = f"/compare/{c['slug']}/"
            rows = [("Free plan", e(a["free_tier"]), e(b["free_tier"])),
                    ("Credit card", e(self.card_text(a)), e(self.card_text(b))),
                    ("Status", self.status_tag(a, long=True), self.status_tag(b, long=True)),
                    ("Last checked", e(stamp(self.st(a).get("checked"))), e(stamp(self.st(b).get("checked")))),
                    ("Pricing page", f'<a href="{e(a["pricing_url"])}" rel="nofollow noopener">{e(domain(a["pricing_url"]))}</a>',
                     f'<a href="{e(b["pricing_url"])}" rel="nofollow noopener">{e(domain(b["pricing_url"]))}</a>')]
            head = "".join(f'<th scope="col"><a class="vs-name" href="{self.tool_href(t)}">{self.logo(t)}{e(t["name"])}</a></th>' for t in (a, b))
            table = ('<div class="table-wrap"><table class="vs"><thead><tr><th scope="col"><span class="sr">Item</span></th>' + head + "</tr></thead><tbody>"
                     + "".join(f'<tr><th scope="row">{k}</th><td>{va}</td><td>{vb}</td></tr>' for k, va, vb in rows) + "</tbody></table></div>")
            cat = self.cat_by_slug.get(c["category"])
            crumbs = [("/", "Home"), ("/compare/", "Compare"), (path, f"{a['name']} vs {b['name']}")]
            vs_cards = ('<div class="vs-cards">' + '<span class="vs-x mono" aria-hidden="true">vs</span>'.join(
                f'<a class="vs-card" href="{self.tool_href(t)}">{self.logo(t, "lg")}<b>{e(t["name"])}</b>'
                f'<span>{e(first_clause(t["free_tier"]))}</span><span class="pick-foot">{self.pill_card(t)}{self.status_tag(t)}</span></a>'
                for t in (a, b)) + "</div>")
            hero = self.phead(crumbs, ["Comparison", _short(c["date"]), f"{self.read_time(c['body'])} min read"],
                              f"{e(a['name'])} vs {e(b['name'])}: free plans compared",
                              e(c["description"] or "Free plans compared against both official pricing pages."), vs_cards)
            more = [o for o in self.compares if o is not c and ({o["a"], o["b"]} & {c["a"], c["b"]} or o["category"] == c["category"])][:6]
            more_html = self.link_list([(f"/compare/{o['slug']}/", f"{self.by_slug[o['a']]['name']} vs {self.by_slug[o['b']]['name']}", "Comparison") for o in more]
                                       + [(f"/alternatives/{t['slug']}/", f"Free {t['name']} alternatives", "Alternatives") for t in (a, b)]
                                       + ([(f"/category/{cat['slug']}/", CAT_SEO.get(cat['slug'], (cat['name'],))[1], "Category")] if cat else []))
            faq_items = [(f"Is {t['name']} free?", f"Yes. {t['name']} has a free plan: {sentence(t['free_tier'])}") for t in (a, b)]
            faq_items.append((f"Which needs a credit card, {a['name']} or {b['name']}?",
                              f"{a['name']}: {self.card_text(a).lower()}. {b['name']}: {self.card_text(b).lower()}."))
            faq_html, faq_ld = self.faq(faq_items)
            body = (f'<section class="sec sec-tight"><div class="wrap"><h2 class="h2">At a glance</h2>{table}</div></section>'
                    f'<section class="sec">{self.article(self._content_html(c["body"]))}</section>'
                    f'<section class="sec"><div class="wrap narrow"><h2 class="h2">Related</h2>{more_html}</div></section>{faq_html}')
            self.write(path, body, hero=hero, crumbs=crumbs, group="compare",
                       title=fit(f"{a['name']} vs {b['name']} Free Tier ({self.year}): Limits Compared",
                                 f"{a['name']} vs {b['name']} Free Tier ({self.year})", f"{a['name']} vs {b['name']} Free Tier",
                                 f"{a['name']} vs {b['name']}"),
                       description=describe(f"{a['name']} vs {b['name']} free tier:",
                                            f"{first_clause(a['free_tier'])} vs {first_clause(b['free_tier'])}",
                                            f"Checked {_short(c['date'])}."),
                       share={"kicker": f"Comparison · {_short(c['date'])}", "title": f"{a['name']} vs {b['name']}",
                              "answer": f"{a['name']}: {self.card_text(a).lower()}. {b['name']}: {self.card_text(b).lower()}."},
                       lastmod=c["date"] or None,
                       jsonld=[faq_ld, {"@context": "https://schema.org", "@type": "Article", "headline": f"{a['name']} vs {b['name']}: free plans compared",
                                        "datePublished": c["date"], "dateModified": c["date"], "author": self.person(),
                                        "mainEntityOfPage": self.abs(path)}])

        qc_cats = [c for c in self.categories if len(c["tools"]) >= 2]
        qc_data = {"cats": [{"slug": c["slug"], "name": c["name"], "tools": [
            {"slug": t["slug"], "name": t["name"], "free": t["free_tier"], "domain": domain(t["url"]),
             "card": "yes" if t.get("card_required") is True else "no" if t.get("card_required") is False else "unknown",
             "state": self.state(t)} for t in c["tools"]]} for c in qc_cats],
            "pairs": {**{f"{c['a']}|{c['b']}": c["slug"] for c in self.compares}, **{f"{c['b']}|{c['a']}": c["slug"] for c in self.compares}}}
        first = qc_cats[0]["tools"] if qc_cats else []
        opts = lambda sel: "".join(f'<option value="{e(t["slug"])}"{" selected" if i == sel else ""}>{e(t["name"])}</option>' for i, t in enumerate(first))  # noqa: E731
        quick = (f'<section class="sec sec-tight" id="quick-compare"><div class="wrap"><div class="qc">'
                 f'<div class="qc-controls"><label><span class="mono">Category</span><select id="qc-cat">'
                 + "".join(f'<option value="{e(c["slug"])}">{e(c["name"])}</option>' for c in qc_cats)
                 + f'</select></label><label><span class="mono">Tool A</span><select id="qc-a">{opts(0)}</select></label>'
                 f'<label><span class="mono">Tool B</span><select id="qc-b">{opts(1)}</select></label></div>'
                 f'<div class="qc-result" id="qc-result" aria-live="polite"></div>'
                 f'<a class="more" id="qc-essay" href="#" hidden>Read the full comparison {icon("arrow", 15)}</a></div>'
                 f'<script id="qc-data" type="application/json">{json.dumps(qc_data, ensure_ascii=False).replace("</", "<\\/")}</script></div></section>')
        groups = "".join(self.post_card(f"/compare/{c['slug']}/", self.cat_names.get(c["category"], "Comparison"),
                                        f"{self.by_slug[c['a']]['name']} vs {self.by_slug[c['b']]['name']}", c["description"], _short(c["date"]),
                                        "compare", [self.by_slug[c["a"]], self.by_slug[c["b"]]], self.cover_for(c["slug"]), vs=True)
                         for cat in self.categories for c in self.compares if c["category"] == cat["slug"])
        hero = self.phead([("/", "Home"), ("/compare/", "Compare")], ["Compare", f"{len(self.compares)} written comparisons"],
                          "Free plans, side by side",
                          "Pick two tools in any category for an instant table, or read a written head-to-head.")
        self.write("/compare/", quick + f'<section class="sec"><div class="wrap"><h2 class="h2">Written comparisons</h2><div class="scenes scenes-3 posts-grid">{groups}</div></div></section>',
                   hero=hero, crumbs=[("/", "Home"), ("/compare/", "Compare")], group="compare",
                   title=fit("Free Tier Comparisons: Developer Tools Side by Side"),
                   description=describe("Compare any two developer tools' free plans side by side:", "limits, credit card rules and status",
                                        f"{len(self.compares)} written head-to-heads."),
                   share={"kicker": "Compare", "title": "Free plans, side by side", "answer": "Limits, credit card rules and status for any two tools."},
                   lastmod=self.compares[0]["date"] if self.compares else None)

    # --- changes ------------------------------------------------------------------------------
    def changes_page(self) -> None:
        shown = [c for c in self.changes if c["type"] in EVENT_LABELS]
        months: OrderedDict[str, list] = OrderedDict()
        for ev in sorted(shown, key=lambda x: x.get("time", ""), reverse=True):
            months.setdefault(_date_str(ev.get("date"))[:7], []).append(ev)
        month_links = self.link_list([(f"/changes/{m}/", datetime.strptime(m, "%Y-%m").strftime("Free tier changes, %B %Y"), f"{len(evs)} changes")
                                      for m, evs in months.items() if re.match(r"^\d{4}-\d{2}$", m)])
        last = _short(_date_str(shown[-1].get("date"))) if shown else "none yet"
        hero = self.phead([("/", "Home"), ("/changes/", "Changelog")], ["Changelog", f"{len(shown)} changes", f"Latest {last}"],
                          "What changed in free plans",
                          f"Every change spotted on an official pricing page, newest first. Pages are read {self.checks_per_day} times a day.",
                          f'<p class="facts mono"><a href="{self.href("/feed.xml")}">{icon("rss", 14)} Subscribe by RSS</a></p>')
        body = (f'<section class="sec sec-tight"><div class="wrap split"><div>{self.change_list(self.changes[::-1][:500]) or "<p class=empty>No changes yet.</p>"}</div>'
                f'<aside class="split-side"><h2 class="h3">Monthly reports</h2>{month_links}</aside></div></section>')
        self.write("/changes/", body, hero=hero, crumbs=[("/", "Home"), ("/changes/", "Changelog")], group="changes",
                   title=fit("Free Tier Changelog: Developer Plan Changes, Live"),
                   description=describe(f"{len(shown)} changes to developer free tiers, newest first:", "cuts, upgrades, removals and corrections, each with the quoted line",
                                        f"Latest {last}."),
                   share={"kicker": "Changelog", "title": "What changed in free plans", "answer": f"{len(shown)} changes, each quoted from the pricing page."},
                   lastmod=_date_str(shown[-1].get("date")) if shown else None)
        for m, evs in months.items():
            if not re.match(r"^\d{4}-\d{2}$", m):
                continue
            label = datetime.strptime(m, "%Y-%m").strftime("%B %Y")
            counts = {}
            for ev in evs:
                counts[ev["type"]] = counts.get(ev["type"], 0) + 1
            cut = counts.get("reduced", 0) + counts.get("removed", 0)
            up = counts.get("improved", 0) + counts.get("added", 0)
            path = f"/changes/{m}/"
            crumbs = [("/", "Home"), ("/changes/", "Changelog"), (path, label)]
            summary_line = ", ".join(f"{n} {EVENT_LABELS[k].lower()}" for k, n in sorted(counts.items(), key=lambda x: -x[1]))
            hero = self.phead(crumbs, ["Monthly report", f"{len(evs)} changes"], f"Free tier changes, {e(label)}",
                              e(f"{len(evs)} changes to developer free plans in {label}: {summary_line}."))
            self.write(path, f'<section class="sec sec-tight"><div class="wrap narrow">{self.change_list(evs)}</div></section>',
                       hero=hero, crumbs=crumbs, group="changes",
                       title=fit(f"Free Tier Changes, {label}: {cut} Cuts, {up} Upgrades", f"Free Tier Changes, {label}"),
                       description=describe(f"Every developer free tier change in {label}:", summary_line, "Quoted from each pricing page."),
                       share={"kicker": "Monthly report", "title": f"Free tier changes, {label}", "answer": f"{len(evs)} changes: {summary_line}."},
                       lastmod=max(_date_str(x.get("date")) for x in evs) or None)

    # --- graveyard ----------------------------------------------------------------------------
    def _grave_alts(self, g: dict) -> list[dict]:
        return [t for a in g.get("alternatives") or [] if (t := self.by_name.get(a.lower()))]

    def graveyard_page(self) -> None:
        rows = []
        for g in self.graveyard:
            d_str = _date_str(g.get("date"))
            alts = ", ".join(a for a in (g.get("alternatives") or [])[:4])
            rows.append((f"/graveyard/{g['slug']}/", g["name"], f"Ended {_short(d_str) or d_str}"))
        hero = self.phead([("/", "Home"), ("/graveyard/", "Graveyard")], ["Graveyard", f"{len(self.graveyard)} plans ended"],
                          "The Free Tier Graveyard",
                          "Free plans that were removed, cut or shut down, with the date, the official notice and what to use instead.")
        cards = "".join(
            self.post_card(f"/graveyard/{g['slug']}/", f"Ended {_short(_date_str(g.get('date')))}", g["name"], g["what_happened"],
                           "Use instead: " + ", ".join((g.get("alternatives") or [])[:3]), "grave",
                           sorted(self._grave_alts(g), key=lambda t: t["slug"] not in SIMPLE)[:4], ("cv-dark", "cv-plum", "cv-emerald")[i % 3])
            for i, g in enumerate(self.graveyard))
        _old_cards = "".join(
            f'<a class="grave-card" href="{self.href("/graveyard/" + g["slug"] + "/")}"><span class="kicker mono">{e(self.cat_names.get(g.get("category"), ""))} · {e(_short(_date_str(g.get("date"))))}</span>'
            f'<b>{e(g["name"])}</b><span>{e(g["what_happened"])}</span><span class="go">Use instead: {e(", ".join((g.get("alternatives") or [])[:3]))} {icon("arrow", 15)}</span></a>'
            for g in self.graveyard)
        body = (f'<section class="sec sec-tight"><div class="wrap">{self.timeline()}<div class="scenes scenes-3 posts-grid">{cards}</div></div></section>')
        self.write("/graveyard/", body, hero=hero, crumbs=[("/", "Home"), ("/graveyard/", "Graveyard")], group="graveyard",
                   title=fit("Free Tier Graveyard: Every Developer Free Plan That Ended", "Free Tier Graveyard: Ended Developer Free Plans"),
                   description=describe(f"{len(self.graveyard)} developer free tiers that were removed or shut down:",
                                        ", ".join(g["name"] for g in self.graveyard[:4]), "With dates and free alternatives."),
                   share={"kicker": "Graveyard", "title": "The Free Tier Graveyard", "tone": "warn",
                          "answer": f"{len(self.graveyard)} free plans that ended, with free alternatives."},
                   lastmod=_date_str(self.graveyard[0].get("date")) if self.graveyard else None)
        for g in self.graveyard:
            d_str = _date_str(g.get("date"))
            path = f"/graveyard/{g['slug']}/"
            alts = self._grave_alts(g)
            named = g.get("alternatives") or []
            crumbs = [("/", "Home"), ("/graveyard/", "Graveyard"), (path, g["name"])]
            src = (f'<p class="facts mono"><a href="{e(g["source"])}" rel="nofollow noopener">Official notice {icon("up-right", 14)}</a></p>'
                   if g.get("source") else "")
            hero = self.phead(crumbs, ["Ended", _short(d_str) or d_str, self.cat_names.get(g.get("category"), "")],
                              f"{e(g['name'])}: free tier ended", e(g["what_happened"]), src,
                              aside=self.thumb(sorted(alts, key=lambda t: t["slug"] not in SIMPLE)[:4], "cv-dark", "Use instead") if alts else "",
                              cls="ph-grave ph-post")
            unlisted = [a for a in named if a.lower() not in self.by_name]
            body = (f'<section class="sec sec-tight"><div class="wrap"><div class="sec-head"><h2 class="h2">What to use instead</h2></div>'
                    + (self.rows(alts) if alts else "")
                    + (f'<p class="note">Also suggested: {e(", ".join(unlisted))}.</p>' if unlisted else "")
                    + "</div></section>")
            cat = self.cat_by_slug.get(g.get("category"))
            if cat:
                body += (f'<section class="sec"><div class="wrap narrow"><h2 class="h2">Every free option in {e(cat["name"])}</h2>'
                         + self.link_list([(f"/category/{cat['slug']}/", CAT_SEO.get(cat['slug'], (cat['name'],))[1], f"{len(cat['tools'])} tools"),
                                           ("/graveyard/", "All ended free plans", f"{len(self.graveyard)} entries")]) + "</div></section>")
            faq_items = [(f"Does {g['name']} still have a free tier?", f"No. {g['what_happened']} This happened on {_short(d_str) or d_str}."),
                         (f"What is the best free alternative to {g['name']}?",
                          (f"{alts[0]['name']}: {sentence(alts[0]['free_tier'])}" if alts else
                           (f"{', '.join(named[:3])}." if named else "See the category list for current free plans.")))]
            faq_html, faq_ld = self.faq(faq_items)
            self.write(path, body + faq_html, hero=hero, crumbs=crumbs, group="graveyard",
                       title=fit(f"{g['name']} Free Tier Ended: Free Alternatives", f"{g['name']} Free Tier Ended", g["name"]),
                       description=describe(f"{g['name']} ended its free plan on {_short(d_str) or d_str}.",
                                            g["what_happened"], f"Free alternatives: {', '.join(named[:3])}." if named else ""),
                       share={"kicker": f"Graveyard · {_short(d_str)}", "title": f"{g['name']}: free tier ended", "tone": "warn",
                              "answer": f"Use instead: {', '.join(named[:3])}" if named else g["what_happened"]},
                       lastmod=d_str or None, jsonld=[faq_ld])

    # --- guides (blog) ------------------------------------------------------------------------
    COVERS = ("cv-dark", "cv-cobalt", "cv-warm", "cv-plum", "cv-emerald")

    def cover_for(self, key: str) -> str:
        return self.COVERS[sum(map(ord, key)) % len(self.COVERS)]

    def mentions(self, text: str, limit: int = 4) -> list[dict]:
        """Tools a piece of writing is about: linked tools first, then names in the text; known brand marks first."""
        found: list[dict] = []
        for sl in re.findall(r"/tool/([a-z0-9-]+)/", text):
            t = self.by_slug.get(sl)
            if t and t not in found:
                found.append(t)
        if len(found) < limit:
            low = text.lower()
            hits = sorted(((low.find(t["name"].lower()), t) for t in self.tools if len(t["name"]) > 3
                           and re.search(r"\b" + re.escape(t["name"].lower()) + r"\b", low)), key=lambda x: x[0])
            found += [t for _, t in hits if t not in found]
        known = [t for t in found if t["slug"] in SIMPLE]
        return (known + [t for t in found if t not in known])[:limit]

    def thumb(self, tools: list[dict], cover: str, label: str, vs: bool = False, big: bool = False) -> str:
        if vs and len(tools) == 2:
            inner = f'<span class="sc-in sc-vs"><span class="sc-tile">{self.brand(tools[0])}</span><i>vs</i><span class="sc-tile">{self.brand(tools[1])}</span></span>'
        else:
            inner = '<span class="sc-in th-stack">' + "".join(
                f'<span class="sc-tile th-t th-{i}">{self.brand(t)}</span>' for i, t in enumerate(tools[:4])) + "</span>"
        return (f'<span class="sc-media {"" if big else "sc-short "}{cover}" aria-hidden="true">{inner}'
                f'<span class="th-label mono">{e(label)}</span></span>')

    def tool_thumb(self, t: dict, big: bool = False) -> str:
        num, lbl = metric(t["free_tier"])
        pill = f"{num} {lbl} · $0" if num != "$0" else f"Free plan · {self.card_text(t)}"
        return (f'<span class="sc-media {"" if big else "sc-short "}{self.cover_for(t["slug"])}" aria-hidden="true">'
                f'<span class="sc-in"><span class="sc-tile">{self.brand(t)}</span>'
                f'<span class="sc-pill mono"><i class="dot-ok"></i>{e(pill)}</span></span></span>')

    def tool_card(self, t: dict) -> str:
        return (f'<a class="sc" href="{self.tool_href(t)}">{self.tool_thumb(t)}'
                f'<span class="sc-body"><small class="mono">{e(self.cat_names.get(t["category"], ""))} · {e(self.card_text(t))}</small>'
                f'<b>{e(t["name"])}</b><span>{e(clip(first_clause(t["free_tier"]), 120))}</span></span></a>')

    def post_card(self, href: str, kind: str, title: str, dek: str, meta: str, filt: str, tools: list[dict],
                  cover: str, vs: bool = False, wide: bool = False) -> str:
        return (f'<a class="sc{" sc-wide" if wide else ""}" href="{self.href(href)}" data-blog-kind="{filt}">'
                f'{self.thumb(tools, cover, kind, vs, big=wide)}'
                f'<span class="sc-body"><small class="mono">{e(kind)} · {e(meta)}</small><b>{e(title)}</b><span>{e(clip(dek, 150))}</span></span></a>')

    def blog(self) -> None:
        def pkind(p: dict) -> str:
            return "weekly" if p["kind"] in ("weekly", "report") else "deep-dive" if p["kind"] == "deep-dive" else "guides"

        posts = "".join(self.post_card(f"/blog/{p['slug']}/", POST_KINDS.get(p["kind"], "Guide"), p["title"],
                                       p["description"] or _two_sentences(p["body"]), f"{_short(p['date'])} · {self.read_time(p['body'])} min",
                                       pkind(p), self.mentions(p["title"] + " " + p["body"]), self.cover_for(p["slug"]), wide=(i == 0))
                        for i, p in enumerate(self.posts))
        cmps = "".join(self.post_card(f"/compare/{c['slug']}/", "Comparison", f"{self.by_slug[c['a']]['name']} vs {self.by_slug[c['b']]['name']}",
                                      c["description"], _short(c["date"]), "compare", [self.by_slug[c["a"]], self.by_slug[c["b"]]],
                                      self.cover_for(c["slug"]), vs=True) for c in self.compares)
        cats = "".join(self.post_card(f"/category/{c['slug']}/", "Category guide", CAT_SEO.get(c["slug"], ("", c["name"]))[1],
                                      c["description"], f"{len(c['tools'])} tools", "category",
                                      sorted(c["tools"], key=lambda t: t["slug"] not in SIMPLE)[:4], self.cover_for(c["slug"])) for c in self.categories)
        tabs = ('<div class="tabs" role="group" aria-label="Filter guides">'
                + "".join(f'<button type="button" class="chip{" on" if k == "all" else ""}" data-blog-filter="{k}" aria-pressed="{"true" if k == "all" else "false"}">{n}</button>'
                          for k, n in [("all", "All"), ("guides", "Guides"), ("compare", "Comparisons"), ("category", "Category guides"), ("weekly", "Weekly")])
                + "</div>")
        hero = self.phead([("/", "Home"), ("/blog/", "Guides")], ["Guides", f"{len(self.posts)} posts", f"{len(self.compares)} comparisons"],
                          "Guides to building on free tiers",
                          "Long reads, head-to-head comparisons and category guides, built from the same daily checks as the directory.")
        self.write("/blog/", f'<section class="sec sec-tight" id="posts"><div class="wrap">{tabs}<div class="scenes scenes-3 posts-grid">{posts}{cmps}{cats}</div></div></section>',
                   hero=hero, crumbs=[("/", "Home"), ("/blog/", "Guides")], group="guides",
                   title=fit("Guides: Free Developer Stacks, Limits & Comparisons"),
                   description=describe("Guides to $0 developer stacks, free database and LLM API limits,",
                                        f"{len(self.compares)} comparisons and 18 category guides", "Every number is sourced."),
                   share={"kicker": "Guides", "title": "Guides to building on free tiers", "answer": "Stacks, limits and comparisons, sourced."},
                   lastmod=self.posts[0]["date"] if self.posts else None)
        for p in self.posts:
            path = f"/blog/{p['slug']}/"
            crumbs = [("/", "Home"), ("/blog/", "Guides"), (path, short_title(p["title"], 48))]
            mentioned = []
            for sl in re.findall(r"/tool/([a-z0-9-]+)/", p["body"]):
                if sl in self.by_slug and self.by_slug[sl] not in mentioned:
                    mentioned.append(self.by_slug[sl])
            tags = "".join(f'<span class="tag">{e(t)}</span>' for t in p.get("tags") or [])
            hero = self.phead(crumbs, [POST_KINDS.get(p["kind"], "Guide"), _short(p["date"]), f"{self.read_time(p['body'])} min read"],
                              e(p["title"]), e(p["description"] or _two_sentences(p["body"])),
                              f'<p class="byline">By <a href="{self.href("/about/")}" rel="author">{e(self.author["name"])}</a>{tags}</p>',
                              aside=self.thumb(self.mentions(p["title"] + " " + p["body"]), self.cover_for(p["slug"]), POST_KINDS.get(p["kind"], "Guide")),
                              cls="ph-post")
            side = ('<div class="side-tools"><p class="toc-h mono">Tools in this post</p>'
                    + "".join(f'<a href="{self.tool_href(t)}">{self.logo(t, "sm")}{e(t["name"])}</a>' for t in mentioned[:10]) + "</div>") if mentioned else ""
            more = [o for o in self.posts if o["slug"] != p["slug"]][:3]
            more_html = (f'<section class="sec"><div class="wrap"><h2 class="h2">Keep reading</h2><div class="scenes scenes-3">'
                         + "".join(self.post_card(f"/blog/{o['slug']}/", POST_KINDS.get(o["kind"], "Guide"), o["title"],
                                                  o["description"] or _two_sentences(o["body"]), f"{_short(o['date'])} · {self.read_time(o['body'])} min",
                                                  "guides", self.mentions(o["title"] + " " + o["body"]), self.cover_for(o["slug"])) for o in more)
                         + "</div></div></section>") if more else ""
            self.write(path, f'<section class="sec sec-tight">{self.article(self._content_html(p["body"]), side)}</section>{more_html}',
                       hero=hero, crumbs=crumbs, group="guides",
                       title=short_title(p["title"]),
                       description=describe("", p["description"] or plain(p["body"]), ""),
                       share={"kicker": f"{POST_KINDS.get(p['kind'], 'Guide')} · {_short(p['date'])}", "title": p["title"]},
                       lastmod=p["date"] or None,
                       jsonld=[{"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
                                "description": p["description"], "datePublished": p["date"], "dateModified": p["date"],
                                "author": self.person(), "publisher": self.person(), "mainEntityOfPage": self.abs(path),
                                "keywords": ", ".join(p.get("tags") or [])}])

    def reads_redirect(self) -> None:
        """/reads/ merged into /blog/ (Guides). Keep the old URL working."""
        target = self.abs("/blog/")
        (OUT / "reads").mkdir(parents=True, exist_ok=True)
        (OUT / "reads" / "index.html").write_text(
            f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Moved to Guides</title>'
            f'<meta name="robots" content="noindex"><link rel="canonical" href="{target}">'
            f'<meta http-equiv="refresh" content="0; url={target}"></head><body><p>This page moved to '
            f'<a href="{target}">Guides</a>.</p></body></html>', encoding="utf-8")

    # --- about and legal ----------------------------------------------------------------------
    def prose_page(self, path: str, crumb: str, kicker: list[str], h1: str, lede: str, md_html: str, title: str, desc: str,
                   jsonld: list | None = None) -> None:
        crumbs = [("/", "Home"), (path, crumb)]
        self.write(path, f'<section class="sec sec-tight">{self.article(md_html)}</section>',
                   hero=self.phead(crumbs, kicker, h1, lede), crumbs=crumbs, group="pages", title=title, description=desc,
                   lastmod=STATIC_UPDATED, jsonld=jsonld,
                   share={"kicker": crumb, "title": re.sub(r"<[^>]+>", "", h1)})

    def contact_links(self) -> str:
        return "".join(f'<li><a href="{e(u)}" rel="me noopener">{e(u.split("//")[1].split("/")[0].removeprefix("www."))}</a></li>'
                       for u in self.author.get("same_as", []))

    def about(self) -> None:
        a, s = self.author, self.stats
        md = f"""<h2>How verification works</h2>
<ol>
<li>Every tool's official pricing page is re-read {self.checks_per_day} times a day. Listings never rely on third-party reviews or old blog posts.</li>
<li>A free plan is marked <strong>verified</strong> only when its key limit can be quoted, word for word, from that page. Today {s['verified']} of {s['tools']} are.</li>
<li>Tools still waiting for that quote say <strong>link checked</strong>: the page loads and lists a free plan, but the exact limit has not been matched yet.</li>
<li>When a plan changes, the listing updates and the change goes in the <a href="{self.href('/changes/')}">changelog</a> with the quoted line.</li>
<li>A free plan is retired only after two independent checks on different days agree. It then moves to the <a href="{self.href('/graveyard/')}">Graveyard</a>.</li>
<li>A site that is slow or briefly returns an error is never marked dead. Only repeated "not found" responses across separate days count.</li>
</ol>
<h2>What gets listed</h2>
<p>A tool is listed when it has a permanent free plan (not a time-limited trial), serves developers directly, and states its free plan on a public pricing page. The full rules are in the <a href="{self.href('/editorial-policy/')}">editorial policy</a>.</p>
<h2>Where AI is used</h2>
<p>Language models read pricing pages and suggest when a listing no longer matches. A suggestion is applied only when the quoted number is found on the page itself; an answer that cannot be grounded in the page text is thrown away.</p>
<h2>Who runs it</h2>
<p><strong>{e(a['name'])}</strong>. {e(' '.join(a.get('bio', '').split()))}</p>
<ul>{self.contact_links()}</ul>
<h2>Independent</h2>
<p>No sponsored listings, no affiliate links, no sign-up wall. A tool is listed because its free plan is real and useful.</p>"""
        self.prose_page("/about/", "Methodology", ["Methodology", f"Updated {_short(STATIC_UPDATED)}"], "How every free plan here is checked",
                        f"{s['tools']} pricing pages, read {self.checks_per_day} times a day, with every change on the public record.", md,
                        fit("How We Verify Free Tiers: Methodology"),
                        describe("How freedevtools checks free tiers:", f"pricing pages read {self.checks_per_day}× a day, limits quoted word for word, removals confirmed twice",
                                 f"By {a['name']}."),
                        jsonld=[{"@context": "https://schema.org", "@type": "AboutPage", "mainEntity": self.person()}])

    def legal_pages(self) -> None:
        s = self.stats
        self.prose_page("/editorial-policy/", "Editorial policy", ["Editorial policy"], "Editorial policy",
                        "What gets listed, how it is ranked and how mistakes are fixed.", f"""<h2>Listing rules</h2>
<ul><li>The free plan is permanent. Trials, credits that expire and student-only offers are not listed.</li>
<li>The tool serves developers directly: hosting, data, APIs, tooling, monitoring, design or collaboration.</li>
<li>The free plan is described on a public pricing or plans page we can re-read.</li></ul>
<h2>Ranking</h2>
<p>Within a category, tools are ordered by how much a developer can build on the free plan, then by whether a credit card is needed and whether the limit is verified. Nobody can pay for position.</p>
<h2>Money</h2>
<p>There are no sponsored listings and no affiliate links. Outbound links to tools are marked <code>nofollow</code>.</p>
<h2>Corrections</h2>
<p>Pricing pages are re-read {self.checks_per_day} times a day, so most errors fix themselves within hours. If you spot one sooner, <a href="{self.href('/contact/')}">get in touch</a>. Every correction is logged in the <a href="{self.href('/changes/')}">changelog</a>.</p>
<h2>Removals</h2>
<p>A tool leaves the directory when two checks on different days agree its free plan is gone. It then moves to the <a href="{self.href('/graveyard/')}">Graveyard</a> with the date and alternatives.</p>""",
                        fit("Editorial Policy: How Free Tools Are Listed"),
                        describe("How freedevtools lists and ranks free developer tools:", "permanent free plans only, no paid placement, corrections within hours",
                                 f"{s['tools']} tools today."))
        self.prose_page("/privacy/", "Privacy", ["Privacy", f"Updated {_short(STATIC_UPDATED)}"], "Privacy",
                        "This site has no accounts, no ads and no analytics cookies.", f"""<h2>What this site stores</h2>
<ul><li><strong>Theme choice</strong> (light or dark) in your browser's local storage.</li>
<li><strong>Your $0 stack</strong>, if you build one, in local storage. It never leaves your browser.</li></ul>
<p>No cookies are set and no analytics or advertising scripts run.</p>
<h2>Third parties your browser contacts</h2>
<ul><li><strong>Google Fonts</strong> (fonts.googleapis.com, fonts.gstatic.com) serves the typefaces.</li>
<li><strong>Google's favicon service</strong> (www.google.com) serves the small tool logos.</li>
<li><strong>GitHub Pages</strong> hosts the site and may keep standard server logs.</li></ul>
<p>Each of these sees your IP address and browser details as part of serving the file.</p>
<h2>Contact</h2>
<p>Questions about privacy: see the <a href="{self.href('/contact/')}">contact page</a>.</p>""",
                        fit("Privacy Policy | freedevtools"),
                        describe("freedevtools sets no cookies and runs no analytics.", "Your theme and $0 stack stay in your browser's local storage",
                                 f"Updated {_short(STATIC_UPDATED)}."))
        self.prose_page("/terms/", "Terms", ["Terms", f"Updated {_short(STATIC_UPDATED)}"], "Terms of use",
                        "Free plans change. Check the provider's own page before you depend on one.", f"""<h2>Information, not advice</h2>
<p>Listings describe free plans as published on each provider's pricing page at the time of the last check. Providers can change or end a plan at any moment. Always confirm on the provider's own site before building on it.</p>
<h2>No affiliation</h2>
<p>freedevtools is independent and is not affiliated with, endorsed by or sponsored by any company listed. Product names, logos and trademarks belong to their owners and are used only to identify the products.</p>
<h2>Quotes</h2>
<p>Short quotations from pricing pages are shown to document a free plan's limits, with a link to the source.</p>
<h2>No warranty</h2>
<p>The site is provided as it is, without warranty of any kind. We are not liable for decisions made from the information here.</p>
<h2>Changes</h2>
<p>These terms may be updated; the date above shows the latest version.</p>""",
                        fit("Terms of Use | freedevtools"),
                        describe("Terms for using freedevtools:", "listings are informational, providers can change free plans at any time, no affiliation with listed companies",
                                 f"Updated {_short(STATIC_UPDATED)}."))
        self.prose_page("/contact/", "Contact", ["Contact"], "Contact",
                        "Spotted a wrong limit, a dead free plan or a tool that belongs here?", f"""<h2>Reach the maintainer</h2>
<p>freedevtools is run by {e(self.author['name'])}. The fastest way to reach them:</p>
<ul>{self.contact_links()}</ul>
<h2>Reporting a wrong listing</h2>
<p>Include the tool name and the line on its pricing page that shows the correct limit. Pricing pages are also re-read {self.checks_per_day} times a day, so many errors are fixed before a message arrives.</p>""",
                        fit("Contact freedevtools"),
                        describe("Contact the maintainer of freedevtools", "to report a wrong limit, a removed free plan or a tool to add",
                                 f"Listings re-checked {self.checks_per_day}× a day."))
        self.prose_page("/submit/", "Submit a tool", ["Submit a tool"], "Submit a free developer tool",
                        "Know a tool with a real free plan that is missing here?", f"""<h2>What qualifies</h2>
<ul><li>A <strong>permanent</strong> free plan, not a trial or expiring credits.</li>
<li>Made for developers: hosting, databases, APIs, auth, email, monitoring, CI, design or collaboration.</li>
<li>The free plan is stated on a public pricing page.</li></ul>
<h2>How to send it</h2>
<p>Send the tool's name and its pricing page through any channel on the <a href="{self.href('/contact/')}">contact page</a>. New tools are checked against the pricing page before they go live, usually within a day.</p>
<h2>What happens next</h2>
<p>Once listed, the tool gets its own page, appears in its category and the directory, and is re-checked {self.checks_per_day} times a day like every other listing.</p>""",
                        fit("Submit a Free Developer Tool | freedevtools"),
                        describe("Suggest a developer tool with a permanent free plan.", "We check it against the pricing page before it goes live",
                                 "Usually within a day."))

    # --- machine files ------------------------------------------------------------------------
    def search_index(self) -> None:
        index = {"tools": [{"n": t["name"], "u": f"/tool/{t['slug']}/", "d": domain(t["url"]), "c": self.cat_names.get(t["category"], ""),
                            "f": t["free_tier"][:120], "v": self.state(t) == "verified",
                            "card": "yes" if t.get("card_required") is True else "no" if t.get("card_required") is False else "unknown",
                            "k": " ".join(t.get("tags", []))} for t in self.tools],
                 "cats": [{"n": c["name"], "u": f"/category/{c['slug']}/", "count": len(c["tools"])} for c in self.categories],
                 "posts": [{"n": p["title"], "u": f"/blog/{p['slug']}/", "d": (p["description"] or plain(p["body"]))[:140],
                            "k": " ".join(p.get("tags", []))} for p in self.posts],
                 "compares": [{"n": f"{self.by_slug[c['a']]['name']} vs {self.by_slug[c['b']]['name']}", "u": f"/compare/{c['slug']}/",
                               "d": c["description"][:140]} for c in self.compares],
                 "pages": [{"n": n, "u": u} for n, u in [("No credit card needed", "/no-credit-card/"), ("Graveyard", "/graveyard/"),
                                                          ("Comparisons", "/compare/"), ("Changelog", "/changes/"), ("Methodology", "/about/"),
                                                          ("Guides", "/blog/"), ("Submit a tool", "/submit/")]]
                 + [{"n": t["h1"], "u": f"/free/{t['slug']}/"} for t in self.topics]}
        (OUT / "search.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    def feed(self) -> None:
        items = []
        for p in self.posts[:20]:
            items.append((p["date"], p["title"], self.abs(f"/blog/{p['slug']}/"), p["description"] or plain(p["body"])[:300]))
        for c in self.compares[:20]:
            items.append((c["date"], c["title"], self.abs(f"/compare/{c['slug']}/"), c["description"]))
        for ev in self.changes[::-1][:40]:
            if ev["type"] in ("removed", "reduced", "improved", "flagged", "added"):
                path = "/graveyard/" if ev["type"] == "removed" or ev["slug"] not in self.by_slug else f"/tool/{ev['slug']}/"
                items.append((ev["time"], f"{ev['name']}: {EVENT_LABELS[ev['type']]}", self.abs(path) + f"#{ev['time']}",
                              ev.get("new") or ev.get("evidence") or ""))
        items.sort(key=lambda i: i[0], reverse=True)

        def rfc(value):
            v = _date_str(value)
            dt = parse_iso(v if "T" in v else (v + "T08:00:00Z" if v else "")) or self.now
            return format_datetime(dt)

        xml_items = "".join(f"<item><title>{e(t)}</title><link>{e(l)}</link><guid>{e(l)}</guid>"
                            f"<pubDate>{rfc(d)}</pubDate><description>{e(desc)}</description></item>" for d, t, l, desc in items[:50])
        site = self.cfg["site"]
        (OUT / "feed.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            f'<title>{e(site["name"])}: free tier changes</title><link>{self.url}/</link>'
            f'<atom:link href="{self.abs("/feed.xml")}" rel="self" type="application/rss+xml"/>'
            f'<description>{e(site["tagline"])}</description><language>en</language>'
            f'<lastBuildDate>{format_datetime(self.now)}</lastBuildDate>{xml_items}</channel></rss>\n', encoding="utf-8")

    def seo_files(self) -> None:
        self.write("/404.html", f'<section class="sec"><div class="wrap narrow"><p class="body">Try the <a href="{self.href("/tools/")}">directory</a> '
                                f'or press <kbd>/</kbd> to search {self.stats["tools"]} tools.</p></div></section>',
                   hero=self.phead(None, ["404"], "Page not found", "This page moved or never existed."),
                   title="Page not found | freedevtools", description="Page not found.", noindex=True)
        groups: OrderedDict[str, list] = OrderedDict()
        for p, d, g in self.pages:
            groups.setdefault(g, []).append((p, d))
        index = []
        for g, urls in groups.items():
            body = "".join(f"<url><loc>{self.abs(p)}</loc><lastmod>{d}</lastmod></url>" for p, d in urls)
            (OUT / f"sitemap-{g}.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>'
                                                  f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n', encoding="utf-8")
            index.append((f"/sitemap-{g}.xml", max(d for _, d in urls)))
        (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                                         + "".join(f"<sitemap><loc>{self.abs(p)}</loc><lastmod>{d}</lastmod></sitemap>" for p, d in index)
                                         + "</sitemapindex>\n", encoding="utf-8")
        (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nDisallow: {self.base}/search.json\nDisallow: {self.base}/reads/\n\n"
                                        f"Sitemap: {self.abs('/sitemap.xml')}\n", encoding="utf-8")
        gfile = self.cfg.get("seo", {}).get("google_verification_file")
        if gfile:
            (OUT / gfile).write_text(f"google-site-verification: {gfile}", encoding="utf-8")
        key = self.cfg.get("seo", {}).get("indexnow_key")
        if key:
            (OUT / f"{key}.txt").write_text(key, encoding="utf-8")
        (OUT / ".nojekyll").write_text("", encoding="utf-8")

    def build(self) -> int:
        if OUT.exists():
            shutil.rmtree(OUT)
        (OUT / "assets").mkdir(parents=True)
        for f in ASSETS.iterdir():
            if f.is_file():
                shutil.copy(f, OUT / "assets" / f.name)
            elif f.is_dir():
                shutil.copytree(f, OUT / "assets" / f.name)
        self.home()
        self.directory()
        for cat in self.categories:
            self.category(cat)
            for tool in cat["tools"]:
                self.tool(cat, tool)
                self.alternatives(cat, tool)
        self.topic_pages()
        self.no_card_page()
        self.changes_page()
        self.graveyard_page()
        self.blog()
        self.reads_redirect()
        self.compare_pages()
        self.about()
        self.legal_pages()
        self.search_index()
        self.feed()
        self.seo_files()
        return len(self.pages)
