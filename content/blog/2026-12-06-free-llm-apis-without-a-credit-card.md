---
title: 'Free AI and LLM APIs Without a Credit Card: Rate Limits and Gotchas'
date: '2026-12-06'
kind: deep-dive
description: 'Verified rate limits, model gates, and daily caps across all 8 no-credit-card LLM and embedding APIs.'
tags:
  - ai
  - llm
  - apis
---

All 8 providers in [AI & LLM APIs](/category/ai-apis/) issue API keys and serve inference with **no credit card required**. None provide unlimited frontier reasoning for production traffic: each enforces a hard wall via requests per day, tokens per minute, Neuron budgets, credit pools, or phone verification.

Since [GitHub Models](/graveyard/) retired on July 30, 2026, depending on one free inference endpoint is brittle. Below are the exact limits and failure modes for every provider still standing.

## Free LLM and Embedding APIs Compared

| Provider | Free tier allowance | Main limit or gate | OpenAI-compatible? |
| --- | --- | --- | --- |
| [Groq](/tool/groq/) | Llama, Qwen, GPT-OSS inference | Per-model RPM, RPD, TPM, TPD (org-wide) | Yes |
| [Google Gemini API](/tool/google-gemini-api/) | Flash & Flash-Lite via AI Studio | Per-project RPD/RPM; Pro models paid-only | Yes |
| [OpenRouter Free Models](/tool/openrouter-free-models/) | Rotating `:free` open models | 20 RPM, 50 RPD (1,000 RPD after $10 credit) | Yes |
| [Cloudflare Workers AI](/tool/cloudflare-workers-ai/) | Text, image, speech, embeddings | 10,000 Neurons/day on Workers Free | REST / Workers |
| [Mistral AI](/tool/mistral-ai/) | Open & commercial models (Experiment) | Rate-limited; **phone verification required** | Yes |
| [Hugging Face Inference Providers](/tool/hugging-face-inference-providers/) | Routed open models across providers | Small monthly inference credit pool | Yes |
| [NVIDIA API Catalog](/tool/nvidia-api-catalog/) | Hosted NIM microservices | Prototyping rate limits | Yes |
| [Cohere](/tool/cohere/) | LLMs, embeddings, and rerank | Non-production Trial key rate limits | Compatibility / SDK |

## Provider Limits and Gotchas

### 1. Groq

[Groq](/tool/groq/) serves open-weight models (Llama, Qwen, GPT-OSS) over an OpenAI-compatible endpoint with low latency. Limits apply per model across RPM, RPD, TPM, and TPD (plus audio-second limits for speech).

Rate limits apply at the **organization level**, and whichever threshold triggers first returns `429 Too Many Requests`. Firing 50 tiny prompts in one minute hits RPM even if you barely touch TPM. Cached tokens do not count against rate limits, and `x-ratelimit-*` response headers let you throttle client-side before hitting `429`.

### 2. Google Gemini API

[Google Gemini API](/tool/google-gemini-api/) provides an OpenAI-compatible endpoint through Google AI Studio covering Flash and Flash-Lite models with per-project daily request limits.

> [!WARNING]
> **Three Gemini Free traps:** Frontier reasoning models (Pro tiers) are **paid-only** and unavailable on Free. Thinking tokens count toward token budgets on reasoning-enabled Flash models. Review data-handling terms before sending proprietary source code or user PII on the unbilled Free tier.

### 3. OpenRouter Free Models

[OpenRouter Free Models](/tool/openrouter-free-models/) routes one OpenAI-compatible endpoint across a rotating list of `:free` open models. Uncredited accounts are hard-capped at **20 requests per minute and 50 requests per UTC day**.

- Creating extra accounts or API keys does **not** raise the cap; OpenRouter enforces free capacity globally.
- A one-time $10 credit purchase lifts `:free` usage from 50 to **1,000 requests per day**, which is the practical floor for anything beyond manual testing.
- `:free` models rotate and still hit upstream `429` throttling during peak hours.

### 4. Cloudflare Workers AI

[Cloudflare Workers AI](/tool/cloudflare-workers-ai/) runs text, image, speech, and embedding models directly from Cloudflare Workers or REST calls, with **10,000 Neurons per day** free (resetting daily). Requests past 10,000 Neurons return errors.

"10,000 Neurons" stretches across thousands of short embedding or 1B–3B model calls, whereas large text models burn tens or hundreds of thousands of Neurons per million tokens. A few long-context prompts can exhaust a full day's budget in minutes.

### 5. Mistral AI

[Mistral AI](/tool/mistral-ai/) offers a rate-limited Experiment API tier for its open and commercial models. No credit card is required, **but phone verification is mandatory** before API access activates, blocking anonymous or automated account creation.

### 6. Hugging Face Inference Providers

[Hugging Face Inference Providers](/tool/hugging-face-inference-providers/) gives serverless access to thousands of open models with a small monthly free inference credit allowance. Treat it as an evaluation pool rather than recurring backend capacity (even the $9/month Pro plan includes only $2 of monthly inference credits).

### 7. NVIDIA API Catalog and Cohere

- **[NVIDIA API Catalog](/tool/nvidia-api-catalog/)**: Free hosted NIM microservices for prototyping open models under prototyping rate limits.
- **[Cohere](/tool/cohere/)**: Personal accounts include a free Trial API key for LLMs, embeddings, and rerank models. Trial keys are explicitly **non-production** and rate-limited; production keys move to pay-as-you-go billing.

## Companion No-Card Vector DBs and Tracing

Pair the inference APIs above with no-card infrastructure from [Vector Databases, ML & AI Infrastructure](/category/ai-infra/):

- **Vector storage**: [Qdrant Cloud](/tool/qdrant-cloud/) (free 1 GB cluster, no card), [Pinecone](/tool/pinecone/) (Starter 2 GB), [Upstash Vector](/tool/upstash-vector/) (daily query and update allowance), or [Zilliz Cloud](/tool/zilliz-cloud/).
- **LLM tracing and evals**: [Langfuse Cloud](/tool/langfuse-cloud/) (Hobby plan, 2 users; also free to self-host) or [LangSmith](/tool/langsmith/) (1 seat Developer plan).
- **Batch evals and notebooks**: [Kaggle Notebooks](/tool/kaggle-notebooks/) (~30 GPU hours/week) or [Google Colab](/tool/google-colab/).

## How to Survive Free Rate Limits

> [!TIP]
> **Cache first, fail over second:** Store embeddings and deterministic prompt results in [Upstash Redis](/tool/upstash-redis/) (256 MB, 500k commands/month) or [Cloudflare D1](/tool/cloudflare-d1/) (5M reads/day) so repeat queries never touch your LLM quota. Wrap inference behind an OpenAI-compatible client, inspect `x-ratelimit-remaining-*` and `Retry-After` headers, and fail over automatically between [Groq](/tool/groq/), [Google Gemini API](/tool/google-gemini-api/), and [OpenRouter Free Models](/tool/openrouter-free-models/).
