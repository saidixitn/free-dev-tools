---
title: 'Render vs Google Cloud Run: free plans compared'
date: '2026-12-17'
category: app-hosting
a: render
b: google-cloud-run
description: 'Render vs Google Cloud Run free tier: limits, credit card and which
  to pick, checked against both plans pages.'
---

Render’s free tier gives 750 instance hours per month, spins down services after 15 minutes of inactivity, includes 5 GB of bandwidth and requires no credit card. Google Cloud Run’s free tier is always‑on, offers 2 million requests, 180,000 vCPU‑seconds and 360,000 GiB‑seconds per month, but a credit card is required at sign‑up. Render pauses idle services, while Cloud Run never pauses but bills per usage beyond the free caps.

## Choose Render if
Render is a better fit for a hobby web app that can tolerate cold starts and needs a simple free bandwidth allowance without providing payment details.

## Choose Google Cloud Run if
Cloud Run suits a low‑traffic API that needs instant response without cold‑start latency and can stay within the request and compute free quotas.
