"""Static website generator: tool pages, category guides, graveyard, changelog, blog, API, RSS, sitemap."""
from __future__ import annotations

import html
import hashlib
import json
import os
import re
import shutil
import urllib.request
from email.utils import format_datetime
from pathlib import Path

from .catalog import DATA, ROOT, domain, load_changes, load_graveyard, now_utc, parse_iso
from .content import BLOG, EVENT_LABELS, GUIDES
from .markdown import plain, split_front_matter, to_html
from .view import short_date, stamp, summary, tool_state

OUT = ROOT / "site"
ASSETS = Path(__file__).parent / "assets"
e = html.escape

CSS_VERSION = hashlib.sha1((ASSETS / "style.css").read_bytes()).hexdigest()[:8]
FONTS = "https://fonts.googleapis.com/css2?family=Geist:wght@300..800&family=Geist+Mono:wght@400..600&display=swap"

STATE_TEXT = {"verified": "Verified", "review": "Under review", "dead": "Unreachable",
              "link_ok": "Link checked", "pending": "Queued"}

# Well-known names for the "tracking the free plans of" strip (only those present in the catalog are shown).
FEATURED = ["vercel", "supabase", "cloudflare-workers", "neon", "github-actions", "groq", "resend", "sentry",
            "clerk", "posthog", "figma", "mongodb-atlas"]

GITHUB_ICON = ('<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 '
               '3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 '
               '1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 '
               '0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 '
               '3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>')
CHECK = '<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" d="m3.5 8.5 3 3 6-7"/></svg>'
ARROW = '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" d="M3 8h10m-4-4 4 4-4 4"/></svg>'
SEARCH = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm10 2-4.3-4.3"/></svg>'
LOGO = ('<svg class="mark" viewBox="0 0 32 32" width="26" height="26" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#0b0b0c"/>'
        '<path d="M9 16.5l4.5 4.5L23 11.5" fill="none" stroke="#34d399" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>')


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
        self.cat_names = {c["slug"]: c["name"] for c in categories}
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
                  icon: str = "") -> str:
        trail = ""
        if crumbs:
            parts = [f'<a href="{self.href(p)}">{e(n)}</a>' for p, n in crumbs]
            trail = f'<p class="crumbs">{" <span>/</span> ".join(parts)}</p>'
        return (f'<section class="hero hero-sm"><div class="wrap">{trail}<div class="title-row">{icon}<h1>{title}</h1></div>'
                + (f'<p class="lead">{lead}</p>' if lead else "") + extra + "</div></section>")

    def layout(self, path: str, body: str, title: str, description: str, jsonld: list, noindex: bool, hero: str) -> str:
        site, a = self.cfg["site"], self.author
        canonical = self.abs(path)
        verification = self.cfg.get("seo", {}).get("google_site_verification")
        ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": site["name"], "url": self.url + "/",
               "description": site["description"], "inLanguage": site.get("language", "en"),
               "author": self.person(), "publisher": self.person()}] + jsonld
        nav = [("/#tools", "Tools"), ("/graveyard/", "Graveyard"), ("/changes/", "Changelog"), ("/api/", "API"),
               ("/about/", "About")]
        nav_html = "".join(f'<a href="{self.href(p)}"{" aria-current=page" if p == path else ""}>{n}</a>' for p, n in nav)
        og = (f'<meta property="og:image" content="{self.abs("/assets/og.png")}">'
              if (ASSETS / "og.png").exists() else "")
        stars = f'<span class="stars mono">★ {self.stars:,}</span>' if self.stars else ""
        repo = site["repo"]
        return f"""<!doctype html>
<html lang="{site.get('language', 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="author" content="{e(a['name'])}">
<meta name="theme-color" content="#0b0b0c">
{'<meta name="robots" content="noindex">' if noindex else '<meta name="robots" content="index, follow, max-image-preview:large">'}
{f'<meta name="google-site-verification" content="{e(verification)}">' if verification else ''}
<link rel="canonical" href="{canonical}">
<link rel="alternate" type="application/rss+xml" title="{e(site['name'])}" href="{self.abs('/feed.xml')}">
<link rel="icon" href="{self.href('/assets/favicon.svg')}" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="preconnect" href="https://www.google.com">
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="{self.href('/assets/style.css')}?v={CSS_VERSION}">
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
<body>
<header class="navbar"><nav class="pill" aria-label="Main">
<a class="brand" href="{self.href('/')}">{LOGO}<span>{e(site['name'])}</span></a>
<div class="links">{nav_html}</div>
<a class="gh" href="https://github.com/{repo}">{GITHUB_ICON}<span>Star</span>{stars}</a>
</nav></header>
{hero}
<main>
{body}
</main>
<footer class="foot"><div class="wrap">
<div class="foot-grid">
<div class="foot-brand"><a class="brand" href="{self.href('/')}">{LOGO}<span>{e(site['name'])}</span></a>
<p>{e(site['tagline'])}</p>
<p class="muted">Built and maintained by <a href="{self.href('/about/')}" rel="author">{e(a['name'])}</a>.</p></div>
<div><h4>Directory</h4><a href="{self.href('/#tools')}">All tools</a><a href="{self.href('/graveyard/')}">Graveyard</a><a href="{self.href('/changes/')}">Changelog</a><a href="{self.href('/blog/')}">Weekly reports</a></div>
<div><h4>Open data</h4><a href="{self.href('/api/')}">JSON API</a><a href="{self.abs('/feed.xml')}">RSS feed</a><a href="https://github.com/{repo}">Source code</a><a href="https://github.com/{repo}/issues/new?template=suggest-tool.yml">Suggest a tool</a></div>
<div><h4>Project</h4><a href="{self.href('/about/')}">How it works</a><a href="{e(a['url'])}" rel="me">{e(a['name'])}</a><a href="https://github.com/{repo}/blob/main/LICENSE">License</a></div>
</div>
<div class="fine"><span class="mono"><i class="pulse"></i>Last check {e(stamp(self.stats['last_run']))}</span><span class="mono">Code MIT · Data CC BY 4.0 · Runs on free tiers, $0/month</span></div>
</div></footer>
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
        icon = CHECK if state == "verified" else "<i></i>"
        return f'<span class="status {state}">{icon}{e(text)}</span>'

    def card(self, tool: dict) -> str:
        st = self.st(tool)
        state = tool_state(st)
        card = tool.get("card_required")
        search = " ".join([tool["name"], tool["description"], tool["free_tier"], " ".join(tool.get("tags", [])),
                           self.cat_names.get(tool["category"], "")]).lower()
        pay = {True: '<span class="tag warn">Card required</span>', False: '<span class="tag">No credit card</span>'}.get(card, "")
        return (f'<a class="card" href="{self.href("/tool/" + tool["slug"] + "/")}" data-search="{e(search)}" '
                f'data-card="{"yes" if card else "no"}" data-state="{state}">'
                f'<span class="c-top">{self.logo(tool)}<span class="c-name"><strong>{e(tool["name"])}</strong>'
                f'<small>{e(domain(tool["url"]))}</small></span>{self.status_tag(tool) if state in ("verified", "review", "dead") else ""}</span>'
                f'<span class="c-free">{e(tool["free_tier"])}</span>'
                f'<span class="c-foot">{pay}<span class="c-go">Details {ARROW}</span></span></a>')

    def grid(self, cat: dict, tools: list[dict] | None = None, heading: str | None = None, link: bool = True) -> str:
        tools = tools if tools is not None else cat["tools"]
        more = (f'<a class="more" href="{self.href("/category/" + cat["slug"] + "/")}">Best free {e(cat["name"].lower())} {ARROW}</a>'
                if link else "")
        return (f'<section class="group" id="{cat["slug"]}"><div class="group-head"><h2>{e(heading or cat["name"])}</h2>'
                f'<span class="count mono">{len(tools)}</span>{more}</div>'
                f'<div class="cards">{"".join(self.card(t) for t in tools)}</div></section>')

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
            icon = self.logo(tool, "sm") if tool else ""
            items.append(f'<li><time class="mono">{e(short_date(ev["date"]) or ev["date"])}</time><span class="ev-body">{icon}<span>'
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

    # --- pages --------------------------------------------------------------------------------
    def home(self) -> None:
        s = self.stats
        repo = self.cfg["site"]["repo"]

        # Live log in the hero "window": most recently verified tools first, then most recently checked.
        def key(t):
            st = self.st(t)
            return (bool(st.get("verified")), st.get("verified") or "", st.get("checked") or "")
        recent = sorted(self.tools, key=key, reverse=True)[:7]
        log_rows = "".join(
            f'<a class="log-row" href="{self.href("/tool/" + t["slug"] + "/")}">{self.logo(t, "sm")}'
            f'<span class="l-name">{e(t["name"])}</span><span class="l-free">{e(t["free_tier"])}</span>'
            f'{self.status_tag(t)}<time class="l-when mono" datetime="{e(self.st(t).get("verified") or self.st(t).get("checked") or "")}">{e(short_date(self.st(t).get("verified") or self.st(t).get("checked")))}</time></a>'
            for t in recent)

        latest = self.graveyard[0] if self.graveyard else None
        announce = (f'<a class="announce" href="{self.href("/graveyard/")}"><span class="badge">Graveyard</span>'
                    f'{e(latest["name"])} ended its free plan · {e(short_date(latest["date"]))} {ARROW}</a>') if latest else ""

        featured = [self.by_slug[x] for x in FEATURED if x in self.by_slug]
        logos = "".join(f'<a class="brandlogo" href="{self.href("/tool/" + t["slug"] + "/")}">{self.logo(t, "sm")}<span>{e(t["name"])}</span></a>'
                        for t in featured)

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

        hero = f"""
<section class="hero home"><div class="wrap center">
{announce}
<h1>Every free tier for developers.<br><span class="soft">Checked every six hours.</span></h1>
<p class="lead">{s['tools']} tools with a real free plan, from hosting and databases to AI APIs. A bot reads each
plans page 4 times a day and flags it the moment a free tier shrinks or disappears.</p>
<div class="cta">
<button class="cmd" type="button" data-focus-search>{SEARCH}<span>Search {s['tools']} tools…</span><kbd class="mono">/</kbd></button>
<a class="btn light" href="#tools">Browse the list {ARROW}</a>
</div>
<p class="trust mono"><span>{CHECK} Open source</span><span>{CHECK} Open data API</span><span>{CHECK} No sign-up, no ads</span></p>
</div></section>
<section class="shot"><div class="wrap">
<div class="window">
<div class="win-bar"><span class="dots"><i></i><i></i><i></i></span><span class="mono win-title">free-dev-tools · verification log</span><span class="live mono"><i class="pulse"></i>Live</span></div>
<div class="win-body">
<div class="log"><div class="log-head mono"><span>Tool</span><span>Free plan</span><span>Status</span><span>When</span></div>{log_rows}</div>
<aside class="win-side">
<div class="kpi"><span class="mono">Tools tracked</span><strong>{s['tools']}</strong></div>
<div class="kpi"><span class="mono">Free plans verified</span><strong>{s['verified']}</strong></div>
<div class="kpi"><span class="mono">No card needed</span><strong>{s['no_card']}</strong></div>
<div class="kpi"><span class="mono">In the graveyard</span><strong>{len(self.graveyard)}</strong></div>
<p class="mono small">Last run · {e(stamp(s['last_run']))}</p>
</aside>
</div></div></div></section>"""

        body = f"""
<section class="logos wrap"><p class="eyebrow mono">Tracking the free plans of</p><div class="logo-row">{logos}</div></section>

<section class="how wrap">
<p class="eyebrow mono">How it works</p>
<h2 class="section-title">A list that checks itself.</h2>
<p class="section-lead">Most "free tools" lists are written once and rot. This one runs on a schedule, reads the source, and shows its work.</p>
<div class="how-grid">
<article class="how-card"><div class="viz snap"><div class="viz-bar mono">{e(domain(demo['pricing_url']))}{e(demo['pricing_url'].split(domain(demo['pricing_url']), 1)[-1])}</div><ul class="mono">{page_lines}</ul></div>
<h3>1. Reads the plans page</h3><p>Every six hours, GitHub Actions opens each tool's pricing page and keeps only the lines about plans and limits.</p></article>
<article class="how-card"><div class="viz quote"><p class="q">“{e(quote)}”</p><p class="found mono">{CHECK} Found word for word on {e(domain(demo['pricing_url']))}</p></div>
<h3>2. AI must quote the source</h3><p>An AI model compares the page with our listing. Its answer only counts if the quote it gives really is on the page.</p></article>
<article class="how-card"><div class="viz steps mono"><div><i class="s1"></i>Day 1 · free plan not found <span>flagged</span></div><div><i class="s2"></i>Day 2 · different AI agrees <span>confirmed</span></div><div><i class="s3"></i>{e(g1)} · moved to Graveyard <span>public</span></div></div>
<h3>3. Two checks before a removal</h3><p>A tool is only marked as no longer free after two checks on different days, by two different AI providers.</p></article>
</div>
</section>

<section id="tools" class="dir wrap">
<aside class="side"><p class="eyebrow mono">Categories</p><nav aria-label="Categories">
{''.join(f'<a href="#{c["slug"]}"><span>{e(c["name"])}</span><span class="mono">{len(c["tools"])}</span></a>' for c in self.categories)}
</nav></aside>
<div class="dir-main">
<div class="toolbar"><label class="search">{SEARCH}<input id="q" type="search" placeholder="Search tools, limits or tags: postgres, 10 GB, llm…" aria-label="Search tools" autocomplete="off"><kbd class="mono">/</kbd></label>
<div class="filters"><label class="toggle"><input type="checkbox" id="f-card"><span>No card</span></label><label class="toggle"><input type="checkbox" id="f-verified"><span>Verified</span></label></div></div>
<p id="count" class="count-line mono" aria-live="polite"></p>
{''.join(self.grid(c) for c in self.categories)}
<p id="none" class="empty" hidden>No tools match. <a href="https://github.com/{repo}/issues/new?template=suggest-tool.yml">Suggest one →</a></p>
</div>
</section>

<section class="dark-band"><div class="wrap">
<div class="band-grid">
<div><p class="eyebrow mono">The Free Tier Graveyard</p><h2 class="section-title">Free plans don't last forever.</h2>
<p class="section-lead">When a free tier is removed, it moves here with the date, what happened and what to use instead.</p>
<a class="btn light" href="{self.href('/graveyard/')}">Visit the Graveyard {ARROW}</a></div>
<ul class="tombs">{''.join(f'<li><time class="mono">{e(short_date(g["date"]) or g["date"])}</time><strong>{e(g["name"])}</strong><span>{e(g["what_happened"])}</span></li>' for g in self.graveyard[:4])}</ul>
</div>
<div class="changes-box"><div class="group-head"><h2>Latest changes</h2><a class="more" href="{self.href('/changes/')}">Full changelog {ARROW}</a></div>
{self.change_list(self.changes[::-1], limit=5) or '<p class="empty">No changes yet. When a free plan changes, it shows up here within hours.</p>'}</div>
</div></section>

<script>
(()=>{{const q=document.getElementById('q'),fc=document.getElementById('f-card'),fv=document.getElementById('f-verified'),
cards=[...document.querySelectorAll('.dir .card')],groups=[...document.querySelectorAll('.dir .group')],count=document.getElementById('count'),
none=document.getElementById('none'),links=[...document.querySelectorAll('.side a')];
function run(){{const words=q.value.trim().toLowerCase().split(/\\s+/).filter(Boolean);let n=0;
cards.forEach(r=>{{const ok=words.every(w=>r.dataset.search.includes(w))&&(!fc.checked||r.dataset.card==='no')&&(!fv.checked||r.dataset.state==='verified');r.hidden=!ok;if(ok)n++}});
groups.forEach((g,i)=>{{const vis=cards.filter(r=>!r.hidden&&g.contains(r)).length;g.hidden=!vis;g.querySelector('.count').textContent=vis;if(links[i])links[i].classList.toggle('off',!vis)}});
const active=words.length||fc.checked||fv.checked;count.textContent=active?n+' matching tools':'';none.hidden=n>0}}
[q,fc,fv].forEach(x=>x.addEventListener('input',run));
function go(){{document.getElementById('tools').scrollIntoView({{behavior:'smooth'}});setTimeout(()=>q.focus({{preventScroll:true}}),350)}}
document.querySelectorAll('[data-focus-search]').forEach(b=>b.addEventListener('click',go));
document.addEventListener('keydown',ev=>{{if(ev.key==='/'&&!/INPUT|TEXTAREA/.test(document.activeElement.tagName)){{ev.preventDefault();go()}}}});
const io=new IntersectionObserver(es=>es.forEach(en=>{{if(en.isIntersecting){{links.forEach(a=>a.classList.toggle('on',a.getAttribute('href')==='#'+en.target.id))}}}}),{{rootMargin:'-30% 0px -60% 0px'}});
groups.forEach(g=>io.observe(g));
document.querySelectorAll('time[datetime]').forEach(t=>{{const d=Date.parse(t.getAttribute('datetime'));if(!d)return;const m=Math.max(1,Math.round((Date.now()-d)/6e4));
t.textContent=m<60?m+' min ago':m<1440?Math.round(m/60)+' h ago':Math.round(m/1440)+' d ago'}});}})();
</script>"""
        self.write("/", body, hero=hero, bare=True,
                   title=f"{self.cfg['site']['name']}: {s['tools']} free developer tools, verified daily",
                   description=self.cfg["site"]["description"],
                   jsonld=[{"@context": "https://schema.org", "@type": "ItemList", "name": "Free developer tools",
                            "numberOfItems": s["tools"],
                            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": t["name"],
                                                 "url": self.abs(f"/tool/{t['slug']}/")}
                                                for i, t in enumerate(self.tools)]}])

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
                              f'<p class="meta mono">{len(cat["tools"])} tools · free plans re-checked daily · updated {e(updated)}</p>')
        body = (f'<div class="wrap page">' + (f'<div class="prose panel pad">{intro}</div>' if intro else "")
                + self.grid(cat, link=False, heading="All tools in this category")
                + (f'<div class="prose panel pad">{self._content_html(rest_md)}</div>' if rest_md.strip() else "") + "</div>")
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
        }.get(state, f"Listed from {tool['name']}'s plans page. Its link was last checked on {short_date(st.get('checked')) or 'the next run'}; an AI check of the free plan is queued.")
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
                              icon=self.logo(tool, "lg"))
        repo = self.cfg["site"]["repo"]
        body = f"""<div class="wrap page tool-page">
<div class="tool-main">
<section class="answer {state}"><p class="verdict">{e(short)}.</p><p class="plan">{e(tool['free_tier'])}</p><p class="sub">{e(sub)}</p>
{f'<figure class="evidence"><blockquote>“{e(evidence)}”</blockquote><figcaption class="mono">Quoted from {e(pricing_host)}</figcaption></figure>' if evidence else ''}</section>
<section class="panel pad"><div class="group-head"><h2>Change history</h2></div>
{self.change_list(history) or '<p class="empty">No changes recorded since this tool was added. When the free plan changes, it shows up here.</p>'}</section>
{self.grid(cat, alts, heading=f"Free alternatives to {tool['name']}", link=False) if alts else ''}
<p class="note">How we verify: a bot opens the plans page several times a day, keeps the lines about plans and limits,
and checks them against this listing. AI answers only count when they quote the page word for word.
<a href="{self.href('/about/')}">Read about the method →</a></p>
</div>
<aside class="tool-side"><div class="panel pad sticky">
<a class="btn dark block" href="{e(tool['url'])}" rel="nofollow noopener">Visit {e(domain(tool['url']))} {ARROW}</a>
<a class="btn ghost block" href="{e(tool['pricing_url'])}" rel="nofollow noopener">See the plans page</a>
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

    def changes_page(self) -> None:
        repo = self.cfg["site"]["repo"]
        hero = self.page_hero("Changelog", f'Every change the bot has detected, newest first. The raw log is '
                                           f'<a href="https://github.com/{repo}/blob/main/data/changes.jsonl">data/changes.jsonl</a>.')
        body = (f'<section class="panel pad">{self.change_list(self.changes[::-1][:500]) or "<p class=empty>No changes recorded yet. The bot logs every change here.</p>"}</section>')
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
                                                         "checks on different days agree.")
        self.write("/graveyard/", f'<section class="panel">{"".join(rows)}</section>', hero=hero,
                   title="The Free Tier Graveyard: free plans that were removed",
                   description="Every developer free tier that was removed or shut down (Heroku, PlanetScale, GitHub Models and more), with dates and alternatives.")

    def blog(self) -> None:
        items = "".join(f'<li><time class="mono">{e(p["date"])}</time><span><a href="{self.href("/blog/" + p["slug"] + "/")}">{e(p["title"])}</a>'
                        f'<small>{e(p["description"])}</small></span></li>' for p in self.posts)
        hero = self.page_hero("Blog", "Weekly reports on what changed in free developer plans, written from the bot's data.")
        self.write("/blog/", f'<section class="panel pad"><ul class="feed">{items or "<li class=empty>The first weekly report arrives after the bot has a full week of data.</li>"}</ul></section>',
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
<h2>How the verification works</h2>
<ol>
<li>Every 6 hours a scheduled GitHub Actions run checks a quarter of the list, so every tool is visited at least once a day.</li>
<li>The bot opens each tool's website and plans page, keeps only the lines about plans and limits, and compares them with the previous snapshot.</li>
<li>When the page changed, or a tool has never been verified, an AI model reads the page and answers one question: does the free plan we list still match? Its answer must quote the page word for word, and answers whose quote cannot be found on the page are discarded.</li>
<li>Corrections are applied automatically. A removal needs two checks on different days before a tool moves to the <a href="{self.href('/graveyard/')}">Graveyard</a>.</li>
<li>Pages that block bots or cannot be read are never marked as dead; only repeated 404 or DNS failures count.</li>
</ol>
<h2>It costs $0 to run</h2>
<p>The whole project runs on free tiers: GitHub Actions and GitHub Pages for running and hosting, plus free AI APIs
(Groq, Google Gemini, OpenRouter free models, Cloudflare Workers AI and Mistral) with a strict daily budget. If every AI
provider is unavailable, the bot still checks links and writes reports from templates.</p>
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
        (api_dir / "stats.json").write_text(json.dumps({"meta": meta, **self.stats, "graveyard": len(self.graveyard),
                                                        "changes_7d": len(week)}, indent=1))
        hero = self.page_hero("JSON API", "Free, no key, static JSON refreshed every 6 hours. License: CC BY 4.0.")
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
        self.about()
        self.api()
        self.feed()
        self.seo_files()
        return len(self.pages)
