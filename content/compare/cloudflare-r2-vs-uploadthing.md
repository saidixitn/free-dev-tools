---
title: 'Cloudflare R2 vs UploadThing: free plans compared'
date: '2026-12-24'
category: storage-cdn
a: cloudflare-r2
b: uploadthing
description: 'Cloudflare R2 vs UploadThing free tier: limits, credit card and which
  to pick, checked against both plans pages.'
---

Cloudflare R2 free tier gives 10 GB‑month storage, 1 million Class A and 10 million Class B operations per month, and no egress fees, but requires a credit card at sign‑up. UploadThing free tier offers 2 GB of storage, no credit card needed, and does not mention operation or egress limits. R2’s free tier applies only to Standard storage and includes free delete‑type operations, while UploadThing’s free tier has no listed caps beyond storage size.

## Choose Cloudflare R2 if
R2 is better for a serverless app that needs S3‑compatible storage, high request volume, and free outbound bandwidth, assuming the developer can provide a credit card.

## Choose UploadThing if
UploadThing fits a small TypeScript front‑end project that only needs a few gigabytes of file uploads and wants to avoid any credit‑card onboarding.
