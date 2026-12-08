"""Load, validate and save the tool catalog (data/tools/*.yml) and shared state files."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TOOLS_DIR = DATA / "tools"
SNAPSHOTS = DATA / "snapshots"
STATUS_FILE = DATA / "status.json"
CHANGES_FILE = DATA / "changes.jsonl"
GRAVEYARD_FILE = DATA / "graveyard.yml"
CONFIG_FILE = DATA / "config.yml"
CONTENT = ROOT / "content"

REQUIRED = ("name", "url", "description", "free_tier")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or now_utc()).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def slugify(text: str) -> str:
    text = text.lower().replace("&", " and ").replace("+", " plus ")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")


def domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def load_config() -> dict:
    return yaml.safe_load(CONFIG_FILE.read_text())


class CatalogError(ValueError):
    pass


def load_catalog() -> list[dict]:
    """Return categories, each with a list of tools. Every tool gets slug and category keys."""
    categories = []
    for path in sorted(TOOLS_DIR.glob("*.yml")):
        doc = yaml.safe_load(path.read_text()) or {}
        cat = dict(doc.get("category") or {})
        cat["file"] = path.name
        tools = []
        for raw in doc.get("tools") or []:
            tool = dict(raw)
            tool["slug"] = slugify(tool.get("name") or "")
            tool["category"] = cat.get("slug")
            tool["pricing_url"] = tool.get("pricing_url") or tool.get("url")
            if tool.get("tags") is None:
                tool["tags"] = []
            tool.setdefault("card_required", None)
            tools.append(tool)
        cat["tools"] = tools
        categories.append(cat)
    order = (load_config().get("category_order") or []) if CONFIG_FILE.exists() else []
    rank = {slug: i for i, slug in enumerate(order)}
    categories.sort(key=lambda c: (rank.get(c.get("slug"), len(rank)), c.get("slug") or ""))
    return categories


def all_tools(categories: list[dict]) -> list[dict]:
    return [t for c in categories for t in c["tools"]]


def validate(categories: list[dict]) -> list[str]:
    """Return a list of human-readable problems. Empty list means the catalog is valid."""
    problems = []
    seen_slugs: dict[str, str] = {}
    seen_cats = set()
    for cat in categories:
        where = cat["file"]
        for key in ("slug", "name", "description"):
            if not cat.get(key):
                problems.append(f"{where}: category is missing '{key}'")
        if cat.get("slug") in seen_cats:
            problems.append(f"{where}: duplicate category slug {cat.get('slug')}")
        seen_cats.add(cat.get("slug"))
        if cat.get("slug") and where != f"{cat['slug']}.yml":
            problems.append(f"{where}: file name should be {cat['slug']}.yml")
        for tool in cat["tools"]:
            label = f"{where}: {tool.get('name', '?')}"
            for key in REQUIRED:
                if not tool.get(key):
                    problems.append(f"{label}: missing '{key}'")
            slug = tool["slug"] if "slug" in tool else slugify(tool.get("name") or "")
            if not slug:
                problems.append(f"{label}: name produces an empty slug")
            for key in ("url", "pricing_url"):
                value = tool.get(key)
                if not value:
                    if key == "pricing_url":
                        problems.append(f"{label}: missing 'pricing_url'")
                elif not isinstance(value, str) or not value.startswith("https://"):
                    problems.append(f"{label}: {key} must start with https://")
            if tool.get("card_required") not in (True, False, None):
                problems.append(f"{label}: card_required must be true, false or empty")
            tags = tool.get("tags")
            if tags is not None and (not isinstance(tags, list) or not all(isinstance(t, str) for t in tags)):
                problems.append(f"{label}: tags must be a list of strings")
            desc = tool.get("description")
            if isinstance(desc, str) and len(desc) > 200:
                problems.append(f"{label}: description is longer than 200 characters")
            ft = tool.get("free_tier")
            if isinstance(ft, str) and len(ft) > 300:
                problems.append(f"{label}: free_tier is longer than 300 characters")
            if slug:
                if slug in seen_slugs:
                    problems.append(f"{label}: duplicate tool (also in {seen_slugs[slug]})")
                seen_slugs[slug] = where
    return problems


# --- writing back to YAML (used when the bot updates a free tier or adds a tool) ---

class _Dumper(yaml.SafeDumper):
    pass


def _str_presenter(dumper, data):
    style = '"' if (":" in data or data.strip() != data or data[:1] in "[{&*!|>%@`'\"#") else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_Dumper.add_representer(str, _str_presenter)

TOOL_KEYS = ("name", "url", "pricing_url", "description", "free_tier", "card_required", "tags")


def save_category(cat: dict) -> None:
    doc = {
        "category": {k: cat[k] for k in ("slug", "name", "emoji", "description") if k in cat},
        "tools": [{k: t[k] for k in TOOL_KEYS if k in t and t[k] is not None} for t in cat["tools"]],
    }
    text = yaml.dump(doc, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=1000)
    (TOOLS_DIR / cat["file"]).write_text(text)


# --- state files ---

def load_status() -> dict:
    if STATUS_FILE.exists():
        return json.loads(STATUS_FILE.read_text())
    return {"tools": {}, "meta": {}}


def save_status(status: dict) -> None:
    status["tools"] = dict(sorted(status["tools"].items()))
    STATUS_FILE.write_text(json.dumps(status, indent=1, ensure_ascii=False, sort_keys=False) + "\n")


def append_changes(events: list[dict]) -> None:
    if not events:
        return
    with CHANGES_FILE.open("a") as fh:
        for ev in events:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")


def load_changes() -> list[dict]:
    if not CHANGES_FILE.exists():
        return []
    return [json.loads(line) for line in CHANGES_FILE.read_text().splitlines() if line.strip()]


def load_graveyard() -> list[dict]:
    if not GRAVEYARD_FILE.exists():
        return []
    return (yaml.safe_load(GRAVEYARD_FILE.read_text()) or {}).get("entries") or []


def save_graveyard(entries: list[dict]) -> None:
    header = ("# Free tiers that were removed or ended. New entries are added automatically\n"
              "# once a removal is confirmed by two independent checks on different days.\n")
    entries = sorted(entries, key=lambda e: e.get("date", ""), reverse=True)
    GRAVEYARD_FILE.write_text(header + yaml.dump({"entries": entries}, Dumper=_Dumper, sort_keys=False,
                                                 allow_unicode=True, width=1000))
