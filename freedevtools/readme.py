"""Generate README.md from the catalog and live status."""
from __future__ import annotations

from urllib.parse import quote

from .catalog import ROOT, load_changes, load_graveyard
from .content import EVENT_LABELS
from .view import STATE_LABEL, short_date, summary, tool_state


def _cell(text: str) -> str:
    return " ".join(str(text).replace("|", "\\|").split())


def build(categories: list[dict], status: dict, cfg: dict) -> str:
    site, repo, author = cfg["site"], cfg["site"]["repo"], cfg["author"]
    s = summary(categories, status)
    badge = lambda label, msg, color: (f"![{label}](https://img.shields.io/badge/"
                                       f"{quote(label)}-{quote(str(msg))}-{color})")
    out = [
        f"# {site['name']}",
        "",
        f"**{site['tagline']}** A curated list of free plans for developers, re-checked automatically "
        "several times a day by a GitHub Actions bot. When a free plan changes or disappears, the list "
        "updates itself and the change is logged.",
        "",
        " ".join([
            badge("tools", s["tools"], "2ea44f"),
            badge("verified free", s["verified"], "2ea44f"),
            badge("checked", "6× a day", "0969da"),
            f"[![update](https://github.com/{repo}/actions/workflows/update.yml/badge.svg)]"
            f"(https://github.com/{repo}/actions/workflows/update.yml)",
            badge("cost", "$0", "6e7781"),
        ]),
        "",
        f"🌐 **Website with search:** [{site['url'].removeprefix('https://')}]({site['url']}/) · "
        f"📰 [Changelog]({site['url']}/changes/) · 🪦 [Free Tier Graveyard]({site['url']}/graveyard/) · "
        f"📡 [RSS]({site['url']}/feed.xml) · 🔌 [JSON API]({site['url']}/api/)",
        "",
        f"Built and maintained by **[{author['name']}]({author['url']})** "
        f"([@{author['github']}](https://github.com/{author['github']})).",
        "",
        "## Status legend",
        "",
        " · ".join(f"{icon} {label}" for icon, label in STATE_LABEL.values()),
        "",
        f"Last check: **{short_date(s['last_run']) or 'not yet run'}** · {s['verified']} of {s['tools']} "
        f"free plans verified against the tool's own plans page · {s['no_card']} need no credit card.",
        "",
        "## Contents",
        "",
    ]
    for cat in categories:
        out.append(f"- [{cat.get('emoji', '')} {cat['name']}](#{cat['slug']}) ({len(cat['tools'])})")
    out += ["- [🪦 Free Tier Graveyard](#-free-tier-graveyard)", "- [Recent changes](#recent-changes)",
            "- [How it works](#how-it-works)", "- [Contributing](#contributing)", ""]

    for cat in categories:
        out += [f'<a id="{cat["slug"]}"></a>', "", f"## {cat.get('emoji', '')} {cat['name']}", "",
                cat["description"], "", "| Tool | Free plan | Card | Status |", "|---|---|:---:|---|"]
        for t in cat["tools"]:
            st = status["tools"].get(t["slug"], {})
            state = tool_state(st)
            icon = STATE_LABEL[state][0]
            when = short_date(st.get("verified")) if state == "verified" else STATE_LABEL[state][1]
            card = {True: "💳", False: "No"}.get(t.get("card_required"), "?")
            out.append(f"| [{_cell(t['name'])}]({site['url']}/tool/{t['slug']}/) | {_cell(t['free_tier'])} "
                       f"| {card} | {icon} {when} |")
        out.append("")

    out += ["## 🪦 Free Tier Graveyard", "", "Free plans that were removed or shut down.", ""]
    for g in load_graveyard()[:15]:
        alts = ", ".join(g.get("alternatives") or [])
        out.append(f"- **{g['name']}** ({g['date']}): {g['what_happened']}" + (f" Try instead: {alts}." if alts else ""))
    out += ["", f"[Full graveyard →]({site['url']}/graveyard/)", "", "## Recent changes", ""]
    changes = [e for e in load_changes() if e["type"] in EVENT_LABELS][-12:][::-1]
    if changes:
        for e in changes:
            out.append(f"- {e['date']} · **{e['name']}**: {EVENT_LABELS[e['type']]}"
                       + (f" → {e['new']}" if e.get("new") else ""))
    else:
        out.append("No changes recorded yet. The bot logs every change here.")
    out += [
        "", f"[Full changelog →]({site['url']}/changes/)", "",
        "## How it works", "",
        "1. **Every hour** a scheduled GitHub Actions run checks a quarter of the list, so every tool is "
        "re-read every 4 hours (6 times a day).",
        "2. It opens each tool's website and plans page, keeps only the lines about plans and limits, and "
        "compares them with the last snapshot in [`data/snapshots/`](data/snapshots/).",
        "3. When something changed (or a tool was never verified), an AI model reads the page and answers "
        "*does the free plan we list still match?* It must quote the page word for word; answers whose "
        "quote is not on the page are thrown away.",
        "4. Corrections are applied automatically. A removal needs **two checks on different days** before a "
        "tool moves to the Graveyard, and an issue is opened in the meantime.",
        "5. The README, website, RSS feed and JSON API are rebuilt and committed. Every change is logged in "
        "[`data/changes.jsonl`](data/changes.jsonl).",
        "",
        "Everything runs on free tiers: GitHub Actions and Pages, plus free AI APIs (Groq, Gemini, "
        "OpenRouter free models) with a strict daily budget and a template fallback.",
        "",
        "## Contributing", "",
        f"Know a free tool that belongs here? [Suggest it](https://github.com/{repo}/issues/new?template=suggest-tool.yml) "
        "through the issue form. The bot checks the link and the free plan and opens a pull request for you. "
        "You can also edit the YAML files in [`data/tools/`](data/tools/) directly.",
        "",
        "Rules: the tool must have a free plan that does not expire (no time-limited trials), be useful to "
        "developers, and have a public page that describes the free plan.",
        "",
        "## License", "",
        f"Code: MIT. Data (the list): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). "
        f"Please credit **Free Dev Tools by {author['name']}** with a link when you reuse the data.",
        "",
        "<!-- This file is generated by `python -m freedevtools build`. Edit data/tools/*.yml instead. -->",
        "",
    ]
    return "\n".join(out)


def write(categories: list[dict], status: dict, cfg: dict) -> None:
    (ROOT / "README.md").write_text(build(categories, status, cfg))
