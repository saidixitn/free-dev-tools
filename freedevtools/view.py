"""Shared presentation helpers used by both the README and the website."""
from __future__ import annotations

from datetime import datetime

from .catalog import now_utc, parse_iso


def tool_state(st: dict | None) -> str:
    """One of: verified, review, dead, link_ok, pending."""
    st = st or {}
    if st.get("flag"):
        return "review"
    if st.get("link") == "dead":
        return "dead"
    if st.get("verified"):
        return "verified"
    if st.get("checked"):
        return "link_ok"
    return "pending"


STATE_LABEL = {
    "verified": ("✅", "Verified free"),
    "review": ("⚠️", "Under review"),
    "dead": ("❌", "Website unreachable"),
    "link_ok": ("🔗", "Link checked, free plan not yet verified"),
    "pending": ("⏳", "Waiting for first check"),
}


def short_date(value: str | None) -> str:
    dt = parse_iso(value) if value and "T" in value else (
        datetime.strptime(value, "%Y-%m-%d") if value else None)
    return dt.strftime("%b %-d, %Y") if dt else ""


def stamp(value: str | None) -> str:
    """Absolute UTC time for static pages (relative times would go stale between builds)."""
    dt = parse_iso(value)
    return dt.strftime("%b %-d, %Y %H:%M UTC") if dt else "not yet"


def ago(value: str | None) -> str:
    dt = parse_iso(value)
    if not dt:
        return "never"
    secs = (now_utc() - dt).total_seconds()
    if secs < 3600:
        return f"{max(1, int(secs // 60))} min ago"
    if secs < 86400:
        return f"{int(secs // 3600)} h ago"
    return f"{int(secs // 86400)} d ago"


def summary(categories: list[dict], status: dict) -> dict:
    tools = [t for c in categories for t in c["tools"]]
    states = [tool_state(status["tools"].get(t["slug"])) for t in tools]
    return {
        "tools": len(tools),
        "categories": len(categories),
        "verified": states.count("verified"),
        "review": states.count("review"),
        "dead": states.count("dead"),
        "links_ok": sum(1 for t in tools if status["tools"].get(t["slug"], {}).get("link") in ("ok", "moved", "blocked")),
        "no_card": sum(1 for t in tools if t.get("card_required") is False),
        "last_run": status.get("meta", {}).get("last_run"),
    }
