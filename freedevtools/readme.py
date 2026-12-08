"""Generate README.md from the catalog and live status."""
from __future__ import annotations

from urllib.parse import quote

from .catalog import ROOT, load_changes, load_graveyard
from .content import EVENT_LABELS
from .view import STATE_LABEL, short_date, summary, tool_state


def _cell(text: str) -> str:
    return " ".join(str(text).replace("|", "\\|").split())


def _check_frequency(cfg: dict) -> tuple[str, str, str, int, str]:
    checks = cfg.get("checks", {})
    shards = max(1, int(checks.get("shards", 4)))
    every = max(1, int(checks.get("every_hours", max(1, 24 // shards))))
    every_label = "Every hour" if every == 1 else f"Every {every} hours"
    share = {1: "the entire list", 2: "half of the list", 3: "a third of the list",
             4: "a quarter of the list"}.get(shards, f"1/{shards} of the list")
    tool_hours = every * shards
    per_day = 24 / tool_hours
    if per_day >= 1:
        n_str = str(int(per_day)) if per_day.is_integer() else f"{per_day:.1f}".rstrip("0").rstrip(".")
        badge_msg = f"{n_str}× a day"
        times_str = f"{n_str} time{'s' if n_str != '1' else ''} a day"
    else:
        days = tool_hours / 24
        d_str = str(int(days)) if days.is_integer() else f"{days:.1f}".rstrip("0").rstrip(".")
        badge_msg = f"every {d_str}d"
        times_str = f"every {d_str} day{'s' if d_str != '1' else ''}"
    return badge_msg, every_label, share, tool_hours, times_str


def build(categories: list[dict], status: dict, cfg: dict) -> str:
    site, author = cfg["site"], cfg["author"]
    s = summary(categories, status)
    badge_msg, every_label, share, tool_hours, times_str = _check_frequency(cfg)
    badge = lambda label, msg, color: (f"![{label}](https://img.shields.io/badge/"
                                       f"{quote(label)}-{quote(str(msg))}-{color})")
    out = [
        f"# {site['name']}",
        "",
        f"**{site['tagline']}** A curated directory of free plans for developers, re-checked automatically "
        "several times a day against each tool's official pricing page. When a free plan changes or "
        "disappears, the directory updates and logs the change.",
        "",
        " ".join([
            badge("tools", s["tools"], "2ea44f"),
            badge("verified free", s["verified"], "2ea44f"),
            badge("checked", badge_msg, "0969da"),
        ]),
        "",
        f"🌐 **Website with search:** [{site['url'].removeprefix('https://')}]({site['url']}/) · "
        f"📰 [Changelog]({site['url']}/changes/) · 🪦 [Free Tier Graveyard]({site['url']}/graveyard/) · "
        f"🧭 [Comparisons]({site['url']}/compare/) · 📡 [RSS]({site['url']}/feed.xml)",
        "",
        f"Built and maintained by **[{author['name']}]({author['url']})**.",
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
            "- [How verification works](#how-verification-works)", "- [Listing standards](#listing-standards)", ""]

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
        out.append("No changes recorded yet. Plan updates and removals appear here as they are verified.")
    out += [
        "", f"[Full changelog →]({site['url']}/changes/)", "",
        "## How verification works", "",
        f"1. **{every_label}** an automated check reviews {share}, so every listed tool is "
        f"re-checked every {tool_hours} hours ({times_str}).",
        "2. Each tool's official website and pricing page are inspected for updates to free-tier limits, "
        "credit card requirements, or plan availability.",
        "3. Any detected change must be backed by verbatim wording from the official pricing page before "
        "the listing is updated.",
        "4. Plan removals require **two separate checks on different days** before a tool is moved to "
        f"the [Free Tier Graveyard]({site['url']}/graveyard/).",
        f"5. Updated listings, comparisons, the [Changelog]({site['url']}/changes/), and the "
        f"[RSS feed]({site['url']}/feed.xml) are published on [{site['url'].removeprefix('https://')}]({site['url']}/).",
        "",
        "## Listing standards", "",
        "Every entry in the directory must offer a permanent free plan (no time-limited trials), serve "
        "developers directly, and document its free tier on a public pricing or plans page.",
        "",
    ]
    return "\n".join(out)


def write(categories: list[dict], status: dict, cfg: dict) -> None:
    (ROOT / "README.md").write_text(build(categories, status, cfg))
