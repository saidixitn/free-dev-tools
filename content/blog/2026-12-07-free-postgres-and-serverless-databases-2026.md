---
title: 'Free Postgres and Serverless Databases in 2026: Limits, Sleep Policies, and Branching'
date: '2026-12-07'
kind: deep-dive
description: 'Side-by-side limits for free managed Postgres and edge SQLite databases in 2026, covering storage caps, pause rules, and branching.'
tags:
  - databases
  - postgres
  - sqlite
---

Free managed databases rarely fail because you ran out of disk space. They fail because the host paused your database after 7 idle days, burned its monthly compute-hour budget on an unclosed connection, or locked your schema into a proprietary query API.

Every database below requires **no credit card** and is tracked in [Databases](/category/databases/).

## Free Postgres and Edge SQLite Compared

| Service | Engine | Free storage | Compute / ops allowance | Sleep or pause rule | Branching |
| --- | --- | --- | --- | --- | --- |
| [Neon](/tool/neon/) | Postgres | 0.5–1 GB/project (100 projects) | 100 CU-hrs/mo (up to 2 CU / 8 GB RAM), 5 GB egress | Scale-to-zero after 5 min idle | Yes (copy-on-write) |
| [Supabase](/tool/supabase/) | Postgres + BaaS | 500 MB DB + 1 GB files (2 projects) | 50k MAU, 5 GB + 5 GB cached egress | **Hard pause after 1 week idle** | No |
| [Aiven](/tool/aiven/) | Postgres / MySQL / Valkey | Up to 1 GB (1 node) | 1 CPU, 1 GB RAM, always-on | Reclaimed only after extended disuse | No |
| [Prisma Postgres](/tool/prisma-postgres/) | Postgres | 500 MB | 100k ops/mo, $0 fixed spend limit | Scale-to-zero when idle | No |
| [Koyeb](/tool/koyeb/) | Postgres (bundled) | Bundled with 1 free app | 512 MB RAM, 0.1 vCPU (web service) | Scale-to-zero when idle | No |
| [CockroachDB Cloud](/tool/cockroachdb-cloud/) | Distributed SQL | Free Basic storage allowance | Free Basic monthly request units | Basic stays free; Continuum is 30-day trial | No |
| [Turso](/tool/turso/) | SQLite / libSQL | 5 GB total (up to 100 DBs) | Monthly row read/write allowance | No idle pause | Multi-DB / replicas |
| [Cloudflare D1](/tool/cloudflare-d1/) | SQLite | 5 GB total | 5M reads + 100k writes/day, $0 egress | Scale-to-zero | No |

## Managed Postgres Options in Detail

### 1. Neon

[Neon](/tool/neon/) gives up to 100 projects, 0.5 GB–1 GB storage per project, 100 CU-hours/month per project (up to 2 CU / 8 GB RAM), and 5 GB egress. Compute scales to zero after 5 minutes of inactivity and wakes automatically on the next incoming SQL query. Copy-on-write branching is included on Free (with instant restore history up to 6 hours or 1 GB of changes), making isolated PR preview databases straightforward.

> [!TIP]
> **Protect your 100 CU-hours/month:** Open dashboard tabs, `/health` endpoints, and unpooled serverless functions prevent Neon from scaling to zero. Always connect through Neon's built-in PgBouncer pooler and avoid cron pings that keep compute awake 24/7.

See [Supabase vs Neon](/compare/supabase-vs-neon/).

### 2. Supabase

[Supabase](/tool/supabase/) includes 2 active projects, 500 MB database size, 1 GB file storage, 5 GB egress + 5 GB cached egress, 50,000 monthly active users, and shared CPU / 500 MB RAM.

> [!WARNING]
> **The 7-day hard pause trap:** Free Supabase projects pause completely after **1 week of inactivity**. Unlike scale-to-zero, a paused Supabase database rejects all connections until you wake it manually in the dashboard or upgrade to Pro ($25/month).

Pick [Supabase](/tool/supabase/) when you actively want Postgres + Auth + Storage + Realtime in one platform and expect consistent weekly traffic.

### 3. Aiven

[Aiven](/tool/aiven/) offers free single-node PostgreSQL (plus MySQL and Valkey) with 1 CPU, 1 GB RAM, and up to 1 GB storage. There is no 5-minute scale-to-zero or hourly CU meter, though Aiven can shut down services left unused for extended periods. Single-node only, limited backup retention, and no branching: best when you want an always-warm 1 GB Postgres without cold wakes.

### 4. Prisma Postgres

[Prisma Postgres](/tool/prisma-postgres/) fixes its Free plan spend limit at $0 (no credit card), with 500 MB storage, 100,000 operations/month, built-in connection pooling and caching, and scale-to-zero when idle. Check operation counts if your app uses heavy polling or chatty N+1 queries.

### 5. Koyeb Postgres

[Koyeb](/tool/koyeb/) bundles one free Postgres database with one free web service (512 MB RAM, 0.1 vCPU), scaling to zero when idle. Handy for a single container + Postgres prototype, less flexible if your frontend and API live elsewhere.

### 6. CockroachDB Cloud

[CockroachDB Cloud](/tool/cockroachdb-cloud/) provides a free Basic tier for Postgres-compatible distributed SQL. Watch the difference between Basic and the 30-day $400 Continuum trial: Continuum clusters pause after 30 days and are deleted after a 30-day grace period if you never attach a payment method.

## When Edge SQLite Beats Free Postgres

If Postgres connection pooling, cold wakes, or per-tenant isolation is your bottleneck, SQLite services give far higher free limits:

- **[Turso](/tool/turso/)**: Up to 100 libSQL/SQLite databases and 5 GB total storage on Free, with embedded replicas and no credit card. Built for multi-tenant apps (one database per user or workspace).
- **[Cloudflare D1](/tool/cloudflare-d1/)**: 5 GB total storage, 5 million rows read and 100,000 rows written per day on Workers Free, scale-to-zero, and **zero egress fees**.
- **[PocketBase](/tool/pocketbase/)**: MIT-licensed single Go binary with embedded SQLite, auth, file uploads, and realtime subscriptions, with zero vendor limits when self-hosted on a free VM.

## Which One to Pick

- **CI preview branches and serverless backends**: [Neon](/tool/neon/) (auto-wake beats 7-day hard pauses).
- **All-in-one BaaS (Auth + Storage + Postgres) with weekly traffic**: [Supabase](/tool/supabase/).
- **Always-warm 1 GB Postgres without cold wakes**: [Aiven](/tool/aiven/).
- **Multi-tenant SaaS or Workers edge stack**: [Turso](/tool/turso/) or [Cloudflare D1](/tool/cloudflare-d1/).
- **Document or realtime alternatives**: [MongoDB Atlas](/tool/mongodb-atlas/) (512 MB M0 cluster), [Firebase Firestore](/tool/firebase-firestore/) (1 GiB, 50k reads / 20k writes per day), or [Convex](/tool/convex/).
