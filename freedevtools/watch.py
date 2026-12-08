"""The verification run: link health + free-plan check for one shard of the catalog.

Phase 1 (parallel, network only): fetch each tool's homepage and plan page, extract plan lines,
compare with the last snapshot.
Phase 2 (sequential, AI budget): ask AI to verify the recorded free plan against the page text,
apply only grounded verdicts (the quoted evidence must exist in the page), and handle the
two-day confirmation before anything is moved to the Graveyard.
"""
from __future__ import annotations

import hashlib
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta

from . import fetch, github
from .ai import AI
from .catalog import (SNAPSHOTS, all_tools, append_changes, domain, iso, load_graveyard, now_utc,
                      parse_iso, save_category, save_graveyard)
from .extract import diff_lines, evidence_in, fingerprint, html_to_text, pricing_lines

BLOCKED_CODES = {401, 403, 405, 406, 429, 451, 503, 999}
DEAD_CODES = {404, 410}
DEAD_AFTER_FAILS = 2          # consecutive failing checks before a link counts as dead
GRAVEYARD_DEAD_DAYS = 14      # a site that stays dead this long is moved to the Graveyard
MIN_LINES = 4                 # fewer plan lines than this = page probably rendered by JavaScript
CONFIRM_CONF = 0.75
MATCH_CONF = 0.6

SYSTEM_PROMPT = (
    "You verify free plans of developer tools for a public list. You get the text of the tool's "
    "plans/pricing page and the free plan we currently list. Use ONLY the page text, never outside "
    "knowledge. Reply with a single JSON object and nothing else.")

USER_TEMPLATE = """Tool: {name}
What we currently list as the free plan: "{claim}"

{changes}Page text (lines about plans and limits, from {url}):
---
{page}
---

Return JSON with exactly these keys:
{{
  "verdict": "matches" | "outdated" | "no_free_tier" | "unclear",
  "direction": "same" | "better" | "worse" | "unknown",
  "evidence": "an exact quote (5-25 words) copied from the page text that supports the verdict",
  "free_tier": "corrected one-sentence summary of the free plan, max 250 characters, only facts from the page; empty string if verdict is matches or unclear",
  "confidence": 0.0 to 1.0
}}

Rules:
- A free plan includes: a free tier, a free-forever plan, a free hobby/personal plan, or a free open-source,
  community or self-hosted edition. Time-limited trials are NOT free plans.
- Judge only the FREE plan. Ignore numbers that belong to paid plans (Pro, Team, Business, Enterprise).
- "matches": the page supports our listed free plan. Different wording or missing details are fine.
- "outdated": a free plan exists AND a specific number or limit in our listing is contradicted by the free plan's
  number on the page. Missing details are NOT a reason for "outdated".
- "no_free_tier": the page clearly shows there is no free plan or free edition of any kind anymore.
- "unclear": the page text does not say enough to decide. Prefer this over guessing.
- "free_tier" (only for "outdated"): start from our listing, update only the changed facts, keep concrete limits,
  and avoid marketing fluff. Every number you write must appear on the page.
- "direction" compares the real free plan to our listing: better (more generous), worse (less generous), same, unknown.
- The evidence MUST be copied word for word from the page text above."""


CHECK_PROMPT = """Tool: {name}
Proposed description of its FREE plan: "{proposal}"

Page text (from {url}):
---
{page}
---

Is every number and limit in the proposed description supported by the page text for the FREE plan
(not a paid plan)? Return JSON: {{"supported": true or false, "evidence": "exact quote (5-25 words) from the page", "problem": "short reason if not supported"}}"""

NUM = re.compile(r"\d[\d,.]*")
FOCUS = re.compile(r"\bfree\b|\bhobby\b|\bstarter\b|\bpersonal\b|\$0\b|open.source|community", re.I)
PAGE_BUDGET = 4500  # characters of page text sent to AI (free tiers have small per-request token limits)


def numbers(text: str) -> set[str]:
    return {n.rstrip(".,").replace(",", "") for n in NUM.findall(text or "") if n.rstrip(".,")}


def focus_lines(lines: list[str], budget: int = PAGE_BUDGET) -> str:
    """Keep the lines around free-plan mentions first, then fill up to the budget, in page order."""
    keep: set[int] = set()
    for i, line in enumerate(lines):
        if FOCUS.search(line):
            keep.update(range(max(0, i - 2), min(len(lines), i + 14)))
    chosen, size = set(), 0
    for i in sorted(keep) + [i for i in range(len(lines)) if i not in keep]:
        if size + len(lines[i]) + 1 > budget:
            continue
        chosen.add(i)
        size += len(lines[i]) + 1
    return "\n".join(lines[i] for i in sorted(chosen))


def numbers_on_page(text: str, lines: list[str]) -> bool:
    page = numbers(" ".join(lines))
    return all(n in page for n in numbers(text))


@dataclass
class Fetched:
    tool: dict
    link_state: str
    link_code: int | None
    final_url: str | None
    plan_state: str = "skipped"          # ok, unreadable, robots, error
    plan_via: str | None = None          # direct or reader
    lines: list[str] = field(default_factory=list)
    old_lines: list[str] = field(default_factory=list)
    changed: bool = False


def shard_of(slug: str, shards: int) -> int:
    return int(hashlib.sha1(slug.encode()).hexdigest(), 16) % shards


def classify_link(resp: fetch.Response, url: str) -> str:
    if resp.status and 200 <= resp.status < 400:
        if resp.final_url and domain(resp.final_url).split(".")[-2:] != domain(url).split(".")[-2:]:
            return "moved"
        return "ok"
    if resp.status in BLOCKED_CODES:
        return "blocked"
    if resp.status in DEAD_CODES or resp.error == "dns":
        return "failing"
    return "error"


def _snapshot_path(slug: str):
    return SNAPSHOTS / f"{slug}.txt"


def _read_snapshot(slug: str) -> list[str]:
    path = _snapshot_path(slug)
    if not path.exists():
        return []
    return [l for l in path.read_text().splitlines() if l and not l.startswith("# ")]


def _write_snapshot(tool: dict, lines: list[str], when: str) -> None:
    SNAPSHOTS.mkdir(parents=True, exist_ok=True)
    header = f"# {tool['name']} | {tool['pricing_url']} | checked {when}\n"
    _snapshot_path(tool["slug"]).write_text(header + "\n".join(lines) + "\n")


def fetch_tool(tool: dict) -> Fetched:
    if fetch.allowed_by_robots(tool["url"]):
        resp = fetch.get_with_retry(tool["url"])
        result = Fetched(tool, classify_link(resp, tool["url"]), resp.status, resp.final_url)
    else:
        resp = None
        result = Fetched(tool, "blocked", None, None)

    plan_url = tool["pricing_url"]
    if not fetch.allowed_by_robots(plan_url):
        result.plan_state = "robots"
        return result
    if plan_url == tool["url"] and resp is not None:
        page = resp
    else:
        page = fetch.get_with_retry(plan_url)

    lines = pricing_lines(html_to_text(page.text)) if page.text else []
    via = "direct"
    if len(lines) < MIN_LINES and page.status is not None and (page.status < 400 or page.status in BLOCKED_CODES):
        rendered = fetch.get_rendered(plan_url)
        r_lines = pricing_lines(rendered.text) if rendered.status == 200 and rendered.text else []
        if len(r_lines) > len(lines):
            lines, via = r_lines, "reader"
    if len(lines) < 2:
        if page.status in BLOCKED_CODES:
            result.plan_state = "blocked"
        elif page.status is None or page.status >= 400:
            result.plan_state = "error"
        else:
            result.plan_state = "unreadable"
        return result
    result.plan_state, result.plan_via, result.lines = "ok", via, lines
    result.old_lines = _read_snapshot(tool["slug"])
    if result.old_lines:
        removed, added = diff_lines(result.old_lines, lines)
        # Ignore tiny reshuffles (a single line flipping is usually a banner or A/B test).
        result.changed = len(removed) + len(added) >= 2
    return result


class Run:
    def __init__(self, categories: list[dict], status: dict, cfg: dict, ai: AI, dry_run: bool = False):
        self.categories = categories
        self.status = status
        self.cfg = cfg
        self.ai = ai
        self.dry_run = dry_run
        self.now = now_utc()
        self.when = iso(self.now)
        self.today = self.when[:10]
        self.events: list[dict] = []
        self.counts = {"checked": 0, "ok": 0, "verified": 0, "updated": 0, "flagged": 0, "removed": 0,
                       "dead": 0, "ai_calls": 0}

    # --- selection ----------------------------------------------------------------------------
    def select(self, shard: int | None, limit: int | None = None) -> list[dict]:
        shards = self.cfg["checks"]["shards"]
        stale = timedelta(hours=self.cfg["checks"]["stale_hours"])
        picked = []
        for tool in all_tools(self.categories):
            st = self.status["tools"].get(tool["slug"], {})
            last = parse_iso(st.get("checked"))
            due = last is None or self.now - last > stale
            if shard is None or shard_of(tool["slug"], shards) == shard or due:
                picked.append(tool)
        return picked[:limit] if limit else picked

    def _event(self, kind: str, tool: dict, **extra) -> None:
        ev = {"time": self.when, "date": self.today, "type": kind, "slug": tool["slug"],
              "name": tool["name"], "category": tool["category"]}
        ev.update({k: v for k, v in extra.items() if v is not None})
        self.events.append(ev)

    # --- phase 1 ------------------------------------------------------------------------------
    def check(self, tools: list[dict], workers: int = 8) -> list[Fetched]:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(fetch_tool, tools))
        for r in results:
            self._apply_link(r)
            if r.plan_state == "ok" and not self.dry_run:
                _write_snapshot(r.tool, r.lines, self.when)
        return results

    def _apply_link(self, r: Fetched) -> None:
        st = self.status["tools"].setdefault(r.tool["slug"], {})
        prev_state = st.get("link")
        streak = st.get("fail_streak", 0)
        state = r.link_state
        if state in ("ok", "moved"):
            streak = 0
            st["last_ok"] = self.when
        elif state == "failing":
            streak += 1
            if streak >= DEAD_AFTER_FAILS:
                state = "dead"
        else:  # blocked / error: we could not tell, keep the previous verdict
            state = prev_state if prev_state in ("ok", "moved", "dead") else state
        st.update({"link": state, "code": r.link_code, "checked": self.when, "fail_streak": streak,
                   "plan": r.plan_state, "plan_via": r.plan_via, "lines": len(r.lines)})
        if r.plan_state == "ok":
            st["fingerprint"] = fingerprint(r.lines)
        if state == "moved" and r.final_url:
            st["moved_to"] = r.final_url
        else:
            st.pop("moved_to", None)
        self.counts["checked"] += 1
        if state in ("ok", "moved"):
            self.counts["ok"] += 1
        if state == "dead" and prev_state != "dead":
            st["dead_since"] = self.today
            self.counts["dead"] += 1
            self._event("link_dead", r.tool, code=r.link_code)
        if state in ("ok", "moved") and prev_state == "dead":
            st.pop("dead_since", None)
            self._event("link_recovered", r.tool)

    # --- phase 2 ------------------------------------------------------------------------------
    def verify(self, results: list[Fetched]) -> None:
        reaudit = timedelta(days=self.cfg["checks"]["reaudit_days"])
        queue = []
        for r in results:
            if r.plan_state != "ok":
                continue
            st = self.status["tools"][r.tool["slug"]]
            flag = st.get("flag")
            last_audit = parse_iso((st.get("audit") or {}).get("time"))
            if flag:
                if flag.get("checks") and flag["checks"][-1]["date"] != self.today:
                    queue.append((0, "confirm", r))
                continue
            if r.changed:
                queue.append((1, "changed", r))
            elif not st.get("audit"):
                queue.append((2, "audit", r))
            elif last_audit and self.now - last_audit > (
                    timedelta(days=3) if st["audit"].get("verdict") == "unclear" else reaudit):
                queue.append((3, "reaudit", r))
        queue.sort(key=lambda q: (q[0], q[2].tool["slug"]))
        for _, reason, r in queue:
            if not self.ai.available():
                break
            self._verify_one(r, reason)

    def _verify_one(self, r: Fetched, reason: str) -> None:
        tool = r.tool
        st = self.status["tools"][tool["slug"]]
        changes = ""
        if reason == "changed" and r.old_lines:
            removed, added = diff_lines(r.old_lines, r.lines)
            changes = ("Lines that disappeared since the last check:\n" + "\n".join(removed[:25]) +
                       "\n\nLines that are new since the last check:\n" + "\n".join(added[:25]) + "\n\n")
        page = focus_lines(r.lines)
        prompt = USER_TEMPLATE.format(name=tool["name"], claim=tool["free_tier"], changes=changes,
                                      url=tool["pricing_url"], page=page)
        flag = st.get("flag")
        avoid = {c["provider"] for c in flag["checks"]} if flag else None
        before = self.ai.run_calls
        verdict, provider = self.ai.chat(SYSTEM_PROMPT, prompt, max_tokens=700, avoid=avoid)
        self.counts["ai_calls"] += self.ai.run_calls - before
        if not isinstance(verdict, dict):
            return

        kind = str(verdict.get("verdict", "unclear")).strip().lower()
        evidence = str(verdict.get("evidence", "")).strip()
        try:
            confidence = float(verdict.get("confidence", 0))
        except (TypeError, ValueError):
            confidence = 0.0
        grounded = evidence_in(evidence, r.lines)
        prev_audit = st.get("audit") or {}
        st["audit"] = {"time": self.when, "verdict": kind, "provider": provider, "grounded": grounded,
                       "confidence": round(confidence, 2), "reason": reason}
        if not grounded:
            st["audit"]["verdict"] = "unclear"
            if st.get("verified") and prev_audit.get("evidence"):
                st["audit"]["evidence"] = prev_audit["evidence"]
            return
        st["audit"]["evidence"] = evidence[:240]  # the exact line from the plans page, shown on the tool page

        if kind == "matches" and confidence >= MATCH_CONF:
            self._mark_verified(tool, st, provider)
        elif kind == "outdated" and confidence >= CONFIRM_CONF:
            self._apply_correction(tool, st, verdict, evidence, provider, r)
        elif kind == "no_free_tier" and confidence >= CONFIRM_CONF:
            if re.search(r"open.source|self-host", tool["free_tier"], re.I):
                st["audit"]["verdict"] = "unclear"  # paid cloud pages don't disprove a free open-source edition
            else:
                self._flag_removal(tool, st, evidence, provider)
        else:
            st["audit"]["verdict"] = "unclear"

        if st["audit"]["verdict"] == "unclear" and st.get("verified") and prev_audit.get("evidence"):
            st["audit"]["evidence"] = prev_audit["evidence"]

    def _clear_flag(self, tool: dict, st: dict) -> None:
        flag = st.pop("flag", None)
        if flag:
            self._event("flag_cleared", tool)
            if not self.dry_run:
                github.comment(flag.get("issue"), "✅ A later check found the free plan is still available. "
                                                  "Clearing this alert.", close=True)

    def _mark_verified(self, tool: dict, st: dict, provider: str) -> None:
        st["verified"] = self.when
        self.counts["verified"] += 1
        self._clear_flag(tool, st)

    def _apply_correction(self, tool: dict, st: dict, verdict: dict, evidence: str, provider: str,
                          r: "Fetched") -> None:
        new_text = " ".join(str(verdict.get("free_tier", "")).split())
        old = tool["free_tier"]
        reject = None
        if not (30 <= len(new_text) <= 300) or new_text == old:
            reject = "length"
        elif len(new_text) < 0.6 * len(old):
            reject = "lost detail"
        elif len(numbers(new_text)) < min(len(numbers(old)), 2):
            reject = "lost numbers"
        elif not NUM.search(evidence):
            reject = "evidence has no number"
        elif not numbers_on_page(new_text, r.lines):
            reject = "number not on page"
        if reject:
            st["audit"].update(verdict="unclear", rejected=reject)
            return
        # Second opinion from a different provider before anything changes.
        before = self.ai.run_calls
        check, checker = self.ai.chat(SYSTEM_PROMPT, CHECK_PROMPT.format(
            name=tool["name"], proposal=new_text, url=tool["pricing_url"], page=focus_lines(r.lines)),
            max_tokens=400, avoid={provider})
        self.counts["ai_calls"] += self.ai.run_calls - before
        if not (isinstance(check, dict) and check.get("supported") is True
                and evidence_in(str(check.get("evidence", "")), r.lines)):
            st["audit"].update(verdict="unclear", rejected="second opinion disagreed")
            return
        direction = str(verdict.get("direction", "unknown")).lower()
        # A change after the tool was already verified is real-world news; before that it's a data fix.
        if st.get("verified"):
            kind = {"worse": "reduced", "better": "improved"}.get(direction, "updated")
        else:
            kind = "corrected"
        self._event(kind, tool, old=old, new=new_text, evidence=evidence, provider=f"{provider}+{checker}")
        if not self.dry_run:
            self._update_tool(tool["slug"], free_tier=new_text)
        tool["free_tier"] = new_text
        st["verified"] = self.when
        self.counts["updated"] += 1
        self._clear_flag(tool, st)

    def _flag_removal(self, tool: dict, st: dict, evidence: str, provider: str) -> None:
        flag = st.get("flag")
        check = {"date": self.today, "provider": provider, "evidence": evidence}
        if not flag:
            st["flag"] = {"kind": "removed", "since": self.today, "checks": [check]}
            self.counts["flagged"] += 1
            self._event("flagged", tool, evidence=evidence, provider=provider)
            st["flag"]["issue"] = None if self.dry_run else github.open_issue(
                f"⚠️ {tool['name']} may have removed its free plan",
                f"The daily check of [{tool['name']}]({tool['pricing_url']}) found no free plan.\n\n"
                f"> {evidence}\n\nChecked by `{provider}` on {self.today}. "
                "A second check on another day must agree before it moves to the Graveyard. "
                "Close this issue with a comment if the free plan still exists.",
                ["free-plan-alert"])
            return
        if flag["checks"][-1]["date"] == self.today:
            return
        flag["checks"].append(check)
        days = {c["date"] for c in flag["checks"]}
        if len(days) >= 2:
            self._bury(tool, st, evidence, provider)

    def _bury(self, tool: dict, st: dict, evidence: str, provider: str, reason: str | None = None) -> None:
        cat = next(c for c in self.categories if c["slug"] == tool["category"])
        alternatives = [t["name"] for t in cat["tools"]
                        if t["slug"] != tool["slug"] and self.status["tools"].get(t["slug"], {}).get("verified")][:4]
        if len(alternatives) < 3:
            alternatives += [t["name"] for t in cat["tools"]
                             if t["slug"] != tool["slug"] and t["name"] not in alternatives][:4 - len(alternatives)]
        entry = {"name": tool["name"], "category": tool["category"], "date": self.today,
                 "what_happened": reason or f"The free plan is no longer offered. The plans page says: \"{evidence}\"",
                 "alternatives": alternatives, "source": tool["pricing_url"]}
        self._event("removed", tool, evidence=evidence, provider=provider)
        self.counts["removed"] += 1
        flag = st.get("flag") or {}
        if not self.dry_run:
            note = (f"🪦 {reason} Moved to the Graveyard." if reason
                    else "🪦 Confirmed by a second check on a different day. Moved to the Graveyard.")
            github.comment(flag.get("issue"), note, close=True)
        if self.dry_run:
            return
        graveyard = load_graveyard()
        graveyard.append(entry)
        save_graveyard(graveyard)
        cat["tools"] = [t for t in cat["tools"] if t["slug"] != tool["slug"]]
        save_category(cat)
        self.status["tools"].pop(tool["slug"], None)

    def bury_long_dead(self) -> None:
        for tool in list(all_tools(self.categories)):
            st = self.status["tools"].get(tool["slug"], {})
            since = st.get("dead_since")
            since_dt = parse_iso(f"{since}T00:00:00Z") if isinstance(since, str) else None
            if st.get("link") == "dead" and since_dt is not None and (self.now - since_dt).days >= GRAVEYARD_DEAD_DAYS:
                self._bury(tool, st, "", "link-check",
                           reason=f"The website has been unreachable since {since}.")

    def _update_tool(self, slug: str, **fields) -> None:
        for cat in self.categories:
            for t in cat["tools"]:
                if t["slug"] == slug:
                    t.update(fields)
                    save_category(cat)
                    return

    def finish(self) -> list[dict]:
        append_changes(self.events) if not self.dry_run else None
        meta = self.status.setdefault("meta", {})
        meta["last_run"] = self.when
        meta.setdefault("first_run", self.when)
        meta["last_counts"] = self.counts
        return self.events
