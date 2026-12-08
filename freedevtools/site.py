"""Static website generator: tool pages, category guides, graveyard, changelog, blog, API, RSS, sitemap."""
from __future__ import annotations

import html
import json
import shutil
from email.utils import format_datetime
from pathlib import Path

from .catalog import ROOT, load_changes, load_graveyard, now_utc, parse_iso
from .content import BLOG, EVENT_LABELS, GUIDES
from .markdown import plain, split_front_matter, to_html
from .view import STATE_LABEL, short_date, stamp, summary, tool_state

OUT = ROOT / "site"
ASSETS = Path(__file__).parent / "assets"
e = html.escape


class Site:
    def __init__(self, categories: list[dict], status: dict, cfg: dict, base: str | None = None):
        self.categories = categories
        self.status = status
        self.cfg = cfg
        self.url = cfg["site"]["url"].rstrip("/")
        self.base = base if base is not None else "/" + self.url.split("/", 3)[3] if self.url.count("/") > 2 else ""
        self.author = cfg["author"]
        self.tools = [t for c in categories for t in c["tools"]]
        self.changes = load_changes()
        self.graveyard = load_graveyard()
        self.pages: list[tuple[str, str]] = []  # (path, lastmod) for the sitemap
        self.now = now_utc()
        self.stats = summary(categories, status)
        self.posts = self._load_posts()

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

    def write(self, path: str, body: str, *, title: str, description: str, jsonld: list | None = None,
              lastmod: str | None = None, noindex: bool = False) -> None:
        target = OUT / path.lstrip("/")
        if path.endswith("/"):
            target = target / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.layout(path, body, title, description, jsonld or [], noindex))
        if not noindex:
            self.pages.append((path, (lastmod or self.now.strftime("%Y-%m-%d"))[:10]))

    def layout(self, path: str, body: str, title: str, description: str, jsonld: list, noindex: bool) -> str:
        site, a = self.cfg["site"], self.author
        canonical = self.abs(path)
        verification = self.cfg.get("seo", {}).get("google_site_verification")
        ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": site["name"], "url": self.url + "/",
               "description": site["description"], "inLanguage": site.get("language", "en"),
               "author": self.person(), "publisher": self.person()}] + jsonld
        nav = [("/", "Tools"), ("/graveyard/", "Graveyard"), ("/changes/", "Changes"), ("/blog/", "Blog"),
               ("/about/", "About")]
        nav_html = "".join(f'<a href="{self.href(p)}"{" aria-current=page" if p == path else ""}>{n}</a>'
                           for p, n in nav)
        return f"""<!doctype html>
<html lang="{site.get('language', 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="author" content="{e(a['name'])}">
{'<meta name="robots" content="noindex">' if noindex else '<meta name="robots" content="index, follow, max-image-preview:large">'}
{f'<meta name="google-site-verification" content="{e(verification)}">' if verification else ''}
<link rel="canonical" href="{canonical}">
<link rel="alternate" type="application/rss+xml" title="{e(site['name'])}" href="{self.abs('/feed.xml')}">
<link rel="icon" href="{self.href('/assets/favicon.svg')}" type="image/svg+xml">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{e(site['name'])}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{canonical}">
{f'<meta property="og:image" content="{self.abs("/assets/og.png")}">' if (ASSETS / "og.png").exists() else ''}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:creator" content="@{e(a.get('twitter', 'SaiDixitNaidu'))}">
<link rel="stylesheet" href="{self.href('/assets/style.css')}">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body>
<header class="top"><div class="wrap">
<a class="brand" href="{self.href('/')}"><span class="logo">$0</span> {e(site['name'])}</a>
<nav>{nav_html}<a href="https://github.com/{site['repo']}" class="gh">GitHub</a></nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="wrap foot">
<p><strong>{e(site['name'])}</strong>: {e(site['tagline'])} Built and maintained by
<a href="{self.href('/about/')}" rel="author">{e(a['name'])}</a>.</p>
<p>Checked automatically every 6 hours · Last check {e(stamp(self.stats['last_run']))} ·
<a href="{self.href('/api/')}">JSON API</a> · <a href="{self.abs('/feed.xml')}">RSS</a> ·
<a href="https://github.com/{site['repo']}">Source on GitHub</a> · Data CC BY 4.0</p>
</footer>
</body>
</html>
"""

    def person(self) -> dict:
        a = self.author
        return {"@type": "Person", "name": a["name"], "url": a["url"], "sameAs": a.get("same_as", []),
                "description": " ".join(a.get("bio", "").split())}

    def badge(self, tool: dict) -> str:
        st = self.st(tool)
        state = tool_state(st)
        icon, label = STATE_LABEL[state]
        when = f" · {short_date(st.get('verified'))}" if state == "verified" else ""
        return f'<span class="badge {state}">{icon} {label}{when}</span>'

    def card(self, tool: dict) -> str:
        card = {True: '<span class="pill warn">Card required</span>',
                False: '<span class="pill">No card</span>'}.get(tool.get("card_required"), "")
        tags = " ".join(e(t) for t in tool.get("tags", []))
        return (f'<article class="card" data-search="{e((tool["name"] + " " + tool["description"] + " " + tags).lower())}">'
                f'<h3><a href="{self.href("/tool/" + tool["slug"] + "/")}">{e(tool["name"])}</a></h3>'
                f'<p class="desc">{e(tool["description"])}</p>'
                f'<p class="free"><strong>Free:</strong> {e(tool["free_tier"])}</p>'
                f'<p class="meta">{self.badge(tool)} {card}</p></article>')

    # --- pages --------------------------------------------------------------------------------
    def home(self) -> None:
        s = self.stats
        cats = "".join(
            f'<a class="cat" href="{self.href("/category/" + c["slug"] + "/")}"><span>{c.get("emoji", "")}</span>'
            f'<strong>{e(c["name"])}</strong><small>{len(c["tools"])} tools</small></a>' for c in self.categories)
        sections = "".join(
            f'<section class="group" id="{c["slug"]}"><h2>{c.get("emoji", "")} {e(c["name"])} '
            f'<a class="more" href="{self.href("/category/" + c["slug"] + "/")}">Guide →</a></h2>'
            f'<div class="grid">{"".join(self.card(t) for t in c["tools"])}</div></section>' for c in self.categories)
        recent = self.change_list(self.changes[-8:][::-1]) or "<p class=muted>No changes recorded yet.</p>"
        body = f"""
<section class="hero">
<h1>Free developer tools, <em>verified every day</em></h1>
<p class="lead">{s['tools']} free plans for hosting, databases, auth, email, AI APIs and more. A bot re-reads every
tool's plans page several times a day, so when a free tier shrinks or disappears, this list knows first.</p>
<div class="stats">
<div><strong>{s['tools']}</strong><span>tools</span></div>
<div><strong>{s['verified']}</strong><span>free plans verified</span></div>
<div><strong>{s['links_ok']}</strong><span>links working</span></div>
<div><strong>{s['no_card']}</strong><span>no card needed</span></div>
<div><strong>{len(self.graveyard)}</strong><span>in the graveyard</span></div>
</div>
<input id="q" type="search" placeholder="Search {s['tools']} free tools: postgres, email, llm, hosting…" aria-label="Search tools" autocomplete="off">
<p id="count" class="muted" aria-live="polite"></p>
</section>
<nav class="cats" aria-label="Categories">{cats}</nav>
<section class="recent"><h2>Latest changes</h2>{recent}<p><a href="{self.href('/changes/')}">All changes →</a></p></section>
{sections}
<script>
const q=document.getElementById('q'),extra=[...document.querySelectorAll('.cats,.recent')],cards=[...document.querySelectorAll('.card')],groups=[...document.querySelectorAll('.group')],count=document.getElementById('count');
q.addEventListener('input',()=>{{const v=q.value.trim().toLowerCase();let n=0;cards.forEach(c=>{{const hit=!v||v.split(/\\s+/).every(w=>c.dataset.search.includes(w));c.hidden=!hit;if(hit)n++}});groups.forEach(g=>g.hidden=![...g.querySelectorAll('.card')].some(c=>!c.hidden));extra.forEach(x=>x.hidden=!!v);count.textContent=v?n+' matching tools':''}});
</script>"""
        self.write("/", body, title=f"{self.cfg['site']['name']}: {s['tools']} free developer tools, verified daily",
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
        intro = self._content_html(intro_md) if intro_md.strip() else f"<p>{e(cat['description'])}</p>"
        body = f"""
<p class="crumbs"><a href="{self.href('/')}">Free Dev Tools</a> › {e(cat['name'])}</p>
<h1>{cat.get('emoji', '')} {e(title)}</h1>
<div class="prose">{intro}</div>
<p class="muted">{len(cat['tools'])} tools · every free plan re-checked automatically · updated {e(short_date(meta.get('updated')) or short_date(self.stats['last_run']) or month)}</p>
<div class="grid">{''.join(self.card(t) for t in cat['tools'])}</div>
<div class="prose">{self._content_html(rest_md)}</div>"""
        self.write(f"/category/{cat['slug']}/", body, title=f"{title} | Free Dev Tools",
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
        answer = {
            "verified": f"Yes. {tool['name']} has a free plan: {tool['free_tier']}",
            "review": f"Possibly not anymore. Our latest check could not find {tool['name']}'s free plan and it is under review. Last listed free plan: {tool['free_tier']}",
            "dead": f"Unknown. {tool['name']}'s website has been unreachable during recent checks. Last listed free plan: {tool['free_tier']}",
        }.get(state, f"Yes, {tool['name']} lists a free plan: {tool['free_tier']} (automatic verification pending)")
        card = {True: "Yes, a credit card is required to sign up.", False: "No credit card is needed.",
                None: "Not stated."}[tool.get("card_required")]
        history = [c for c in self.changes if c.get("slug") == tool["slug"]][::-1]
        alts = [t for t in cat["tools"] if t["slug"] != tool["slug"]][:6]
        checked = st.get("checked")
        evidence = (st.get("flag") or {}).get("checks", [{}])[-1].get("evidence")
        rows = [("Free plan", e(tool["free_tier"])), ("Credit card", e(card)),
                ("Status", self.badge(tool)),
                ("Last checked", e(stamp(checked))),
                ("Category", f'<a href="{self.href("/category/" + cat["slug"] + "/")}">{e(cat["name"])}</a>'),
                ("Website", f'<a href="{e(tool["url"])}" rel="nofollow noopener">{e(tool["url"])}</a>'),
                ("Plans page", f'<a href="{e(tool["pricing_url"])}" rel="nofollow noopener">{e(tool["pricing_url"])}</a>')]
        if tool.get("tags"):
            rows.append(("Tags", " ".join(f'<span class="pill">{e(t)}</span>' for t in tool["tags"])))
        table = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
        title = f"Is {tool['name']} free? Free plan limits ({month})"
        body = f"""
<p class="crumbs"><a href="{self.href('/')}">Free Dev Tools</a> › <a href="{self.href('/category/' + cat['slug'] + '/')}">{e(cat['name'])}</a> › {e(tool['name'])}</p>
<h1>Is {e(tool['name'])} free?</h1>
<p class="lead">{e(tool['description'])}</p>
<div class="answer {state}"><p>{e(answer)}</p>{f'<blockquote>{e(evidence)}</blockquote>' if evidence else ''}</div>
<table class="facts">{table}</table>
<h2>Change history</h2>
{self.change_list(history) or '<p class="muted">No changes recorded since this tool was added.</p>'}
<h2>Free alternatives to {e(tool['name'])}</h2>
<div class="grid">{''.join(self.card(t) for t in alts)}</div>
<p class="muted small">How we verify: a bot opens the plans page above, keeps the lines about plans and limits,
and checks them against this listing. AI answers only count when they quote the page word for word.
<a href="{self.href('/about/')}">More about the method</a>.</p>"""
        faq = [{"@type": "Question", "name": f"Is {tool['name']} free?",
                "acceptedAnswer": {"@type": "Answer", "text": answer}},
               {"@type": "Question", "name": f"Does {tool['name']} need a credit card for the free plan?",
                "acceptedAnswer": {"@type": "Answer", "text": card}}]
        jsonld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": faq},
                  {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": tool["name"],
                   "url": tool["url"], "applicationCategory": "DeveloperApplication", "description": tool["description"],
                   "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD", "description": tool["free_tier"]}},
                  {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                      {"@type": "ListItem", "position": 1, "name": "Free Dev Tools", "item": self.url + "/"},
                      {"@type": "ListItem", "position": 2, "name": cat["name"], "item": self.abs(f"/category/{cat['slug']}/")},
                      {"@type": "ListItem", "position": 3, "name": tool["name"], "item": self.abs(f"/tool/{tool['slug']}/")}]}]
        self.write(f"/tool/{tool['slug']}/", body, title=f"{title} | Free Dev Tools",
                   description=f"{answer[:150]}. Verified automatically against {tool['name']}'s plans page.",
                   jsonld=jsonld, lastmod=(verified or checked or "")[:10] or None)

    def change_list(self, events: list[dict]) -> str:
        items = []
        for ev in events:
            if ev["type"] not in EVENT_LABELS:
                continue
            detail = ""
            if ev.get("new"):
                detail = f'<span class="muted">Now: {e(ev["new"])}</span>'
            elif ev.get("evidence"):
                detail = f'<span class="muted">“{e(ev["evidence"])}”</span>'
            items.append(f'<li><time>{e(ev["date"])}</time> <a href="{self.href("/tool/" + ev["slug"] + "/")}">'
                         f'{e(ev["name"])}</a> <span class="ev {ev["type"]}">{EVENT_LABELS[ev["type"]]}</span> {detail}</li>')
        return f'<ul class="changes">{"".join(items)}</ul>' if items else ""

    def changes_page(self) -> None:
        body = (f"<h1>Changelog</h1><p class=lead>Every change the bot has detected, newest first. "
                f"The raw log is <a href=\"https://github.com/{self.cfg['site']['repo']}/blob/main/data/changes.jsonl\">"
                f"data/changes.jsonl</a>.</p>" +
                (self.change_list(self.changes[::-1][:500]) or "<p class=muted>No changes recorded yet.</p>"))
        self.write("/changes/", body, title="Free tier changelog: what changed in free developer plans",
                   description="A live log of free plan changes, removals and corrections for developer tools.")

    def graveyard_page(self) -> None:
        names = {c["slug"]: c["name"] for c in self.categories}
        rows = []
        for g in self.graveyard:
            alts = ", ".join(e(a) for a in g.get("alternatives") or [])
            src = f' <a href="{e(g["source"])}" rel="nofollow noopener">Source</a>' if g.get("source") else ""
            rows.append(f'<article class="grave"><h2>🪦 {e(g["name"])}</h2><p class="muted">{e(short_date(g["date"]) or g["date"])}'
                        f' · {e(names.get(g.get("category"), g.get("category", "")))}</p><p>{e(g["what_happened"])}{src}</p>'
                        + (f"<p><strong>Use instead:</strong> {alts}</p>" if alts else "") + "</article>")
        body = ("<h1>The Free Tier Graveyard</h1><p class=lead>Free plans that were removed, cut or shut down, "
                "with dates and free alternatives. New entries are added automatically after two independent checks "
                "on different days agree.</p>" + "".join(rows))
        self.write("/graveyard/", body, title="The Free Tier Graveyard: free plans that were removed",
                   description="Every developer free tier that was removed or shut down (Heroku, PlanetScale, GitHub Models and more), with dates and alternatives.")

    def blog(self) -> None:
        items = "".join(f'<li><time>{e(p["date"])}</time> <a href="{self.href("/blog/" + p["slug"] + "/")}">{e(p["title"])}</a>'
                        f'<br><span class="muted">{e(p["description"])}</span></li>' for p in self.posts)
        self.write("/blog/", f"<h1>Blog</h1><p class=lead>Weekly reports on what changed in free developer plans.</p>"
                             f"<ul class=posts>{items or '<li>No posts yet.</li>'}</ul>",
                   title="Blog: weekly free developer tools reports", description="Weekly reports on free tier changes.")
        for p in self.posts:
            body = (f'<p class="crumbs"><a href="{self.href("/blog/")}">Blog</a></p><article class="prose"><h1>{e(p["title"])}</h1>'
                    f'<p class="muted">{e(short_date(p["date"]))} · by <a href="{self.href("/about/")}" rel="author">{e(self.author["name"])}</a></p>'
                    f'{self._content_html(p["body"])}</article>')
            self.write(f"/blog/{p['slug']}/", body, title=f"{p['title']} | Free Dev Tools", description=p["description"],
                       jsonld=[{"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
                                "datePublished": p["date"], "author": self.person(),
                                "mainEntityOfPage": self.abs(f"/blog/{p['slug']}/")}], lastmod=p["date"])

    def about(self) -> None:
        a, site = self.author, self.cfg["site"]
        links = " · ".join(f'<a href="{e(u)}" rel="me">{e(u.split("//")[1].split("/")[0])}</a>' for u in a.get("same_as", []))
        body = f"""<article class="prose">
<h1>About Free Dev Tools</h1>
<p class="lead">{e(site['description'])}</p>
<h2>Who maintains it</h2>
<p><strong>{e(a['name'])}</strong>. {e(' '.join(a.get('bio', '').split()))}</p>
<p>{links}</p>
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
(Groq, Google Gemini and OpenRouter free models) with a strict daily budget. If every AI provider is unavailable,
the bot still checks links and writes reports from templates.</p>
<h2>Use the data</h2>
<p>The list is open data under CC BY 4.0, available as <a href="{self.href('/api/')}">JSON</a> and on
<a href="https://github.com/{site['repo']}">GitHub</a>. Please credit "Free Dev Tools by {e(a['name'])}" with a link.</p>
</article>"""
        self.write("/about/", body, title=f"About Free Dev Tools and {a['name']}",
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
        (api_dir / "stats.json").write_text(json.dumps({"meta": meta, **self.stats,
                                                        "graveyard": len(self.graveyard),
                                                        "changes_7d": sum(1 for c in self.changes if (parse_iso(c.get("time")) and (self.now - parse_iso(c["time"])).days < 7))},
                                                       indent=1))
        body = f"""<article class="prose"><h1>JSON API</h1>
<p class="lead">Free, no key, CORS-friendly static JSON, refreshed every 6 hours. License: CC BY 4.0.</p>
<ul>
<li><a href="{self.href('/api/tools.json')}"><code>/api/tools.json</code></a>: every tool with its free plan and verification status</li>
<li><a href="{self.href('/api/changes.json')}"><code>/api/changes.json</code></a>: the latest 1,000 detected changes</li>
<li><a href="{self.href('/api/graveyard.json')}"><code>/api/graveyard.json</code></a>: removed free tiers</li>
<li><a href="{self.href('/api/stats.json')}"><code>/api/stats.json</code></a>: summary numbers</li>
</ul>
<p>Example: <code>curl {self.abs('/api/stats.json')}</code></p></article>"""
        self.write("/api/", body, title="Free Dev Tools JSON API", description="Free JSON API with every free developer tool and its verification status.")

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
        self.write("/404.html", f'<h1>Page not found</h1><p>Try the <a href="{self.href("/")}">full list of free tools</a>.</p>',
                   title="Not found | Free Dev Tools", description="Page not found.", noindex=True)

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
