---
title: 'A $0/Month Production SaaS Stack (And Where Each Tier Breaks)'
date: '2026-12-08'
kind: guide
description: 'A no-credit-card $0/month SaaS architecture across hosting, Postgres, auth, email, monitoring, and CI with verified limits and breaking points.'
tags:
  - saas
  - stack
  - free-tier
---

You can run a real, public SaaS on $0/month with no credit card on file if you choose services with hard caps instead of metered overages, allow commercial use, and design around sleep rules and daily send limits.

## The $0 Stack Blueprint

| Layer | Primary pick | Verified free allowance | First breaking point |
| --- | --- | --- | --- |
| Frontend & assets | [Cloudflare Pages](/tool/cloudflare-pages/) | Unlimited sites & bandwidth, 500 builds/mo | 500 monthly builds |
| Edge API compute | [Cloudflare Workers](/tool/cloudflare-workers/) | 100,000 requests/day, 10 ms CPU/invocation | Heavy sync CPU (PDF/image work) |
| Container fallback | [Render](/tool/render/) or [Koyeb](/tool/koyeb/) | Render: 750 hrs/mo (512 MB); Koyeb: 1 app + DB | 15-min idle spin-down (20–50s cold start) |
| Database | [Neon](/tool/neon/) | 100 CU-hrs/mo, 0.5–1 GB storage, 5 GB egress | 5 GB egress or polling draining CU-hours |
| Authentication | [Clerk](/tool/clerk/) or [Better Auth](/tool/better-auth/) | Clerk: 50,000 MRU/app; Better Auth: unlimited (MIT) | Clerk: 3 dashboard seats; Better Auth: DIY UI |
| Transactional email | [Resend](/tool/resend/) or [Brevo](/tool/brevo/) | Resend: 3,000/mo (100/day); Brevo: 300/day | 100/day ceiling on launch spikes |
| Error tracking | [Sentry](/tool/sentry/) | 5,000 errors/mo, 1 user | Noisy loops drop new errors past 5k |
| Logs & traces | [Grafana Cloud](/tool/grafana-cloud/) | 10k metrics, 50 GB logs, 50 GB traces (14d) | 14-day retention limit |
| Uptime & analytics | [Better Stack](/tool/better-stack/) + [PostHog](/tool/posthog/) | 10 monitors + status page; 1M events + 5k replays/mo | >10 monitors or >1M monthly events |
| CI/CD & DNS | [GitHub Actions](/tool/github-actions/) + [Cloudflare DNS](/tool/cloudflare-dns/) | 2,000 private min/mo (public unlimited); unmetered DNS | Private repo build minutes |

None of the tools above require a credit card.

## 1. Frontend Hosting: Avoid the Commercial-Use Trap

> [!WARNING]
> **Vercel Hobby is non-commercial:** [Vercel](/tool/vercel/) Hobby provides 100 GB fast data transfer, 1M edge requests, and 1M function invocations per month, but its terms restrict Hobby to personal, non-commercial projects. If your SaaS charges money, Vercel Hobby violates terms of service.

- **Use [Cloudflare Pages](/tool/cloudflare-pages/)**: Unlimited static bandwidth and requests, 500 builds/month, and commercial SaaS apps are permitted. See [Vercel vs Cloudflare Pages](/compare/vercel-vs-cloudflare-pages/).
- **Alternative ([Netlify](/tool/netlify/))**: Monthly credit allowance covering bandwidth, requests, and functions. When credits reach zero, sites pause until the next cycle instead of billing overages. See [Vercel vs Netlify](/compare/vercel-vs-netlify/).
- **Static docs**: [GitHub Pages](/tool/github-pages/) suits public repos (1 GB site size, 100 GB soft bandwidth cap); [GitLab Pages](/tool/gitlab-pages/) works for private repos too.

Browse all options in [Frontend & Static Hosting](/category/static-hosting/).

## 2. Backend Compute: 10 ms Edge Isolates vs. Sleeping Containers

Free compute splits into fast edge isolates and sleeping containers:

- **[Cloudflare Workers](/tool/cloudflare-workers/)**: 100,000 requests/day and 10 ms CPU time per invocation with zero idle sleep. Ideal for REST APIs, webhooks, and auth callbacks because network I/O wait does not count against CPU time. Unsuitable for heavy image resizing or PDF rendering.
- **[Render](/tool/render/)**: 750 instance hours/month (512 MB RAM) for full Docker, Node, or Python services, **but free web services spin down after 15 minutes of inactivity**. Expect 20–50 second cold starts on the next request. See [Cloudflare Workers vs Render](/compare/cloudflare-workers-vs-render/).
- **[Koyeb](/tool/koyeb/)**: One free web service (512 MB RAM, 0.1 vCPU) plus one free Postgres database, scaling to zero when idle.
- **[Deno Deploy](/tool/deno-deploy/)**: 1M requests and 100 GB egress per month on the edge with built-in KV.

Use [Render](/tool/render/) or [Koyeb](/tool/koyeb/) for background jobs or low-traffic internal services; keep user-facing APIs and webhook endpoints on [Cloudflare Workers](/tool/cloudflare-workers/) or [Deno Deploy](/tool/deno-deploy/). Browse [Backend, Serverless & App Hosting](/category/app-hosting/).

## 3. Database: Scale-to-Zero vs. Weekly Pause

Unannounced sleep windows cause most early outages on free Postgres:

- **[Neon](/tool/neon/)**: Scales compute to zero after 5 minutes idle and wakes automatically on the next query. Includes 100 CU-hours/month per project (up to 2 CU / 8 GB RAM), 0.5 GB–1 GB storage, 5 GB egress, and PR branching.
- **[Supabase](/tool/supabase/)**: Gives 2 projects, 500 MB database, 1 GB file storage, and 50,000 MAU, **but pauses free projects after 1 week of inactivity** until manually unpaused in the dashboard.
- **[Aiven](/tool/aiven/)**: Single-node PostgreSQL (1 CPU, 1 GB RAM, 1 GB storage) with no compute-hour meter, though extended disuse can trigger shutdown.

Choose [Neon](/tool/neon/) for intermittent early traffic and branch previews. Pick [Supabase](/tool/supabase/) only if you rely on its bundled auth, storage, and realtime together with steady weekly traffic (see [Supabase vs Neon](/compare/supabase-vs-neon/)). Browse [Databases](/category/databases/).

## 4. Authentication: Watch MAU Caps and Custom Domains

- **[Clerk](/tool/clerk/)**: 50,000 MRU per app, prebuilt UI components, unlimited apps, and up to 3 free dashboard seats.
- **[Auth0](/tool/auth0/)**: 25,000 MAU with unlimited social connections, **but requires credit card verification for custom domains**. See [Clerk vs Auth0](/compare/clerk-vs-auth0/).
- **[WorkOS AuthKit](/tool/workos-authkit/)**: Free up to 1 million MAU, though custom domains cost extra and moving to production requires payment details.
- **[Better Auth](/tool/better-auth/)**: MIT-licensed TypeScript library running inside your own backend and Postgres database with zero MAU cap or external vendor dependency.

Start with [Clerk](/tool/clerk/) for fast drop-in UI, or run [Better Auth](/tool/better-auth/) against [Neon](/tool/neon/) if you never want an auth bill. Browse [Authentication & User Management](/category/auth/).

## 5. Transactional Email: The 100/Day Ceiling

- **[Resend](/tool/resend/)**: 3,000 emails/month, **capped at 100 emails/day** with 1 custom domain. A launch-day surge of 120 signups in one afternoon will fail verification emails unless queued or upgraded.
- **[Brevo](/tool/brevo/)**: 300 emails/day on Free (triple Resend's daily cap) over SMTP or API.
- **[Loops](/tool/loops/)**: 1,000 contacts and 4,000 sends/month for SaaS lifecycle and transactional email.
- **[Postmark](/tool/postmark/)**: Developer plan allows 100 emails/month (testing only).

Skip [Amazon SES](/tool/amazon-ses/) on a $0 stack: it requires a credit card and restricts free sending to the first 12 months. Browse [Email Sending & Inbound](/category/email/).

## 6. Monitoring, Analytics, and CI/CD

- **Errors**: [Sentry](/tool/sentry/) Developer covers 1 user and 5,000 errors/month with zero overage charges (extra events drop).
- **Logs and traces**: [Grafana Cloud](/tool/grafana-cloud/) provides 10,000 metrics series, 50 GB logs, 50 GB traces, and 14-day retention with no card.
- **Uptime**: [Better Stack](/tool/better-stack/) includes 10 monitors and a status page; [UptimeRobot](/tool/uptimerobot/) includes 50 monitors at 5-minute intervals (verify commercial terms before relying on it for a paid product).
- **Analytics**: [PostHog](/tool/posthog/) gives 1M events, 5,000 session recordings, and 1M feature flag requests/month. Add [Cloudflare Web Analytics](/tool/cloudflare-web-analytics/) for cookieless pageviews.
- **CI/CD**: [GitHub Actions](/tool/github-actions/) grants 2,000 private minutes/month (unlimited on standard runners for public repos). Prune build artifacts so storage quotas stay clear.

Browse [Monitoring](/category/monitoring/), [Analytics](/category/analytics/), and [CI/CD & Build](/category/ci-cd/).

## Where This Stack Breaks First

> [!TIP]
> **Fix the first bottleneck without a rewrite:** Swap [Resend](/tool/resend/) to [Brevo](/tool/brevo/) (or upgrade Resend) before launch day to clear the 100/day email cap; keep interactive routes off sleeping [Render](/tool/render/) containers by running them on [Cloudflare Workers](/tool/cloudflare-workers/); use Neon's pooler to stay under 100 CU-hours/month; and keep internal user IDs decoupled if you ever move off [Clerk](/tool/clerk/) or [Auth0](/tool/auth0/).
