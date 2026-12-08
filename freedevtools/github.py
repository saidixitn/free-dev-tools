"""Tiny GitHub REST helper for opening and commenting on issues from Actions (uses GITHUB_TOKEN)."""
from __future__ import annotations

import http.client
import json
import os
import urllib.error
import urllib.request

API = "https://api.github.com"


def enabled() -> bool:
    return bool(os.environ.get("GITHUB_TOKEN") and os.environ.get("GITHUB_REPOSITORY")
                and os.environ.get("FDT_OPEN_ISSUES", "1") == "1")


def _call(method: str, path: str, payload: dict | None = None) -> dict | None:
    req = urllib.request.Request(
        f"{API}{path}", method=method,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                 "User-Agent": "free-dev-tools"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        with exc:
            print(f"  ! GitHub API {method} {path} failed: HTTP {exc.code}")
        return None
    except (urllib.error.URLError, TimeoutError, http.client.HTTPException, json.JSONDecodeError, OSError) as exc:
        print(f"  ! GitHub API {method} {path} failed: {exc}")
        return None


def open_issue(title: str, body: str, labels: list[str]) -> int | None:
    if not enabled():
        return None
    repo = os.environ["GITHUB_REPOSITORY"]
    res = _call("POST", f"/repos/{repo}/issues", {"title": title, "body": body, "labels": labels})
    return res.get("number") if res else None


def comment(number: int | None, body: str, close: bool = False) -> None:
    if not enabled() or not number:
        return
    repo = os.environ["GITHUB_REPOSITORY"]
    _call("POST", f"/repos/{repo}/issues/{number}/comments", {"body": body})
    if close:
        _call("PATCH", f"/repos/{repo}/issues/{number}", {"state": "closed", "state_reason": "completed"})
