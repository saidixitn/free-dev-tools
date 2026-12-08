"""Polite HTTP fetching with robots.txt support and a JS-rendering fallback (Jina Reader)."""
from __future__ import annotations

import http.client
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from urllib.parse import urlparse

USER_AGENT = ("Mozilla/5.0 (compatible; FreeDevToolsBot/1.0; "
              "+https://saidixitn.github.io/free-dev-tools)")
BOT_TOKEN = "FreeDevToolsBot"
MAX_BYTES = 3_000_000
JINA_PREFIX = "https://r.jina.ai/"

_robots_cache: dict[str, urllib.robotparser.RobotFileParser | None] = {}
_robots_lock = threading.Lock()


@dataclass
class Response:
    url: str
    status: int | None          # HTTP status, or None for network-level failures
    final_url: str | None = None
    text: str = ""
    error: str | None = None    # dns, timeout, ssl, connection, http
    elapsed: float = 0.0


def _decode(raw: bytes, content_type: str) -> str:
    m = re.search(r"charset=([^;]+)", content_type or "", re.I)
    charset = (m.group(1).strip().strip("\"'") if m else "") or "utf-8"
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:
        return raw.decode("utf-8", errors="replace")


def get(url: str, timeout: float = 20, headers: dict | None = None) -> Response:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9"}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, headers=hdrs)
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BYTES)
            return Response(url, resp.status, resp.geturl(), _decode(raw, resp.headers.get("Content-Type", "")),
                            elapsed=time.monotonic() - start)
    except urllib.error.HTTPError as exc:
        with exc:
            return Response(url, exc.code, exc.geturl() if hasattr(exc, "geturl") else None, error="http",
                            elapsed=time.monotonic() - start)
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, socket.gaierror):
            kind = "dns"
        elif isinstance(reason, (socket.timeout, TimeoutError)):
            kind = "timeout"
        elif isinstance(reason, ssl.SSLError):
            kind = "ssl"
        else:
            kind = "connection"
        return Response(url, None, error=kind, elapsed=time.monotonic() - start)
    except (socket.timeout, TimeoutError):
        return Response(url, None, error="timeout", elapsed=time.monotonic() - start)
    except (ssl.SSLError, ConnectionError, http.client.HTTPException, OSError):
        return Response(url, None, error="connection", elapsed=time.monotonic() - start)


def get_with_retry(url: str, attempts: int = 2, timeout: float = 20) -> Response:
    resp = get(url, timeout=timeout)
    for _ in range(attempts - 1):
        if resp.error in ("timeout", "connection") or (resp.status and resp.status >= 500):
            time.sleep(2)
            resp = get(url, timeout=timeout)
        else:
            break
    return resp


def allowed_by_robots(url: str) -> bool:
    """Respect robots.txt. If robots.txt can't be read, fetching is allowed."""
    parts = urlparse(url)
    base = f"{parts.scheme}://{parts.netloc}"
    with _robots_lock:
        cached = base in _robots_cache
        rp = _robots_cache.get(base)
    if not cached:
        fetched_rp = urllib.robotparser.RobotFileParser()
        resp = get(base + "/robots.txt", timeout=10)
        if resp.status == 200 and resp.text:
            fetched_rp.parse(resp.text.splitlines())
            new_rp = fetched_rp
        else:
            new_rp = None
        with _robots_lock:
            rp = _robots_cache.setdefault(base, new_rp)
    return True if rp is None else rp.can_fetch(BOT_TOKEN, url)


def get_rendered(url: str, timeout: float = 45) -> Response:
    """Fetch a JavaScript-rendered page as text through Jina Reader (free, keyless, rate limited)."""
    resp = get(JINA_PREFIX + url, timeout=timeout,
               headers={"Accept": "text/plain", "X-Return-Format": "text"})
    resp.url = url
    return resp
