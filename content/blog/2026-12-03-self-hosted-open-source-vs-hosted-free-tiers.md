---
title: 'Self-Hosted Open-Source Dev Tools vs. Hosted Free Tiers'
date: '2026-12-03'
kind: guide
description: 'Concrete tradeoffs between running open-source tools yourself and using hosted free plans across auth, backends, databases, email, and telemetry.'
tags:
  - open-source
  - self-hosted
  - architecture
---

Most developer tool categories split into two options: an open-source project you embed or host on a free VM, or a hosted SaaS free plan. Picking the wrong side either burns weekend ops time or hits seat, MAU, and pause caps before your app grows.

## Quick Decision Matrix

| Category | Self-hosted / in-app | Hosted free tier | Decide by |
| --- | --- | --- | --- |
| Auth | [Better Auth](/tool/better-auth/) (MIT) | [Clerk](/tool/clerk/) (50k MRU) / [Auth0](/tool/auth0/) (25k MAU) | Prebuilt UI speed vs. zero MAU cliff |
| All-in-one backend | [PocketBase](/tool/pocketbase/) (MIT, SQLite) | [Supabase](/tool/supabase/) (500 MB) / [Appwrite Cloud](/tool/appwrite-cloud/) (75k MAU) | Zero inactivity pauses vs. zero server ops |
| Managed Postgres | `pg_dump` + Postgres on VM | [Neon](/tool/neon/) / [Aiven](/tool/aiven/) (1 GB) | Existing backup pipeline vs. instant setup |
| Transactional email | Avoid self-hosted SMTP | [Resend](/tool/resend/) (100/day) / [Brevo](/tool/brevo/) (300/day) | Deliverability and IP reputation |
| API clients & docs | [Bruno](/tool/bruno/) / [Docusaurus](/tool/docusaurus/) | [Postman](/tool/postman/) / [GitBook](/tool/gitbook/) (1 user) | Git-native files vs. hosted team UI |
| Observability | Self-hosted Prometheus / Loki | [Grafana Cloud](/tool/grafana-cloud/) (50 GB logs/traces) | VM RAM budget |

## Where Self-Hosting or Embedding Wins

### 1. Authentication Inside Your App: Better Auth vs. Clerk / Auth0

Hosted auth plans trade speed of setup for user and feature cliffs. [Clerk](/tool/clerk/) gives 50,000 MRU per app and 3 dashboard seats, [Auth0](/tool/auth0/) gives 25,000 MAU (with card verification required for custom domains), and [Logto Cloud](/tool/logto-cloud/) gives 50,000 MAU.

[Better Auth](/tool/better-auth/) (MIT) runs inside your own TypeScript app against your Postgres or SQLite database. You get zero external auth latency, no MAU limit, no seat cap, and custom domains by default. The only tradeoff is building your own login forms instead of using hosted widgets. See [Authentication & User Management](/category/auth/).

### 2. All-in-One Small Backends: PocketBase vs. Supabase / Appwrite

[PocketBase](/tool/pocketbase/) (MIT) bundles SQLite, auth, file storage, and realtime subscriptions into one Go binary. Hosted alternatives cap projects or pause idle apps: [Supabase](/tool/supabase/) pauses free projects after 1 week of inactivity and caps database size at 500 MB, while [Appwrite Cloud](/tool/appwrite-cloud/) caps at 75,000 MAU, 10 GB bandwidth, and 2 GB storage.

> [!TIP]
> **Zero-pause self-hosted stack:** Run [PocketBase](/tool/pocketbase/) on an [Oracle Cloud Always Free](/tool/oracle-cloud-always-free/) Arm VM (up to 4 OCPUs, 24 GB RAM) or [Google Compute Engine Free Tier](/tool/google-compute-engine-free-tier/) `e2-micro`, fronted by [Cloudflare Tunnel](/tool/cloudflare-tunnel/) or [Let's Encrypt](/tool/let-s-encrypt/) TLS. You remove inactivity pauses completely, at the cost of owning OS updates, disk snapshots, and single-node uptime.

### 3. API Clients, Docs, Diagrams, and E2E Tests

Client-side and CI-run open-source tools give you the upside of self-hosting with almost zero ops work:

- **API clients**: [Bruno](/tool/bruno/) stores collections as plain files in Git (free forever, offline-first), and [Hoppscotch](/tool/hoppscotch/) runs in the browser or self-hosted without [Postman](/tool/postman/) seat limits. See [IDEs, Cloud Dev Environments & API Tools](/category/dev-tools/).
- **Documentation**: [Docusaurus](/tool/docusaurus/) (MIT) deployed to [Cloudflare Pages](/tool/cloudflare-pages/) or [GitHub Pages](/tool/github-pages/) supports custom domains, versioning, and unlimited editors without [GitBook](/tool/gitbook/)'s 1-user free cap. See [Docs, Project Management & Collaboration](/category/docs-collaboration/).
- **Diagrams and UI design**: [Excalidraw](/tool/excalidraw/), [draw.io (diagrams.net)](/tool/draw-io-diagrams-net/), and [Penpot](/tool/penpot/) (free cloud or self-hosted) avoid [Figma](/tool/figma/) Starter file limits. See [Design, Diagrams & Assets](/category/design/).
- **End-to-end testing**: [Playwright](/tool/playwright/) (Apache 2.0) running inside [GitHub Actions](/tool/github-actions/) (2,000 private min/month, unlimited public) replaces paid synthetic runners like [Checkly](/tool/checkly/) for PR test suites.

## Where Hosted Free Tiers Win

### 1. Transactional Email

> [!WARNING]
> **Never self-host SMTP on a free VM:** Even with an [Oracle Cloud Always Free](/tool/oracle-cloud-always-free/) instance, running Postfix for signup and password-reset mail fails on deliverability. Cloud VM IP ranges are often blocklisted, and building DKIM/DMARC sender reputation takes weeks.

Use [Resend](/tool/resend/) (3,000 emails/month, 100/day) or [Brevo](/tool/brevo/) (300 emails/day) from [Email Sending & Inbound](/category/email/).

### 2. Managed Postgres Without a Backup Pipeline

Self-hosting Postgres on one free VM means configuring `pg_dump`, WAL archiving, major version upgrades, and disk alerts yourself. [Neon](/tool/neon/) (scale-to-zero after 5 minutes idle, branching) and [Aiven](/tool/aiven/) (1 CPU, 1 GB RAM, 1 GB storage single node) remove database maintenance until your dataset outgrows 1 GB.

### 3. Global Edge Compute and DDoS Protection

A single VPS sits in one region and saturates under a traffic spike. [Cloudflare Pages](/tool/cloudflare-pages/) (unlimited static bandwidth), [Cloudflare Workers](/tool/cloudflare-workers/) (100,000 requests/day), and [Cloudflare CDN](/tool/cloudflare-cdn/) provide global routing and DDoS mitigation for $0.

### 4. High-Volume Telemetry Before You Own a Storage Cluster

Running Prometheus, Loki, or ClickHouse on a small VM quickly exhausts RAM. [Grafana Cloud](/tool/grafana-cloud/) (10,000 metrics series, 50 GB logs, 50 GB traces, 14-day retention) and [PostHog](/tool/posthog/) (1M events, 5,000 session recordings/month) keep telemetry storage off your application server.

## A Three-Part Rule of Thumb

- **Embed or run locally when there is no server to maintain**: [Better Auth](/tool/better-auth/), [Bruno](/tool/bruno/), [Docusaurus](/tool/docusaurus/), [Playwright](/tool/playwright/).
- **Self-host on a free VM when you already run a server and want zero MAU or event caps**: [PocketBase](/tool/pocketbase/), [Umami Cloud](/tool/umami-cloud/) (self-hosted), [Langfuse Cloud](/tool/langfuse-cloud/) (self-hosted), [Penpot](/tool/penpot/).
- **Pick the hosted free tier when deliverability, global edge routing, or database uptime matters**: [Resend](/tool/resend/), [Neon](/tool/neon/), [Cloudflare Workers](/tool/cloudflare-workers/), [Grafana Cloud](/tool/grafana-cloud/).
