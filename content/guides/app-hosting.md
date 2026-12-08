---
title: 'Best free app hosting and serverless tools for developers (2026)'
category: app-hosting
updated: '2026-12-08'
description: 'Compare free backend and serverless hosting by cold-start sleep policies, CPU limits, egress caps, and credit card requirements.'
---

Free backend hosting splits along two hard lines: if a credit card is required upfront, and if idle services sleep between requests. No-card platforms either enforce strict CPU timeouts per request or spin down containers after 15 minutes without traffic, while hyperscalers give always-free monthly compute only after billing verification. Choose [Cloudflare Workers](/tool/cloudflare-workers/) for no-card edge APIs without sleep delays, [Render](/tool/render/) or [Koyeb](/tool/koyeb/) for containerized web apps without a card, and [Oracle Cloud Always Free](/tool/oracle-cloud-always-free/) or [Google Cloud Run](/tool/google-cloud-run/) if you want long-running VMs or high request ceilings and can verify a card.

## Quick comparison

| Tool | Free tier | Card needed | Sleep or compute limit |
| --- | --- | --- | --- |
| [Cloudflare Workers](/tool/cloudflare-workers/) | 100,000 requests/day | No | 10 ms CPU time per invocation |
| [Render](/tool/render/) | 750 instance hours/month | No | Spins down after 15 minutes idle |
| [Koyeb](/tool/koyeb/) | 1 web service (512 MB RAM, 0.1 vCPU) plus 1 Postgres DB | No | Scales to zero when idle |
| [Deno Deploy](/tool/deno-deploy/) | 1M requests and 100 GB egress/month | No | JS/TS runtime only |
| [Google Cloud Run](/tool/google-cloud-run/) | 2M requests, 180,000 vCPU-s, 360,000 GiB-s/month | Yes | Overages billed once free quota ends |

## Tradeoffs and gotchas

- Cold starts break latency budgets and webhooks on [Render](/tool/render/) and [Hugging Face Spaces](/tool/hugging-face-spaces/): services sleep after inactivity, so the first request waits for a container boot while [Cloudflare Workers](/tool/cloudflare-workers/) stays warm.
- Credit cards on hyperscalers do not guarantee zero bills: [AWS Lambda](/tool/aws-lambda/), [Azure Functions](/tool/azure-functions/), [Google Cloud Run](/tool/google-cloud-run/), and [Google Compute Engine Free Tier](/tool/google-compute-engine-free-tier/) charge automatically if traffic or regional egress exceeds the free grant (Google's e2-micro allows only 1 GB egress).
- CPU time and runtime limits restrict heavy backend work: [Cloudflare Workers](/tool/cloudflare-workers/) caps CPU execution at 10 ms per invocation, and [PythonAnywhere](/tool/pythonanywhere/) restricts outbound internet access on its Beginner account.
- Always-free VMs beat serverless for background loops: [Oracle Cloud Always Free](/tool/oracle-cloud-always-free/) includes up to 4 Arm Ampere A1 OCPUs, 24 GB RAM, 2 AMD micro VMs, and 200 GB block storage without sleep policies, though signup requires a card.

> [!WARNING]
> Set billing budgets and hard spend alerts before deploying on card-gated clouds, or stick to no-card options like [Cloudflare Workers vs Render](/compare/cloudflare-workers-vs-render/) if accidental overages are unacceptable.
