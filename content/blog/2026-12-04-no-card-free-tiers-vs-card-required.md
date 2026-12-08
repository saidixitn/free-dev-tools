---
title: 'No-Credit-Card Free Tiers vs. Card-Required Cloud Plans'
date: '2026-12-04'
kind: guide
description: 'How 174 no-card developer plans enforce hard limits, what the 7 card-required tools provide, and where hidden billing traps sit.'
tags:
  - billing
  - cloud
  - free-tier
---

Out of 181 tracked developer tools across 18 categories, **174 require no credit card** and **7 require a credit card up front**. That split predicts whether a sudden traffic spike pauses your app or hits your bank account.

## How No-Card Free Tiers Enforce Limits

When a provider has no payment method on file, it enforces a hard ceiling instead of metering overages:

- **Pause until the next cycle**: [Netlify](/tool/netlify/) pauses sites when monthly credits run out; [Umami Cloud](/tool/umami-cloud/) pauses collection past 100K monthly events on Hobby.
- **Drop excess events**: [Sentry](/tool/sentry/) drops errors past 5,000/month on the Developer plan without charging you.
- **Return HTTP errors**: [Cloudflare Workers AI](/tool/cloudflare-workers-ai/) rejects requests past 10,000 Neurons/day; [Groq](/tool/groq/) and [OpenRouter Free Models](/tool/openrouter-free-models/) return `429`.
- **Hard $0 spend lock**: [Prisma Postgres](/tool/prisma-postgres/) fixes its Free plan spend limit at $0.

For prototypes, student projects, and early SaaS launches, a hard pause or `429` is far safer than waking up to a four-figure egress bill.

## The 7 Card-Required Tools

Only seven listed services require a card up front. Each trades bill-safety for hyperscaler compute or zero-egress object storage:

| Tool | Always-free / initial allowance | Primary billing trap |
| --- | --- | --- |
| [AWS Lambda](/tool/aws-lambda/) | 1M requests, 400,000 GB-s/mo | Overages bill at $0.20/M + duration; API Gateway and NAT Gateway are separate |
| [Google Cloud Run](/tool/google-cloud-run/) | 2M requests, 180k vCPU-s, 360k GiB-s/mo | Only Tier 1 pricing regions qualify; traffic past monthly grant bills immediately |
| [Azure Functions](/tool/azure-functions/) | 1M executions, 400,000 GB-s/mo | Auto-created Storage Account is **not** covered by the Functions free grant |
| [Google Compute Engine Free Tier](/tool/google-compute-engine-free-tier/) | One `e2-micro` VM (select US regions), 30 GB disk | Only **1 GB egress/month** to most regions; public traffic hits card fast |
| [Oracle Cloud Always Free](/tool/oracle-cloud-always-free/) | Arm A1 up to 4 OCPUs / 24 GB RAM, 2 AMD micro VMs, 200 GB disk | Rejects virtual/prepaid cards; idle accounts (30+ days) risk suspension |
| [Amazon SES](/tool/amazon-ses/) | Free outbound allowance for first 12 months | Expires after 12 months for new AWS accounts; every email bills afterward |
| [Cloudflare R2](/tool/cloudflare-r2/) | 10 GB-month storage, 1M Class A, 10M Class B ops, $0 egress | Infrequent Access storage is excluded and bills retrieval + min duration |

Three details matter if you use any of the seven above:

- **[Azure Functions](/tool/azure-functions/)**: Flex Consumption lowers the free grant to 250,000 executions and 100,000 GB-s/month, and every Functions app creates a companion Storage Account billed on standard storage and networking rates.
- **[Oracle Cloud Always Free](/tool/oracle-cloud-always-free/)**: Staying on the Free Tier after the 30-day $300 trial prevents accidental spend unless you manually upgrade to Pay As You Go, but accounts left idle can be reclaimed.
- **[Amazon SES](/tool/amazon-ses/)**: For permanent $0 transactional email without a 12-month clock or a card on file, use [Resend](/tool/resend/) or [Brevo](/tool/brevo/).

Browse [Backend, Serverless & App Hosting](/category/app-hosting/) and [Storage, Media & CDN](/category/storage-cdn/) to compare card-required and no-card options side by side.

## "No Card" Plans With Upgrade Card Walls

Even when no credit card is needed at signup, three tools place a payment gate on common production features:

| Tool | Free without card | Where the card gate hits |
| --- | --- | --- |
| [Auth0](/tool/auth0/) | Up to 25,000 MAU | Credit card verification required for custom domains (see [Clerk vs Auth0](/compare/clerk-vs-auth0/)) |
| [OpenRouter Free Models](/tool/openrouter-free-models/) | 20 RPM, 50 `:free` requests/day | Raising cap from 50 to 1,000/day requires a one-time $10 credit purchase |
| [WorkOS AuthKit](/tool/workos-authkit/) | Up to 1M MAU | Moving to production requires adding payment details; custom domains cost extra |

## Rules to Prevent Surprise Bills

> [!WARNING]
> **Billing alerts are not spending caps:** AWS, Google Cloud, and Azure budget alerts notify you *after* spend occurs. They do not shut off instances or block egress the way [Netlify](/tool/netlify/) or [Prisma Postgres](/tool/prisma-postgres/) Free plans do.

> [!TIP]
> **Keep object storage and egress card-free:** Pair [Backblaze B2](/tool/backblaze-b2/) (first 10 GB free, no card) or [UploadThing](/tool/uploadthing/) (2 GB free, no card) with [Cloudflare CDN](/tool/cloudflare-cdn/) in front of static assets if you want zero risk of a bandwidth bill.

1. **Default to the 174 no-card tools** for side projects, hackathons, and unmonetized apps.
2. **Audit trial clocks before shipping**: Confirm whether a free allowance is always free or a 30-day / 12-month introductory credit (such as [Amazon SES](/tool/amazon-ses/) or [CockroachDB Cloud](/tool/cockroachdb-cloud/) Continuum's 30-day $400 trial).
3. **Front origin servers with [Cloudflare CDN](/tool/cloudflare-cdn/)**: Unmetered cached CDN bandwidth absorbs asset spikes before they touch an origin VM like `e2-micro`.
