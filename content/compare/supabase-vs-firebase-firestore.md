---
title: 'Supabase vs Firebase Firestore: free plans compared'
date: '2027-01-02'
category: databases
a: supabase
b: firebase-firestore
description: 'Supabase vs Firebase Firestore free tier: limits, credit card and which
  to pick, checked against both plans pages.'
---

Supabase free gives 2 active projects, 500 MB database, 1 GB file storage, 5 GB egress, 50,000 monthly active users and pauses projects after one week of inactivity; no credit card is required. Firebase Firestore Spark offers 1 GiB total storage, 50,000 reads, 20,000 writes and 20,000 deletes per day, also with no credit card, but has no project pause rule and no explicit egress cap listed. Both plans are limited by usage caps, but Supabase adds a project‑count limit and automatic pause, while Firestore caps daily operation counts.

## Choose Supabase if
Supabase fits a small team building a relational app that needs Postgres features, file storage and occasional egress, and can tolerate projects being paused after a week of inactivity.

## Choose Firebase Firestore if
Firestore fits a mobile or web app that relies on realtime NoSQL reads/writes within the daily limits and does not need project‑level pause handling.
