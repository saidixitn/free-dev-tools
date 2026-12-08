---
title: 'Free Tiers That Died (and How to Avoid Lock-In on $0 Plans)'
date: '2026-12-05'
kind: deep-dive
description: 'Seven developer free tiers recorded in the Free Tier Graveyard from 2022 to 2026, why they ended, and practical rules to keep migrations cheap.'
tags:
  - graveyard
  - lock-in
  - architecture
---

Free developer tiers end in two ways: the free plan gets cut while the paid product continues, or the entire service shuts down. The [Free Tier Graveyard](/graveyard/) tracks seven major shutdowns and plan removals between 2022 and 2026.

## Seven Free Tiers in the Graveyard (2022–2026)

| Service | Category | Ended | What happened | Viable free replacements |
| --- | --- | --- | --- | --- |
| Heroku free dynos | App hosting | `2022-11-28` | Ended free dynos, free Postgres, and free Redis | [Render](/tool/render/), [Koyeb](/tool/koyeb/), [Google Cloud Run](/tool/google-cloud-run/), [Oracle Cloud Always Free](/tool/oracle-cloud-always-free/) |
| PlanetScale Hobby plan | Databases | `2024-04-08` | Removed free MySQL Hobby plan | [Aiven](/tool/aiven/), [Neon](/tool/neon/), [Turso](/tool/turso/) |
| ElephantSQL | Databases | `2025-01-27` | Shut down completely, including free Postgres | [Neon](/tool/neon/), [Supabase](/tool/supabase/), [Aiven](/tool/aiven/), [Prisma Postgres](/tool/prisma-postgres/) |
| Fauna | Databases | `2025-05-30` | Shut down entire database service | [Supabase](/tool/supabase/), [Convex](/tool/convex/), [MongoDB Atlas](/tool/mongodb-atlas/), [Firebase Firestore](/tool/firebase-firestore/) |
| Glitch project hosting | App hosting | `2025-07-08` | Stopped hosting projects and ended free app hosting | [Render](/tool/render/), [Val Town](/tool/val-town/), [Deno Deploy](/tool/deno-deploy/), [Cloudflare Workers](/tool/cloudflare-workers/) |
| Cirrus CI | CI/CD | `2026-06-01` | Stopped running jobs after team joined OpenAI | [GitHub Actions](/tool/github-actions/), [GitLab CI/CD](/tool/gitlab-ci-cd/), [CircleCI](/tool/circleci/), [Azure Pipelines](/tool/azure-pipelines/) |
| GitHub Models | AI APIs | `2026-07-30` | Retired playground and free inference API | [Groq](/tool/groq/), [Google Gemini API](/tool/google-gemini-api/), [OpenRouter Free Models](/tool/openrouter-free-models/), [Cloudflare Workers AI](/tool/cloudflare-workers-ai/) |

## Why Some Migrations Take 10 Minutes and Others Take Weeks

The shutdown mechanism matters less than how tightly your code coupled to the provider:

- **ElephantSQL**: Standard PostgreSQL meant one `pg_dump` and `pg_restore` into [Neon](/tool/neon/) or [Aiven](/tool/aiven/).
- **Fauna**: A proprietary query language (FQL) and custom indexing model forced full schema, query, and auth rewrites onto [Supabase](/tool/supabase/), [Convex](/tool/convex/), or [MongoDB Atlas](/tool/mongodb-atlas/).
- **Cirrus CI**: Repos whose `.cirrus.yml` called `make test` moved to [GitHub Actions](/tool/github-actions/) in minutes; repos written in provider-specific matrix DSLs needed workflow rewrites.

> [!WARNING]
> **Proprietary APIs turn free-tier cuts into rewrites:** Whenever a $0 plan uses a custom query language, custom auth identity key, or non-standard inference SDK, you lose the ability to switch providers in one config change.

## Five Rules to Keep $0 Migrations Under an Hour

### 1. Stick to Standard Wire Protocols

Use standard PostgreSQL ([Neon](/tool/neon/), [Supabase](/tool/supabase/), [Aiven](/tool/aiven/), [Prisma Postgres](/tool/prisma-postgres/)) or SQLite/libSQL ([Turso](/tool/turso/), [Cloudflare D1](/tool/cloudflare-d1/), [PocketBase](/tool/pocketbase/)) rather than vendor-only query languages. Standard SQL lets you swap hosts by changing `DATABASE_URL`.

### 2. Separate Auth Identifiers From Vendor SDKs

If you use [Clerk](/tool/clerk/) or [Auth0](/tool/auth0/), store your own internal `user_id` as the primary key in your tables and map `(provider, external_sub)` in an auth-links table. Or embed [Better Auth](/tool/better-auth/) so user records and sessions stay inside your own database from day one.

### 3. Wrap Free LLM Calls Behind an OpenAI-Compatible Interface

The retirement of [GitHub Models](/graveyard/) showed how fast free AI playgrounds disappear. Keep prompts and model IDs in config, speak the standard chat-completions interface, and keep failover targets ready across [Groq](/tool/groq/), [Google Gemini API](/tool/google-gemini-api/), and [OpenRouter Free Models](/tool/openrouter-free-models/).

### 4. Keep Containers and Build Logic Portable

Put backend services in a standard `Dockerfile` so moving between [Render](/tool/render/), [Koyeb](/tool/koyeb/), and [Google Cloud Run](/tool/google-cloud-run/) needs zero app changes. Put CI steps in repo scripts (`scripts/test.sh` or `Makefile`) instead of 200 lines of YAML tied to [GitHub Actions](/tool/github-actions/) or [GitLab CI/CD](/tool/gitlab-ci-cd/).

### 5. Automate Off-Platform Backups From Day One

> [!TIP]
> **Do not rely on free dashboard snapshots:** Free database tiers limit retention (for instance, [Aiven](/tool/aiven/) free retention is limited and [Neon](/tool/neon/) Free instant restore covers up to 6 hours or 1 GB of changes). Run a scheduled `pg_dump` in [GitHub Actions](/tool/github-actions/) and upload encrypted dumps to [Backblaze B2](/tool/backblaze-b2/) (10 GB free, no card) or [Cloudflare R2](/tool/cloudflare-r2/).
