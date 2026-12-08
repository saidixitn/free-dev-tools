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
from .view import short_date, stamp, summary, tool_state

OUT = ROOT / "site"
ASSETS = Path(__file__).parent / "assets"
e = html.escape

FONTS = ("https://fonts.googleapis.com/css2?family=Google+Sans+Flex:opsz,wght@6..144,400..700"
         "&family=Google+Sans+Code:wght@400..500&display=swap")

STATE_TEXT = {"verified": "Verified", "review": "Under review", "dead": "Unreachable",
              "link_ok": "Checking", "pending": "Checking"}

GITHUB_ICON = ('<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 '
               '3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 '
               '1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 '
               '0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 '
               '3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>')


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
        self.cat_names = {c["slug"]: c["name"] for c in categories}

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

    # --- page shell ---------------------------------------------------------------------------
    def write(self, path: str, body: str, *, title: str, description: str, jsonld: list | None = None,
              lastmod: str | None = None, noindex: bool = False, hero: str = "") -> None:
        target = OUT / path.lstrip("/")
        if path.endswith("/"):
            target = target / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.layout(path, body, title, description, jsonld or [], noindex, hero))
        if not noindex:
            self.pages.append((path, (lastmod or self.now.strftime("%Y-%m-%d"))[:10]))

    def page_hero(self, title: str, lead: str = "", crumbs: list[tuple[str, str]] | None = None, extra: str = "") -> str:
        trail = ""
        if crumbs:
            parts = [f'<a href="{self.href(p)}">{e(n)}</a>' for p, n in crumbs]
            trail = f'<p class="crumbs">{" <span>/</span> ".join(parts)}</p>'
        return (f'<section class="hero hero-sm"><div class="wrap narrow">{trail}<h1>{title}</h1>'
                + (f'<p class="lead">{lead}</p>' if lead else "") + extra + "</div></section>")

    def layout(self, path: str, body: str, title: str, description: str, jsonld: list, noindex: bool, hero: str) -> str:
        site, a = self.cfg["site"], self.author
        canonical = self.abs(path)
        verification = self.cfg.get("seo", {}).get("google_site_verification")
        ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": site["name"], "url": self.url + "/",
               "description": site["description"], "inLanguage": site.get("language", "en"),
               "author": self.person(), "publisher": self.person()}] + jsonld
        nav = [("/#tools", "Tools"), ("/graveyard/", "Graveyard"), ("/changes/", "Changelog"), ("/blog/", "Blog"),
               ("/about/", "About")]
        nav_html = "".join(f'<a href="{self.href(p)}"{" aria-current=page" if p == path else ""}>{n}</a>' for p, n in nav)
        og = (f'<meta property="og:image" content="{self.abs("/assets/og.png")}">'
              if (ASSETS / "og.png").exists() else "")
        return f"""<!doctype html>
<html lang="{site.get('language', 'en')}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="author" content="{e(a['name'])}">
<meta name="theme-color" content="#0d1410">
{'<meta name="robots" content="noindex">' if noindex else '<meta name="robots" content="index, follow, max-image-preview:large">'}
{f'<meta name="google-site-verification" content="{e(verification)}">' if verification else ''}
<link rel="canonical" href="{canonical}">
<link rel="alternate" type="application/rss+xml" title="{e(site['name'])}" href="{self.abs('/feed.xml')}">
<link rel="icon" href="{self.href('/assets/favicon.svg')}" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="{self.href('/assets/style.css')}">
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
<a class="brand" href="{self.href('/')}"><span class="mark" aria-hidden="true">$0</span><span>{e(site['name'])}</span></a>
<div class="links">{nav_html}</div>
<a class="gh" href="https://github.com/{site['repo']}">{GITHUB_ICON}<span>GitHub</span></a>
</nav></header>
{hero}
<main class="wrap">
{body}
</main>
<footer class="foot"><div class="wrap">
<div class="foot-grid">
<div><a class="brand" href="{self.href('/')}"><span class="mark" aria-hidden="true">$0</span><span>{e(site['name'])}</span></a>
<p>{e(site['tagline'])} Built and maintained by <a href="{self.href('/about/')}" rel="author">{e(a['name'])}</a>.</p></div>
<div><h4>Project</h4><a href="{self.href('/about/')}">How it works</a><a href="{self.href('/changes/')}">Changelog</a><a href="{self.href('/graveyard/')}">Graveyard</a><a href="{self.href('/blog/')}">Weekly reports</a></div>
<div><h4>Data</h4><a href="{self.href('/api/')}">JSON API</a><a href="{self.abs('/feed.xml')}">RSS feed</a><a href="https://github.com/{site['repo']}">Source on GitHub</a><a href="https://github.com/{site['repo']}/issues/new?template=suggest-tool.yml">Suggest a tool</a></div>
</div>
<p class="fine mono">Last check {e(stamp(self.stats['last_run']))} · Checked 4× a day · Data CC BY 4.0 · Runs on free tiers, costs $0</p>
</div></footer>
</body>
</html>
"""

    # --- building blocks ----------------------------------------------------------------------
    def status_tag(self, tool: dict, long: bool = False) -> str:
        st = self.st(tool)
        state = tool_state(st)
        text = STATE_TEXT[state]
        if state == "verified" and st.get("verified"):
            text = f"Verified {short_date(st['verified'])}" if long else "Verified"
        return f'<span class="status {state}"><i></i>{e(text)}</span>'

    def row(self, tool: dict) -> str:
        st = self.st(tool)
        state = tool_state(st)
        card = tool.get("card_required")
        search = " ".join([tool["name"], tool["description"], " ".join(tool.get("tags", [])),
                           self.cat_names.get(tool["category"], "")]).lower()
        return (f'<a class="row" href="{self.href("/tool/" + tool["slug"] + "/")}" data-search="{e(search)}" '
                f'data-card="{"yes" if card else "no"}" data-state="{state}">'
                f'<span class="r-name"><strong>{e(tool["name"])}</strong><small>{e(tool["description"])}</small></span>'
                f'<span class="r-free">{e(tool["free_tier"])}</span>'
                f'<span class="r-meta">{self.status_tag(tool)}'
                + ('<span class="tag">Card</span>' if card else "") + "</span></a>")

    def panel(self, cat: dict, tools: list[dict] | None = None, link: bool = True) -> str:
        tools = tools if tools is not None else cat["tools"]
        head = (f'<div class="panel-head"><h2 id="{cat["slug"]}">{e(cat["name"])}</h2>'
                f'<span class="count mono">{len(tools)}</span>'
                + (f'<a class="more" href="{self.href("/category/" + cat["slug"] + "/")}">Guide →</a>' if link else "")
                + "</div>")
        return f'<section class="panel group">{head}<div class="rows">{"".join(self.row(t) for t in tools)}</div></section>'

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
            items.append(f'<li><time class="mono">{e(ev["date"])}</time><span><a href="{self.href("/tool/" + ev["slug"] + "/")}">'
                         f'{e(ev["name"])}</a> <span class="ev {ev["type"]}">{EVENT_LABELS[ev["type"]]}</span>{detail}</span></li>')
            if limit and len(items) >= limit:
                break
        return f'<ul class="feed">{"".join(items)}</ul>' if items else ""

    # --- pages --------------------------------------------------------------------------------
    def home(self) -> None:
        s = self.stats
        chips = "".join(f'<a class="chip" href="#{c["slug"]}">{e(c["name"])} <span class="mono">{len(c["tools"])}</span></a>'
                        for c in self.categories)
        recent = self.change_list(self.changes[::-1], limit=6) or (
            '<p class="empty">No changes yet. When a free plan changes, it shows up here within hours.</p>')
        graves = "".join(f'<li><time class="mono">{e(g["date"][:7])}</time><span><strong>{e(g["name"])}</strong>'
                         f'<small>{e(g["what_happened"])}</small></span></li>' for g in self.graveyard[:4])
        hero = f"""
<section class="hero"><div class="wrap narrow center">
<p class="live mono"><i></i> Live · re-checked 4× a day · last check {e(stamp(s['last_run']))}</p>
<h1>Free developer tools,<br>verified every day.</h1>
<p class="lead">{s['tools']} free plans for hosting, databases, auth, email, AI APIs and more. A bot reads every tool's
plans page several times a day, so when a free tier shrinks or disappears, this list knows first.</p>
<div class="search"><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm10 2-4.3-4.3"/></svg>
<input id="q" type="search" placeholder="Search {s['tools']} tools: postgres, email, llm, hosting…" aria-label="Search tools" autocomplete="off"><kbd class="mono">/</kbd></div>
<div class="filters"><label><input type="checkbox" id="f-card"> No card needed</label><label><input type="checkbox" id="f-verified"> Verified only</label></div>
<dl class="stats">
<div><dt class="mono">Tools</dt><dd>{s['tools']}</dd></div>
<div><dt class="mono">Free plans verified</dt><dd>{s['verified']}</dd></div>
<div><dt class="mono">No card needed</dt><dd>{s['no_card']}</dd></div>
<div><dt class="mono">In the graveyard</dt><dd>{len(self.graveyard)}</dd></div>
</dl>
</div></section>"""
        body = f"""
<div class="two">
<section class="panel pad"><div class="panel-head"><h2>Latest changes</h2><a class="more" href="{self.href('/changes/')}">Changelog →</a></div>{recent}</section>
<section class="panel pad"><div class="panel-head"><h2>Recently removed</h2><a class="more" href="{self.href('/graveyard/')}">Graveyard →</a></div><ul class="feed">{graves}</ul></section>
</div>
<nav class="chips" id="tools" aria-label="Categories">{chips}</nav>
<p id="count" class="count-line mono" aria-live="polite"></p>
{''.join(self.panel(c) for c in self.categories)}
<p id="none" class="empty" hidden>No tools match. <a href="https://github.com/{self.cfg['site']['repo']}/issues/new?template=suggest-tool.yml">Suggest one →</a></p>
<script>
(()=>{{const q=document.getElementById('q'),fc=document.getElementById('f-card'),fv=document.getElementById('f-verified'),
rows=[...document.querySelectorAll('.row')],groups=[...document.querySelectorAll('.group')],count=document.getElementById('count'),
none=document.getElementById('none'),hide=[...document.querySelectorAll('.two,.chips')];
function run(){{const words=q.value.trim().toLowerCase().split(/\\s+/).filter(Boolean);let n=0;
rows.forEach(r=>{{const ok=words.every(w=>r.dataset.search.includes(w))&&(!fc.checked||r.dataset.card==='no')&&(!fv.checked||r.dataset.state==='verified');r.hidden=!ok;if(ok)n++}});
groups.forEach(g=>{{const vis=[...g.querySelectorAll('.row')].filter(r=>!r.hidden).length;g.hidden=!vis;g.querySelector('.count').textContent=vis}});
const active=words.length||fc.checked||fv.checked;hide.forEach(x=>x.hidden=active);count.textContent=active?n+' matching tools':'';none.hidden=n>0}}
[q,fc,fv].forEach(x=>x.addEventListener('input',run));
document.addEventListener('keydown',ev=>{{if(ev.key==='/'&&document.activeElement!==q){{ev.preventDefault();q.focus()}}}});}})();
</script>"""
        self.write("/", body, hero=hero,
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
        body = ((f'<div class="prose panel pad">{intro}</div>' if intro else "") + self.panel(cat, link=False)
                + (f'<div class="prose panel pad">{self._content_html(rest_md)}</div>' if rest_md.strip() else ""))
        self.write(f"/category/{cat['slug']}/", body, hero=hero, title=f"{title} | Free Dev Tools",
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
        detail = {
            "verified": f"{tool['name']} has a free plan: {tool['free_tier']}",
            "review": f"Our latest check could not find the free plan, so it is under review. Last listed: {tool['free_tier']}",
            "dead": f"The website was unreachable in recent checks. Last listed free plan: {tool['free_tier']}",
        }.get(state, f"{tool['name']} lists a free plan: {tool['free_tier']}")
        card = {True: "Yes, a credit card is required to sign up.", False: "No credit card is needed.",
                None: "Not stated."}[tool.get("card_required")]
        history = [c for c in self.changes if c.get("slug") == tool["slug"]][::-1]
        alts = [t for t in cat["tools"] if t["slug"] != tool["slug"]][:6]
        evidence = (st.get("flag") or {}).get("checks", [{}])[-1].get("evidence")
        rows = [("Free plan", e(tool["free_tier"])), ("Credit card", e(card)),
                ("Status", self.status_tag(tool, long=True)),
                ("Last checked", f'<span class="mono">{e(stamp(st.get("checked")))}</span>'),
                ("Category", f'<a href="{self.href("/category/" + cat["slug"] + "/")}">{e(cat["name"])}</a>'),
                ("Website", f'<a href="{e(tool["url"])}" rel="nofollow noopener">{e(tool["url"].split("//")[1].rstrip("/"))}</a>'),
                ("Plans page", f'<a href="{e(tool["pricing_url"])}" rel="nofollow noopener">{e(tool["pricing_url"].split("//")[1].rstrip("/"))}</a>')]
        if tool.get("tags"):
            rows.append(("Tags", " ".join(f'<span class="tag">{e(t)}</span>' for t in tool["tags"])))
        facts = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in rows)
        title = f"Is {tool['name']} free? Free plan limits ({month})"
        hero = self.page_hero(f"Is {e(tool['name'])} free?", e(tool["description"]),
                              [("/", "Free Dev Tools"), (f"/category/{cat['slug']}/", cat["name"])])
        alt_cat = {**cat, "name": f"Free alternatives to {tool['name']}"}
        body = f"""
<section class="answer {state}"><p class="verdict">{e(short)}.</p><p>{e(detail)}</p>{f'<blockquote>“{e(evidence)}”</blockquote>' if evidence else ''}</section>
<section class="panel pad"><dl class="facts">{facts}</dl></section>
<section class="panel pad"><div class="panel-head"><h2>Change history</h2></div>
{self.change_list(history) or '<p class="empty">No changes recorded since this tool was added.</p>'}</section>
{self.panel(alt_cat, alts, link=False) if alts else ''}
<p class="note">How we verify: a bot opens the plans page above several times a day, keeps the lines about plans and limits,
and checks them against this listing. AI answers only count when they quote the page word for word.
<a href="{self.href('/about/')}">Read about the method →</a></p>"""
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
        self.write(f"/tool/{tool['slug']}/", body, hero=hero, title=f"{title} | Free Dev Tools",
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
