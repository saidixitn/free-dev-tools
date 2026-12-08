"""Process a "Suggest a tool" issue: validate, verify the free plan, open (and optionally merge) a PR.

All issue content arrives through environment variables and is treated as untrusted data:
it is never interpolated into shell commands, and AI output is validated before use.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlparse

from .ai import AI
from .catalog import all_tools, domain, load_catalog, load_config, save_category, slugify, validate
from .extract import evidence_in
from .watch import fetch_tool

SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "rebrand.ly", "cutt.ly"}
MIN_ACCOUNT_DAYS = 30
AUTO_MERGE_CONF = 0.85

SYSTEM = ("You review suggestions for a public list of free developer tools. Use only the page text provided. "
          "Reply with one JSON object and nothing else.")

PROMPT = """Suggested tool: {name}
Website: {url}
The person who suggested it says the free plan is: "{claim}"
Allowed categories: {categories}

Text of the tool's plans page ({plan_url}):
---
{page}
---

Return JSON with exactly these keys:
{{
  "has_free_plan": true or false (a free plan that does not expire; time-limited trials do not count),
  "is_developer_tool": true or false,
  "free_tier": "one sentence summary of the free plan from the page, max 250 characters",
  "description": "one neutral sentence describing what the tool is, max 150 characters",
  "category": "one of the allowed category slugs",
  "evidence": "exact quote (5-25 words) copied from the page text that shows the free plan",
  "confidence": 0.0 to 1.0
}}"""


def parse_issue_form(body: str) -> dict:
    fields, current = {}, None
    for line in (body or "").splitlines():
        m = re.match(r"^###\s+(.+?)\s*$", line)
        if m:
            current = m.group(1).strip().lower()
            fields[current] = []
        elif current is not None:
            fields[current].append(line)
    out = {k: "\n".join(v).strip() for k, v in fields.items()}
    return {k: ("" if v == "_No response_" else v) for k, v in out.items()}


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout.strip()


def _git(*args: str) -> None:
    subprocess.run(["git", *args], check=True)


def _comment(number: str, text: str, label: str | None = None) -> None:
    _gh("issue", "comment", number, "--body", text)
    if label:
        subprocess.run(["gh", "issue", "edit", number, "--add-label", label], check=False)


def _account_age_days(login: str) -> int:
    req = urllib.request.Request(f"https://api.github.com/users/{login}",
                                 headers={"Authorization": f"Bearer {os.environ.get('GITHUB_TOKEN', '')}",
                                          "User-Agent": "free-dev-tools"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            created = json.load(resp)["created_at"]
        return (datetime.now(timezone.utc) - datetime.fromisoformat(created.replace("Z", "+00:00"))).days
    except Exception:
        return 0


def _norm_url(url: str) -> str:
    return domain(url) + urlparse(url).path.rstrip("/")


def review(fields: dict, categories: list[dict], ai: AI) -> tuple[dict | None, str, float]:
    """Return (tool, message, confidence). tool is None when the suggestion is rejected."""
    name = " ".join(fields.get("tool name", "").split())[:60]
    url = fields.get("website", "").strip()
    plan_url = fields.get("free plan page", "").strip() or url
    claim = " ".join(fields.get("what is free?", "").split())[:400]
    cat_slugs = [c["slug"] for c in categories]
    wanted_cat = fields.get("category", "").split(" ")[0].strip()

    if not name or not url:
        return None, "The tool name and website are required.", 0
    slug = slugify(name)
    if not slug:
        return None, "The tool name must contain at least one letter or digit.", 0
    for u in (url, plan_url):
        if not re.match(r"^https://[^\s/$.?#][^\s]*$", u):
            return None, f"`{u}` is not a valid https:// URL.", 0
        if domain(u) in SHORTENERS:
            return None, "Please use the tool's real website, not a link shortener.", 0
    existing = all_tools(categories)
    norm = _norm_url(url)
    if any(t["slug"] == slug or _norm_url(t["url"]) == norm for t in existing):
        return None, f"**{name}** (or `{norm}`) is already on the list. Thanks!", 0

    tool = {"name": name, "url": url, "pricing_url": plan_url, "slug": slug}
    fetched = fetch_tool(tool)
    if fetched.link_state not in ("ok", "moved", "blocked"):
        return None, f"The website could not be reached (`{fetched.link_state}`). Please check the URL.", 0
    if fetched.plan_state != "ok":
        return None, ("The free plan page could not be read automatically. Please link a page that describes "
                      "the free plan in text."), 0

    verdict, provider = ai.chat(SYSTEM, PROMPT.format(name=name, url=url, claim=claim or "(not given)",
                                                      categories=", ".join(cat_slugs), plan_url=plan_url,
                                                      page="\n".join(fetched.lines)[:7000]), max_tokens=700)
    if not isinstance(verdict, dict):
        if not claim:
            return None, "Please describe what the free plan includes.", 0
        tool.update(description=f"{name}.", free_tier=claim[:300],
                    category=wanted_cat if wanted_cat in cat_slugs else cat_slugs[0])
        return tool, "AI review was unavailable, so this needs a manual review.", 0

    try:
        confidence = float(verdict.get("confidence", 0))
    except (TypeError, ValueError):
        confidence = 0.0
    grounded = evidence_in(str(verdict.get("evidence", "")), fetched.lines)
    if verdict.get("has_free_plan") is not True:
        return None, ("The plans page does not seem to offer a free plan that lasts (trials don't count). "
                      "If that's wrong, reply with a link to the page that shows the free plan."), confidence
    if verdict.get("is_developer_tool") is not True:
        return None, "This doesn't look like a tool for developers, so it doesn't fit this list.", confidence
    free_tier = " ".join(str(verdict.get("free_tier", "")).split())[:300]
    description = " ".join(str(verdict.get("description", "")).split())[:200]
    category = verdict.get("category") if verdict.get("category") in cat_slugs else (
        wanted_cat if wanted_cat in cat_slugs else None)
    if not (free_tier and description and category):
        return None, "The automatic review could not summarize the free plan. A maintainer will take a look.", 0
    tool.update(description=description, free_tier=free_tier, category=category,
                card_required={"No": False, "Yes": True}.get(fields.get("credit card required?", ""), None))
    note = (f"Verified against the plans page by `{provider}`"
            + (f": \"{verdict.get('evidence')}\"" if grounded else " (quote could not be matched, manual review needed)"))
    return tool, note, confidence if grounded else 0


def main() -> int:
    number = os.environ["ISSUE_NUMBER"]
    fields = parse_issue_form(os.environ.get("ISSUE_BODY", ""))
    author = os.environ.get("ISSUE_AUTHOR", "")
    cfg = load_config()
    categories = load_catalog()
    ai = AI(5, cfg["ai"]["max_calls_per_day"])
    tool, message, confidence = review(fields, categories, ai)
    ai.save_usage()
    if tool is None:
        _comment(number, f"🤖 Thanks for the suggestion! {message}", "needs-info")
        return 0

    cat = next(c for c in categories if c["slug"] == tool["category"])
    cat["tools"].append({k: tool[k] for k in ("name", "url", "pricing_url", "description", "free_tier",
                                              "card_required") if tool.get(k) is not None} | {"tags": []})
    save_category(cat)
    problems = validate(load_catalog())
    if problems:
        _git("checkout", "--", "data/tools")
        _comment(number, "🤖 The suggestion produced invalid data:\n" + "\n".join(f"- {p}" for p in problems),
                 "needs-info")
        return 0

    branch = f"add/{tool['slug']}-{number}"
    commit = cfg["commit"]
    _git("config", "user.name", commit["name"])
    _git("config", "user.email", commit["email"])
    _git("checkout", "-B", branch)
    _git("add", "data/tools")
    _git("commit", "-m", f"add: {tool['name']} ({tool['category']})", "-m", f"Suggested in #{number} by @{author}.")
    _git("push", "--force", "-u", "origin", branch)
    body = (f"Adds **{tool['name']}** to `{tool['category']}`, suggested in #{number} by @{author}.\n\n"
            f"- Website: {tool['url']}\n- Free plan page: {tool['pricing_url']}\n"
            f"- Free plan: {tool['free_tier']}\n- Description: {tool['description']}\n\n{message}\n\nCloses #{number}")
    try:
        pr_url = _gh("pr", "create", "--title", f"Add {tool['name']}", "--body", body, "--head", branch, "--base", "main")
    except subprocess.CalledProcessError:
        pr_url = _gh("pr", "view", branch, "--json", "url", "--jq", ".url")

    auto = cfg.get("submissions", {}).get("auto_merge", False)
    trusted = _account_age_days(author) >= MIN_ACCOUNT_DAYS
    if auto and confidence >= AUTO_MERGE_CONF and trusted:
        merged = False
        try:
            _gh("pr", "merge", pr_url, "--squash", "--delete-branch")
            merged = True
        except subprocess.CalledProcessError:
            try:
                _gh("pr", "merge", pr_url, "--auto", "--squash", "--delete-branch")
            except subprocess.CalledProcessError:
                pass
        if merged:
            _comment(number, f"🤖 Verified and added: {pr_url}. It will appear on the site after the next update. Thank you!")
        else:
            _comment(number, f"🤖 Verified and opened {pr_url} (waiting for checks/merge). {message}")
    else:
        _comment(number, f"🤖 Thanks! I opened {pr_url} for review. {message}")
    return 0
