"""Scheduled writing: a weekly report every Monday, one refreshed category guide per day, and
"X vs Y" free plan comparisons (a few per day, one per run).

Facts (lists, numbers, names) are always generated from data. AI only writes the short prose
around them, and every piece has a template fallback so nothing breaks without AI.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

import yaml

from .ai import AI
from .catalog import CONTENT, DATA, load_changes, parse_iso
from .markdown import split_front_matter

BLOG = CONTENT / "blog"
GUIDES = CONTENT / "guides"
COMPARE = CONTENT / "compare"
SNAPSHOTS = DATA / "snapshots"

EVENT_LABELS = {
    "reduced": "Free plan reduced", "improved": "Free plan improved", "updated": "Free plan updated",
    "corrected": "Listing corrected", "flagged": "Possible removal (under review)",
    "removed": "Moved to the Graveyard", "added": "New tool added", "link_dead": "Website unreachable",
    "link_recovered": "Website back online", "flag_cleared": "Alert cleared (still free)",
}

WRITER_SYSTEM = (
    "You write short, factual, friendly copy for Free Dev Tools, a list of free developer tools "
    "that is verified automatically every day. Use only the facts provided. Do not invent numbers, "
    "tools, dates or quotes. No hype, no emojis, no headings. Plain sentences.")


def _write(path, meta: dict, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    front = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    path.write_text(f"---\n{front}\n---\n\n{body.strip()}\n")


def _ai_paragraph(ai: AI, prompt: str, max_chars: int = 900) -> str | None:
    if not ai.available():
        return None
    text, _ = ai.chat(WRITER_SYSTEM, prompt, max_tokens=500, want_json=False)
    if not isinstance(text, str):
        return None
    text = " ".join(text.replace("#", "").split())
    if len(text) < 80:
        return None
    if len(text) > max_chars:
        cut = text[:max_chars].rsplit(". ", 1)[0]
        text = cut + "."
    return text


# --- weekly report ---------------------------------------------------------------------------

def weekly_due(now: datetime) -> str | None:
    """Return the report date (this week's Monday) if the report is due and not yet written."""
    monday = (now - timedelta(days=now.weekday())).strftime("%Y-%m-%d")
    if (BLOG / f"{monday}-weekly-report.md").exists():
        return None
    return monday


def write_weekly(categories: list[dict], status: dict, ai: AI, now: datetime) -> str | None:
    monday = weekly_due(now)
    first = parse_iso(status.get("meta", {}).get("first_run"))
    if not monday or not first or (now - first).days < 6:
        return None  # wait for a week of data before the first report
    since = now - timedelta(days=7)
    events = [e for e in load_changes() if (parse_iso(e.get("time")) or now) >= since]
    tools = [t for c in categories for t in c["tools"]]
    verified = sum(1 for t in tools if status["tools"].get(t["slug"], {}).get("verified"))
    by_type: dict[str, list[dict]] = {}
    for e in events:
        by_type.setdefault(e["type"], []).append(e)

    facts = [f"{len(tools)} tools tracked across {len(categories)} categories",
             f"{verified} tools have a verified free plan"]
    for kind, evs in by_type.items():
        facts.append(f"{EVENT_LABELS.get(kind, kind)}: " + ", ".join(e["name"] for e in evs[:8]))
    intro = _ai_paragraph(ai, "Write a 2-3 sentence intro for this week's report on free developer tools. "
                              "Facts:\n- " + "\n- ".join(facts)) or (
        f"This week the bot re-checked all {len(tools)} tools in the list. "
        f"{verified} now have a verified free plan, and {len(events)} changes were recorded.")

    lines = [intro, ""]
    order = ["removed", "reduced", "flagged", "improved", "added", "updated", "corrected", "link_dead",
             "link_recovered", "flag_cleared"]
    for kind in order:
        evs = by_type.get(kind)
        if not evs:
            continue
        lines.append(f"## {EVENT_LABELS[kind]}")
        for e in evs[:30]:
            detail = ""
            if e.get("new"):
                detail = f": now *{e['new']}*"
            elif e.get("evidence"):
                detail = f": \"{e['evidence']}\""
            lines.append(f"- [{e['name']}](/tool/{e['slug']}/){detail}")
        lines.append("")
    if not events:
        lines += ["## No changes", "Every free plan we could read looked the same as last week.", ""]
    lines += ["## How this report is made",
              "A GitHub Actions bot visits every tool several times a day, reads its plans page and "
              "checks that the free plan still matches the list. Removals only count after two checks "
              "on different days agree."]
    title = f"Free dev tools weekly report: {monday}"
    _write(BLOG / f"{monday}-weekly-report.md",
           {"title": title, "date": monday, "kind": "weekly",
            "description": f"What changed in free plans for developer tools in the week of {monday}."},
           "\n".join(lines))
    return title


# --- category guides -------------------------------------------------------------------------

def guide_due(categories: list[dict], now: datetime) -> dict | None:
    """Pick the category whose guide is missing or oldest, at most one new guide per day."""
    today = now.strftime("%Y-%m-%d")
    oldest, oldest_date = None, "9999"
    for cat in categories:
        path = GUIDES / f"{cat['slug']}.md"
        if not path.exists():
            return cat
        meta, _ = split_front_matter(path.read_text())
        updated = str(meta.get("updated", ""))
        if updated == today:
            return None  # already wrote one today
        if updated < oldest_date:
            oldest, oldest_date = cat, updated
    if oldest and (now - datetime.strptime(oldest_date, "%Y-%m-%d").replace(tzinfo=now.tzinfo)).days >= 14:
        return oldest
    return None


def write_guide(categories: list[dict], status: dict, ai: AI, now: datetime) -> str | None:
    if not ai.available():
        return None  # guides are only worth publishing with real writing; the page falls back to the description
    cat = guide_due(categories, now)
    if not cat:
        return None
    today = now.strftime("%Y-%m-%d")
    month = now.strftime("%B %Y")
    tools = cat["tools"]
    no_card = [t["name"] for t in tools if t.get("card_required") is False]
    facts = "\n".join(f"- {t['name']}: {t['description']} Free plan: {t['free_tier']}" for t in tools)
    intro = _ai_paragraph(
        ai, f"Write a 3-4 sentence introduction for a guide called 'Best free {cat['name'].lower()} "
            f"for developers ({month})'. Explain what these tools are for and what to look at when "
            f"choosing one. Mention two or three tools by name. Facts:\n{facts}", max_chars=1100) or (
        f"{cat['description']} This guide lists {len(tools)} options with a free plan, "
        f"re-checked automatically every day so the limits you see are current.")
    tips = _ai_paragraph(
        ai, f"In 2-3 sentences, give practical advice on choosing between these free "
            f"{cat['name'].lower()} options, for example which suits hobby projects and which needs a card. "
            f"Facts:\n{facts}", max_chars=800) or (
        "Check whether a card is required, what happens when you hit a limit, and whether idle "
        "projects get paused. Those three details matter more than the headline numbers.")
    body = [intro, "", "## How to choose", tips, ""]
    if no_card:
        body += ["## No credit card needed", ", ".join(no_card) + ".", ""]
    title = f"Best free {cat['name'].lower()} for developers ({month})"
    _write(GUIDES / f"{cat['slug']}.md",
           {"title": title, "category": cat["slug"], "updated": today,
            "description": f"{len(tools)} free {cat['name'].lower()} options with verified free plans, "
                           f"checked daily. Updated {month}."},
           "\n".join(body))
    return title


# --- "X vs Y" comparisons --------------------------------------------------------------------
# Only tools whose free plan is verified or link-checked are compared, and only within a category.
# The table is generated from data. The AI writes three short paragraphs; every number in them must
# appear in the facts it was given (listing + the latest plans-page snapshot), otherwise nothing is published.

COMPARE_TOP = 8          # compare among the first N tools of each category (the list is ordered by usefulness)


def snapshot_lines(slug: str, limit: int = 30) -> list[str]:
    path = SNAPSHOTS / f"{slug}.txt"
    if not path.exists():
        return []
    lines = [ln.strip() for ln in path.read_text().splitlines()[1:] if 6 <= len(ln.strip()) <= 140]
    return [ln for ln in lines if re.search(r"\d|free", ln, re.I)][:limit]


UNITS = {"kb", "mb", "gb", "tb", "kib", "mib", "gib", "tib", "k", "m", "ms", "s", "sec", "second", "min", "minute",
         "h", "hr", "hour", "day", "week", "month", "year", "%", "gb-hour", "vcpu", "cpu", "project", "site", "seat",
         "user", "request", "build", "credit", "email", "token", "invocation", "repo", "app", "member"}
TOKEN = re.compile(r"(?<![a-z\d])\d[\d,]*(?:\.\d+)?|[a-z%][a-z-]*", re.I)  # "Auth0" is a name, not a number
HYPHENS = str.maketrans({"\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u00a0": " "})


def _unit(word: str | None) -> str:
    word = (word or "").lower()
    if len(word) > 3 and word.endswith("s"):
        word = word[:-1]  # hours -> hour, users -> user
    return word if word in UNITS else ""


def _quantities(text: str, reach: int = 1) -> set[tuple[str, str]]:
    """(number, unit) pairs. A unit counts when it is one of the next `reach` words after the number."""
    tokens = TOKEN.findall(text.translate(HYPHENS))
    out = set()
    for i, tok in enumerate(tokens):
        if not tok[0].isdigit():
            continue
        n = tok.replace(",", "").rstrip(".")
        out.add((n, ""))
        for nxt in tokens[i + 1:i + 1 + reach]:
            if nxt[0].isdigit():
                break
            if _unit(nxt):
                out.add((n, _unit(nxt)))
    return out


def grounded(text: str, facts: str) -> bool:
    """True when every number in `text`, with its unit (GB, hours, users...), also appears in `facts`.
    "1 GB" is rejected when the facts only say "1 week"; a bare number only needs the number."""
    known = _quantities(facts, reach=4)  # facts may say "50,000 monthly active users"
    for n, unit in _quantities(text):
        if (n, unit) not in known:
            return False
    return True


def compare_slug(a: dict, b: dict) -> str:
    return f"{a['slug']}-vs-{b['slug']}"


def compare_candidates(categories: list[dict], status: dict) -> list[tuple[dict, dict, dict]]:
    """Unwritten pairs, round-robin across categories so every category gets comparisons early."""
    per_cat = []
    for cat in categories:
        ok = [t for t in cat["tools"]
              if not (status["tools"].get(t["slug"], {}).get("flag") or status["tools"].get(t["slug"], {}).get("dead"))][:COMPARE_TOP]
        pairs = [(cat, a, b) for i, a in enumerate(ok) for b in ok[i + 1:]
                 if not (COMPARE / f"{compare_slug(a, b)}.md").exists()
                 and not (COMPARE / f"{compare_slug(b, a)}.md").exists()]
        written = len(ok) * (len(ok) - 1) // 2 - len(pairs)
        per_cat.append((written, len(per_cat), pairs))
    per_cat = [pairs for _, _, pairs in sorted(per_cat)]  # least-covered categories first
    out = []
    while any(per_cat):
        for pairs in per_cat:
            if pairs:
                out.append(pairs.pop(0))
    return out


def compares_today(now: datetime) -> int:
    today = now.strftime("%Y-%m-%d")
    if not COMPARE.exists():
        return 0
    return sum(1 for p in COMPARE.glob("*.md") if f"date: '{today}'" in p.read_text()[:400]
               or f"date: {today}" in p.read_text()[:400])


def _facts(tool: dict, status: dict) -> str:
    st = status["tools"].get(tool["slug"], {})
    card = {True: "credit card required", False: "no credit card needed", None: "card requirement not stated"}[tool.get("card_required")]
    lines = [f"{tool['name']}: {tool['description']}", f"Free plan (our listing): {tool['free_tier']}", f"Sign-up: {card}"]
    if st.get("verified"):
        lines.append(f"Free plan verified against the plans page on {st['verified'][:10]}")
    snap = snapshot_lines(tool["slug"])
    if snap:
        lines.append("Lines from the plans page:\n  " + "\n  ".join(snap))
    return "\n".join(lines)


def write_compare(categories: list[dict], status: dict, ai: AI, now: datetime, per_day: int = 8) -> str | None:
    if not ai.available() or compares_today(now) >= per_day:
        return None
    for cat, a, b in compare_candidates(categories, status)[:3]:  # a rejected draft lets the next pair try
        facts = _facts(a, status) + "\n\n" + _facts(b, status)
        reply, _ = ai.chat(
            WRITER_SYSTEM,
            f"Compare the free plans of {a['name']} and {b['name']} ({cat['name']}). Reply as JSON with keys "
            f'"summary" (2-3 sentences: how the two free plans differ), "pick_a" (1-2 sentences: who should '
            f'pick {a["name"]}), "pick_b" (1-2 sentences: who should pick {b["name"]}). Only use numbers that '
            f"appear in the facts, exactly as written. Every claim must follow from the facts; never contradict them "
            f"(for example, do not call a service always-on if the facts say it sleeps). If a fact is missing, leave it "
            f"out instead of guessing.\n\nFacts:\n{facts}",
            max_tokens=700)
        if not isinstance(reply, dict):
            continue
        parts = [" ".join(str(reply.get(k, "")).replace("#", "").split()) for k in ("summary", "pick_a", "pick_b")]
        if any(len(p) < 40 for p in parts) or not all(grounded(p, facts) for p in parts):
            continue  # too thin or a number that is not in the facts: publish nothing for this pair
        today = now.strftime("%Y-%m-%d")
        title = f"{a['name']} vs {b['name']}: free plans compared"
        body = [parts[0], "", f"## Choose {a['name']} if", parts[1], "", f"## Choose {b['name']} if", parts[2]]
        _write(COMPARE / f"{compare_slug(a, b)}.md",
               {"title": title, "date": today, "category": cat["slug"], "a": a["slug"], "b": b["slug"],
                "description": f"{a['name']} vs {b['name']} free tier: limits, credit card and which to pick, "
                               f"checked against both plans pages."},
               "\n".join(body))
        return title
    return None


def run(categories: list[dict], status: dict, ai: AI, now: datetime, compares_per_day: int = 8) -> list[str]:
    written = []
    for fn in (write_weekly, write_guide):
        title = fn(categories, status, ai, now)
        if title:
            written.append(title)
    title = write_compare(categories, status, ai, now, compares_per_day)
    if title:
        written.append(title)
    return written
