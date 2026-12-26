---
title: 'Supabase vs Cloudflare D1: free plans compared'
date: '2026-12-26'
category: databases
a: supabase
b: cloudflare-d1
description: 'Supabase vs Cloudflare D1 free tier: limits, credit card and which to
  pick, checked against both plans pages.'
---

Supabase free gives 2 active projects, 500 MB database, 1 GB file storage, 5 GB egress, 50,000 MAU and pauses projects after one week of inactivity; no credit card is required. Cloudflare D1 free offers 5 GB total storage, 5 million rows read and 100,000 rows written per day, no egress or bandwidth charges, and also requires no credit card. Supabase caps are per‑project with a pause rule, while D1 caps are daily row limits and a total storage limit without automatic pausing.

## Choose Supabase if
Supabase fits a small web app that needs relational queries, auth, file storage and predictable egress, and can tolerate a project being paused after a week of no traffic.

## Choose Cloudflare D1 if
Cloudflare D1 fits a lightweight API or edge function that needs fast SQLite reads/writes, stays within daily row limits, and benefits from zero egress costs.
