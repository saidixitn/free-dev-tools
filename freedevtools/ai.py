"""Free AI provider chain with a strict call budget.

Order: Groq -> Gemini -> OpenRouter (:free models) -> Cloudflare Workers AI -> Mistral.
Every provider is OpenAI-compatible, so one small client covers all of them.
Providers without a key are skipped. A provider that returns 429 is skipped for the rest of the run.
If nothing is available, callers fall back to templates, so a run never fails because of AI.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone

from .catalog import DATA

USAGE_FILE = DATA / "ai_usage.json"
TIMEOUT = 90

PROVIDERS = [
    {"name": "groq", "key_env": "GROQ_API_KEY", "base": "https://api.groq.com/openai/v1",
     "prefer": ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "qwen/qwen3-32b", "openai/gpt-oss-20b"],
     "fallback": ["openai/gpt-oss-120b", "llama-3.3-70b-versatile"]},
    {"name": "gemini", "key_env": "GEMINI_API_KEY",
     "base": "https://generativelanguage.googleapis.com/v1beta/openai",
     "prefer": ["flash-lite", "flash"], "fallback": ["gemini-flash-lite-latest", "gemini-flash-latest"]},
    {"name": "openrouter", "key_env": "OPENROUTER_API_KEY", "base": "https://openrouter.ai/api/v1",
     "prefer": ["gpt-oss", "llama-3.3-70b", "qwen", "deepseek", "gemma", "nemotron", "mistral"], "fallback": []},
    {"name": "cloudflare", "key_env": "CLOUDFLARE_API_TOKEN", "account_env": "CLOUDFLARE_ACCOUNT_ID",
     "base": "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1",
     "prefer": [], "fallback": ["@cf/meta/llama-3.3-70b-instruct-fp8-fast"]},
    {"name": "mistral", "key_env": "MISTRAL_API_KEY", "base": "https://api.mistral.ai/v1",
     "prefer": [], "fallback": ["mistral-small-latest"]},
]

BAD_MODEL_WORDS = ("tts", "image", "audio", "live", "embedding", "vision", "guard", "whisper", "native-audio",
                   "computer-use", "robotics", "omni", "nano-banana")


def _request(url: str, key: str | None, payload: dict | None = None, timeout: int = TIMEOUT) -> dict:
    headers = {"Content-Type": "application/json", "User-Agent": "free-dev-tools/1.0"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if "openrouter.ai" in url:
        headers["HTTP-Referer"] = "https://saidixitn.github.io/free-dev-tools"
        headers["X-Title"] = "Free Dev Tools"
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def parse_json(text: str | None) -> dict | None:
    """Pull the first JSON object out of a model reply (handles ```json fences and chatter)."""
    if not text:
        return None
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


class AI:
    def __init__(self, max_per_run: int = 40, max_per_day: int = 150, enabled: bool = True):
        self.max_per_run = max_per_run
        self.max_per_day = max_per_day
        self.enabled = enabled
        self.run_calls = 0
        self.exhausted: set[str] = set()
        self.models: dict[str, list[str]] = {}
        self.log: list[str] = []
        self.usage = self._load_usage()

    # --- budget -------------------------------------------------------------------------------
    def _today(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _load_usage(self) -> dict:
        usage = {}
        if USAGE_FILE.exists():
            try:
                usage = json.loads(USAGE_FILE.read_text())
            except json.JSONDecodeError:
                usage = {}
        if usage.get("date") != self._today():
            usage = {"date": self._today(), "total": 0, "by_provider": {}}
        return usage

    def save_usage(self) -> None:
        USAGE_FILE.write_text(json.dumps(self.usage, indent=1) + "\n")

    def configured(self) -> list[dict]:
        out = []
        for p in PROVIDERS:
            if not os.environ.get(p["key_env"]):
                continue
            if p.get("account_env") and not os.environ.get(p["account_env"]):
                continue
            out.append(p)
        return out

    def remaining(self) -> int:
        if not self.enabled:
            return 0
        return max(0, min(self.max_per_run - self.run_calls, self.max_per_day - self.usage["total"]))

    def available(self) -> bool:
        return self.remaining() > 0 and any(p["name"] not in self.exhausted for p in self.configured())

    def _count(self, provider: str) -> None:
        self.run_calls += 1
        self.usage["total"] += 1
        self.usage["by_provider"][provider] = self.usage["by_provider"].get(provider, 0) + 1

    # --- model discovery ----------------------------------------------------------------------
    def _base(self, p: dict) -> str:
        return p["base"].format(account=os.environ.get(p.get("account_env", ""), ""))

    def _models_for(self, p: dict) -> list[str]:
        name = p["name"]
        if name in self.models:
            return self.models[name]
        override = os.environ.get(f"AI_MODEL_{name.upper()}")
        if override:
            self.models[name] = [m.strip() for m in override.split(",") if m.strip()]
            return self.models[name]
        chosen: list[str] = []
        try:
            if name == "openrouter":
                data = _request(self._base(p) + "/models", None, timeout=30).get("data", [])
                free = [m for m in data if m.get("id", "").endswith(":free")
                        and (m.get("context_length") or 0) >= 32_000
                        and "text" in (m.get("architecture", {}).get("output_modalities") or ["text"])]
                for pattern in p["prefer"]:
                    for m in free:
                        if pattern in m["id"] and m["id"] not in chosen:
                            chosen.append(m["id"])
                chosen = chosen[:3] or [m["id"] for m in free[:3]]
            elif p["prefer"]:
                data = _request(self._base(p) + "/models", os.environ[p["key_env"]], timeout=30).get("data", [])
                ids = [m.get("id", "").removeprefix("models/") for m in data]
                ids = [i for i in ids if i and not any(w in i for w in BAD_MODEL_WORDS)]
                for pattern in p["prefer"]:
                    hits = [i for i in ids if pattern in i and i not in chosen]
                    # prefer stable over preview/experimental, then the newest-looking id
                    hits.sort(key=lambda i: ("preview" in i or "exp" in i, [-ord(c) for c in i]))
                    chosen.extend(hits[:1])
                    if len(chosen) >= 2:
                        break
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, http.client.HTTPException, OSError) as exc:
            self.log.append(f"{name}: model list failed ({exc})")
        self.models[name] = chosen or list(p["fallback"])
        return self.models[name]

    # --- calls --------------------------------------------------------------------------------
    def chat(self, system: str, user: str, max_tokens: int = 900, want_json: bool = True,
             avoid: set[str] | None = None) -> tuple[dict | str | None, str | None]:
        """Ask the first available provider. Returns (result, provider_name) or (None, None).

        `avoid` lists providers to try last (used to get a second opinion from a different provider).
        """
        providers = self.configured()
        if avoid:
            providers = [p for p in providers if p["name"] not in avoid] + \
                        [p for p in providers if p["name"] in avoid]
        for p in providers:
            if p["name"] in self.exhausted:
                continue
            for model in self._models_for(p):
                if self.remaining() <= 0:
                    return None, None
                is_reasoning = any(k in model.lower() for k in ("gpt-oss", "qwen3", "deepseek-r1", "thinking", "reasoner"))
                # Reasoning models spend tokens thinking before emitting output; floor at 1500 only for them.
                effective_max_tokens = max(max_tokens, 1500) if is_reasoning else max_tokens
                payload = {"model": model, "temperature": 0.2, "max_tokens": effective_max_tokens,
                           "messages": [{"role": "system", "content": system},
                                        {"role": "user", "content": user}]}
                extras = {}
                if is_reasoning or p["name"] == "groq":
                    extras["reasoning_effort"] = "low"  # reasoning models otherwise spend the budget thinking
                if want_json and p["name"] in ("groq", "gemini", "mistral", "openrouter"):
                    extras["response_format"] = {"type": "json_object"}
                self._count(p["name"])
                try:
                    try:
                        data = _request(self._base(p) + "/chat/completions", os.environ[p["key_env"]], payload | extras)
                    except urllib.error.HTTPError as exc:
                        if exc.code != 400 or not extras or self.remaining() <= 0:
                            raise
                        exc.close()
                        self._count(p["name"])  # model rejected an optional parameter: retry plain
                        data = _request(self._base(p) + "/chat/completions", os.environ[p["key_env"]], payload)
                except urllib.error.HTTPError as exc:
                    with exc:
                        code = exc.code
                    self.log.append(f"{p['name']}/{model}: HTTP {code}")
                    if code in (401, 402, 403, 429):
                        self.exhausted.add(p["name"])
                        break
                    continue
                except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, http.client.HTTPException, OSError) as exc:
                    self.log.append(f"{p['name']}/{model}: {type(exc).__name__}")
                    continue
                try:
                    content = data["choices"][0]["message"].get("content") or ""
                except (KeyError, IndexError, TypeError):
                    content = ""
                if want_json:
                    parsed = parse_json(content)
                    if parsed is not None:
                        return parsed, p["name"]
                    self.log.append(f"{p['name']}/{model}: reply was not valid JSON")
                    continue
                if content.strip():
                    return content.strip(), p["name"]
        return None, None
