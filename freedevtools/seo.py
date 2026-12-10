"""Search copy: titles, descriptions and keyword maps for every page type.

Rules (checked by tests/test_seo.py on a full build):
- <title> is 60 characters or fewer, main keyword first, unique across the site.
- meta description is 70-160 characters, unique, contains a number or a date.
- Nothing says "verified" unless the tool's status is verified.
"""
from __future__ import annotations

import re

TITLE_MAX = 60
DESC_MAX = 158

# Category slug -> (keyword used in titles, H1, plural noun used in running text)
CAT_SEO: dict[str, tuple[str, str, str]] = {
    "static-hosting": ("Free Static Website Hosting Options", "Free static site hosting", "static hosts"),
    "app-hosting": ("Free Backend & App Hosting Options", "Free app and backend hosting", "app hosts"),
    "databases": ("Free Database Hosting Options", "Free database hosting", "databases"),
    "auth": ("Free Auth Providers", "Free authentication providers", "auth providers"),
    "ai-apis": ("Free LLM & AI APIs", "Free LLM and AI APIs", "AI APIs"),
    "ai-infra": ("Free Vector DB & AI Infra Tools", "Free vector databases and AI infrastructure", "AI infrastructure tools"),
    "email": ("Free Email APIs & SMTP Services", "Free email APIs and SMTP", "email services"),
    "storage-cdn": ("Free Object Storage & CDN Services", "Free object storage and CDN", "storage services"),
    "backend-services": ("Free Backend Services", "Free backend services", "backend services"),
    "ci-cd": ("Free CI/CD Services", "Free CI/CD build minutes", "CI/CD services"),
    "monitoring": ("Free Uptime & Error Monitoring Tools", "Free monitoring: uptime, errors and logs", "monitoring tools"),
    "analytics": ("Free Website Analytics Tools", "Free website and product analytics", "analytics tools"),
    "dev-tools": ("Free Developer Tools & Utilities", "Free developer tools and utilities", "developer tools"),
    "testing-quality": ("Free Testing & Code Quality Tools", "Free testing and code quality tools", "testing tools"),
    "networking-security": ("Free DNS, SSL & Security Tools", "Free DNS, SSL and security tools", "security tools"),
    "design": ("Free Design Tools for Developers", "Free design tools for developers", "design tools"),
    "docs-collaboration": ("Free Docs & Collaboration Tools", "Free docs and collaboration tools", "collaboration tools"),
    "apis-data": ("Free Public APIs", "Free public APIs: weather, maps and data", "data APIs"),
}

# Cross-category topic pages at /free/{slug}/. A page is built only when 3 or more tools match.
# slug -> (tags, title keyword, H1, one-line lead)
TOPICS: dict[str, tuple[set[str], str, str, str]] = {
    "postgres-hosting": ({"postgres", "postgres-compatible"}, "Free Postgres Hosting Options",
                         "Free Postgres hosting",
                         "Managed Postgres you can run on a free plan, from serverless branching databases to full backends."),
    "serverless": ({"serverless", "functions", "workers"}, "Free Serverless Platforms",
                   "Free serverless platforms and functions",
                   "Run functions and edge code without a server bill: request caps, CPU limits and cold starts compared."),
    "python-hosting": ({"python", "flask", "django", "streamlit", "gradio", "notebooks"}, "Free Python Hosting Options",
                       "Free Python hosting",
                       "Places to run Flask, Django, Streamlit, Gradio and notebooks for $0."),
    "docker-hosting": ({"docker", "containers", "vm", "iaas"}, "Free Docker & VM Hosting Options",
                       "Free Docker container and VM hosting",
                       "Containers and virtual machines with a permanent free allowance."),
    "vector-databases": ({"vector-db", "rag", "embeddings"}, "Free Vector Databases",
                         "Free vector databases",
                         "Store embeddings for RAG and semantic search on a free plan."),
    "redis-hosting": ({"redis", "cache"}, "Free Redis Hosting Options",
                      "Free Redis and cache hosting",
                      "Managed Redis and key-value caches with free memory and command allowances."),
    "sqlite-databases": ({"sqlite", "edge"}, "Free SQLite & Edge Databases",
                         "Free SQLite and edge databases",
                         "SQLite-compatible databases that run close to your users, free."),
    "uptime-monitoring": ({"uptime", "status-page"}, "Free Uptime Monitoring Tools",
                          "Free uptime monitoring and status pages",
                          "Get paged when your site goes down, and publish a status page, without paying."),
    "error-tracking": ({"errors", "apm", "traces", "replay", "logs"}, "Free Error Tracking & APM Tools",
                       "Free error tracking, logs and APM",
                       "Catch exceptions, slow requests and log spikes on free event allowances."),
    "transactional-email": ({"transactional", "smtp"}, "Free Transactional Email APIs",
                            "Free transactional email APIs",
                            "Send sign-up, reset and receipt emails from your app for $0 a month."),
    "cron-jobs": ({"cron", "background-jobs", "workflows"}, "Free Cron & Background Job Services",
                  "Free cron jobs and background workers",
                  "Schedule tasks and run background jobs on free plans."),
    "realtime": ({"realtime", "websockets"}, "Free Realtime & WebSocket Services",
                 "Free realtime and WebSocket services",
                 "Live updates, presence and pub/sub with free connection and message allowances."),
    "object-storage": ({"object-storage", "s3", "uploads", "images", "video"}, "Free Object Storage & Media Services",
                       "Free object storage, images and video hosting",
                       "S3-compatible buckets and media pipelines with a free storage allowance."),
    "privacy-analytics": ({"privacy", "web-analytics"}, "Free Privacy-Friendly Analytics Tools",
                          "Free privacy-friendly analytics",
                          "Cookie-light analytics you can add to a site without a paid plan."),
    "cloud-ides": ({"cloud-ide", "ai-coding"}, "Free Cloud IDEs & AI Coding Tools",
                   "Free cloud IDEs and AI coding tools",
                   "Code in the browser or with an AI assistant on a free plan."),
    "open-source-hosted": ({"open-source"}, "Free Hosted Open-Source Dev Tools",
                           "Free hosted open-source developer tools",
                           "Open-source tools you can self-host later, with a free hosted plan to start on."),
    "gpu-compute": ({"gpu", "ml"}, "Free GPU Compute Options",
                    "Free GPU compute for machine learning",
                    "Free GPU hours for notebooks, demos and model inference."),
}


def clip(text: str, limit: int) -> str:
    """Cut text at a word boundary to at most `limit` characters, without trailing punctuation."""
    text = " ".join(str(text).split()).strip()
    if len(text) <= limit:
        return text.rstrip(" .;,:")
    cut = text[: limit + 1].rsplit(" ", 1)[0]
    return cut.rstrip(" .;,:—-(")


def fit(*candidates: str, limit: int = TITLE_MAX) -> str:
    """The first candidate that fits in `limit` characters, else the last one clipped."""
    for c in candidates:
        c = " ".join(c.split())
        if len(c) <= limit:
            return c
    return clip(candidates[-1], limit)


def sentence(text: str) -> str:
    text = " ".join(str(text).split()).strip().rstrip(";,: ")
    if not text:
        return ""
    return text if text.endswith((".", "!", "?")) else text + "."


def first_clause(free_tier: str) -> str:
    """'2 free projects with 500 MB …; projects pause…' -> '2 free projects with 500 MB …'"""
    return re.split(r"(?<=[.;])\s", free_tier.strip())[0].rstrip(".;")


def describe(lead: str, body: str, tail: str = "", limit: int = DESC_MAX) -> str:
    """Join lead + body + tail into one description, clipping only the body to fit."""
    lead, tail = lead.strip(), tail.strip()
    fixed = len(lead) + len(tail) + (1 if lead else 0) + (1 if tail else 0)
    room = max(30, limit - fixed - 1)
    body = clip(body, room)
    out = " ".join(x for x in (lead, sentence(body) if body else "", tail) if x)
    return out if len(out) <= limit else clip(out, limit - 1) + "."


def short_title(title: str, limit: int = TITLE_MAX) -> str:
    """A long article title cut at its colon, dash or bracket when it does not fit."""
    t = " ".join(title.split())
    if len(t) <= limit:
        return t
    for sep in (": ", " — ", " - ", " (", ", "):
        head = t.split(sep)[0].strip()
        if 18 <= len(head) <= limit:
            return head
    return clip(t, limit)
