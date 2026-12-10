# freedevtools: SEO, design and structure plan

Audited 2026-12-10 against a local build of `de566ab` (220 pages). Every claim below comes from the built HTML or from browsing the pages at 1280px and 375px.

---

## 1. Where it stands

**Already strong (keep it):**
- Clear page model: one page per tool (`/tool/x/`), one per category, comparisons, a graveyard, a changelog and a blog.
- Every page has a canonical URL, Open Graph tags and JSON-LD. Tool pages carry `SoftwareApplication`, `Offer`, `FAQPage` and `BreadcrumbList` markup.
- A `sitemap.xml` with 220 URLs and `lastmod` dates, a `robots.txt` that points to it, an RSS feed, a Search Console tag and an IndexNow key.
- Tool pages answer first: the H1 is "Is Supabase free?" and the next line says "Yes." with the limits. This is exactly how people search.
- Freshness is real: "Checked Dec 9, 2026" is visible on the page. Most competing lists (free-for.dev and its forks, dev.to roundups) don't have that.

**What's broken or holding it back:**

| # | Issue | Where | Impact |
|---|---|---|---|
| 1 | **The home page has no `<h1>`.** The hero text is in plain elements. | `site.py` `home()` | High: the most important page has no main heading |
| 2 | **No navigation on mobile.** `.links` is `display:none` at 375px, with no menu button. | `layout()` + CSS | High: mobile visitors can only use search |
| 3 | **206 of 220 titles are over 60 characters**, mostly because of the `" \| Free Dev Tools"` suffix. Google cuts them off and adds the site name anyway. | every `write()` call | Medium |
| 4 | **Tool descriptions say "free plan: …limits.. Verified daily…"**: there's a double period, and "Verified daily" also appears on tools whose status is "free plan not yet verified" (for example Cloudflare Pages). | `tool()` line ~1537 | Medium: hurts trust, and Google may rewrite the snippet |
| 5 | 69 descriptions are over 160 characters. The home description is 194. | home, tool pages | Medium |
| 6 | One shared `og.png` for all 220 pages | `layout()` | Medium: social and Discord shares all look the same |
| 7 | There's no privacy policy, terms, disclaimer, contact or "submit a tool" page. The footer has only 4 links. | footer | Medium for trust, plus legal cover for showing logos and limits |
| 8 | `/reads/` and `/blog/` overlap ("Writing" and "Reads" are two hubs for the same content) | nav | Low/medium: splits internal links |
| 9 | Sends a `preconnect` to `www.google.com` for no reason, loads Google Fonts from Google's servers, and ships 123 KB of CSS and 59 KB of motion JS on every page | `layout()` | Low/medium: Core Web Vitals, and a privacy note |
| 10 | Hosted on the `github.io/free-dev-tools/` subpath | config | High over time: no domain of its own to build authority on |

---

## 2. What people actually search, and the page that answers each

Developers search in a few repeatable patterns. Each pattern should map to **one** page type, so pages don't compete with each other.

| Search pattern (examples) | Intent | Page that should rank | Status |
|---|---|---|---|
| "is supabase free", "supabase free tier limits", "supabase pricing free plan" | Check one tool | `/tool/supabase/` | ✅ exists, retitle |
| "free postgres hosting", "free database hosting", "best free X for developers" | Choose within a category | `/category/databases/` | ✅ exists, retitle |
| "supabase vs neon free tier" | Pick between two | `/compare/a-vs-b/` | ✅ 7 so far; grow toward top pairs |
| "heroku free alternative", "vercel alternatives free", "firebase alternative free" | Leaving a tool | **`/alternatives/{tool}/`** | ❌ new (181 pages, built from the same data) |
| "free hosting for node.js", "free python hosting", "host discord bot free", "free hosting for next.js" | A stack or use case | **`/for/{use-case}/`** | ❌ new (start with about 15, needs tags in the data) |
| "free api no credit card", "free llm api without credit card", "free vps no credit card" | No card | **`/no-credit-card/`** plus a filter for each category | ❌ new (174 of 181 tools qualify) |
| "planetscale free tier removed", "heroku free tier ended" | News about a free tier that ended | `/graveyard/` → **one page per entry** | ⚠️ only a single list page |
| "free tier changes 2026", "free tiers cut this month" | News or roundups | **`/changes/2026-12/`** monthly report from `changes.jsonl` | ❌ new, and the easiest to earn links |

Search volumes aren't measured here, since there's no keyword tool in this setup. The patterns come from autocomplete-style phrasing and from what currently ranks. After launch, use Search Console's Queries report at week 4 and week 8 to re-rank priorities.

---

## 3. Meta titles and descriptions: templates for each page type

Rules: titles ≤ 60 characters with the main keyword first. Drop the `| Free Dev Tools` suffix whenever the title is over 50 characters. Descriptions are 120–155 characters and must contain a real number and say how fresh the data is. Never claim "verified" unless the status is verified.

**Home**
- Title: `Free Developer Tools: 181 Free Tiers, Checked Daily` (51)
- Desc: `181 free tiers for hosting, databases, auth, email and AI APIs. Limits re-checked against each pricing page 6× a day. Card-required plans flagged.` (~150)

**Tool** (`/tool/{slug}/`). Titles target both "is X free" and "X free tier":
- Title: `{Name} Free Tier: Limits & Pricing ({Mon} {YYYY})`, falling back to `{Name} Free Tier Limits ({YYYY})` when over 60
- Desc (verified): `Yes, {Name} is free: {limit summary, cut at a word boundary to about 90 chars}. {No card needed / Card required}. Checked {Mon D}.`
- Desc (unverified): `{Name} lists a free plan: {summary}. {card}. Link checked {Mon D}; limits being re-verified.`
- Desc (removed): `No. {Name} ended its free plan on {date}. Free alternatives: {top 3 peers}.`
- Fix: remove the trailing period from `answer` before adding text (the `..` bug).

**Category** (`/category/{slug}/`): `{N} Free {Keyword} Options (No Card) — 2026` when ≤ 60. Pick the keyword for each category by what people type, not by our internal name:

| Category | Main keyword in the title |
|---|---|
| static-hosting | Free Static Website Hosting |
| app-hosting | Free Backend & App Hosting (Heroku alternatives) |
| databases | Free Database Hosting (Postgres, MySQL, Redis) |
| auth | Free Auth Providers |
| ai-apis | Free LLM & AI APIs |
| ai-infra | Free Vector Databases & AI Infra |
| email | Free Email APIs & SMTP |
| storage-cdn | Free Object Storage & CDN (S3 alternatives) |
| backend-services | Free Backend-as-a-Service |
| ci-cd | Free CI/CD (Build Minutes) |
| monitoring | Free Uptime & Error Monitoring |
| analytics | Free Website Analytics |
| dev-tools | Free Developer Tools |
| testing-quality | Free Testing & Code Quality Tools |
| networking-security | Free DNS, SSL & Security Tools |
| design | Free Design Tools for Developers |
| docs-collaboration | Free Docs & Collaboration Tools |
| apis-data | Free Public APIs (Weather, Maps, Data) |

**Compare**: `{A} vs {B} Free Tier (2026): Limits Compared` / `{A} gives {x}, {B} gives {y}. Which free plan fits a side project, and which needs a card. Checked {date}.`

**Alternatives (new)**: `{N} Free {Name} Alternatives (2026)` / `Free plans that replace {Name}: {top 3 with one limit each}. No card needed for {k} of them.`

**Graveyard entry (new)**: `{Name} Free Tier Ended: What to Use Instead` / `{Name} removed its free plan on {date}. Here are {N} free alternatives with current limits.`

**Monthly changes (new)**: `Free Tier Changes, {Month YYYY}: {k} Cuts, {j} Upgrades` (a number in the title gets clicked).

**Static pages**: About → `How We Verify Free Tiers: Methodology`. Directory → `All 181 Free Developer Tools, Searchable`. Graveyard → `Free Tier Graveyard: Every Dead Developer Free Plan`.

Add a build-time check, a unit test in `tests/` that fails when any title is over 60 characters, any description is outside 70–160, or any title or description is a duplicate.

---

## 4. Sitemap and technical SEO

- **Sitemap**: keep it auto-generated. Change it to a **sitemap index** with one child sitemap per page type (`sitemap-tools.xml`, `-categories`, `-compare`, `-blog`, `-pages`), so Search Console shows indexing per type. Only change a URL's `lastmod` when its content actually changes. The tool data already tracks this, so stop stamping today's date on every build for pages that didn't change. Include the new page types and the legal pages; leave out `404.html`.
- **robots.txt**: fine as it is. Add `Disallow: /search.json`.
- **IndexNow** reaches Bing and Yandex only. Also submit the sitemap in Google Search Console and Bing Webmaster Tools.
- **Structured data**: keep `SoftwareApplication` + `Offer(price 0)`. Google no longer shows FAQ rich results for most sites, so don't count on them. Add `BreadcrumbList` to category, compare and blog pages (tool pages already have it). Add `dateModified` everywhere.
- **Open Graph images**: generate one PNG for each tool and compare page at build time (tool name, "Free: Yes" and its headline limit). This is the biggest lift for click-through on social and Discord.
- **Performance**: self-host the two fonts as subset woff2 files, drop the `www.google.com` preconnect, minify the CSS and JS, and load `motion.js` only on pages that use it. Target Lighthouse ≥ 95 on mobile.
- **Custom domain (the one decision with a cost)**: a domain like `freedevtools.dev` costs about $10–15/yr. Search authority builds on your own domain instead of a shared `github.io` subpath, and URLs get shorter. GitHub Pages supports custom domains for free. If you'd rather stay at $0, keep `github.io`, which still works, just with a lower ceiling. Decide this **before** building backlinks, because moving later costs ranking (GitHub Pages can't do 301 redirects).

---

## 5. Navigation, footer and pages

**Navbar (desktop):**
```
freedevtools   Categories ▾   Directory   Compare   Guides   Graveyard        [Search ⌘K]  [Submit a tool]  ◐
```
- **Categories ▾** opens a mega menu of all 18 categories, each with an icon and tool count. It's the strongest internal link block on the site.
- **Guides** merges `/blog/` and `/reads/` into one hub. Keep `/blog/` posts at their URLs and make `/reads/` the single hub page, or the other way round, but not both in the nav.
- Changelog and Methodology move to the footer.
- **Submit a tool** links to the existing GitHub issue form (`submit.yml`). It brings in new data and shows the site is active.

**Mobile:** a hamburger button with the same items as a full-screen sheet, with search at the top. Required: today mobile has no nav at all.

**Footer, in 4 columns:**
| Categories | Popular | Resources | About |
|---|---|---|---|
| all 18 | top 8 tools + top 4 comparisons | Guides, Compare, No-card tools, Graveyard, Changelog, RSS | Methodology, Editorial policy, Privacy, Terms, Contact, GitHub |

**New pages:**
- `/privacy/`: what the site collects. Today that's Google Fonts (your IP goes to Google), `localStorage` for the theme, and nothing else. Self-hosting the fonts makes this "nothing".
- `/terms/`: data is informational and limits can change, so check the provider. Not affiliated with any provider; names and logos belong to their owners. Explains the open data licence.
- `/editorial-policy/`: how tools get in or out, the 6× daily checks, how AI is used and supervised, corrections, and no paid placements. This is the main trust signal for a list site.
- `/contact/`: GitHub issues plus one email or form link.
- `/submit/`: an explanation page that leads to the issue form.
- `/no-credit-card/`, `/alternatives/{tool}/`, `/for/{use-case}/`, graveyard entry pages, and monthly change reports (section 2).

---

## 6. Design

What works: the editorial black-and-cream system, the answer-first tool hero ("Yes." with the limits), the dark data bands and the mono metadata. It's distinctive and doesn't look templated. Keep it.

Fixes, in order:
1. **Home hero**: make the headline a real `<h1>` and one readable sentence. Today it reads "Every free tool for builders / [stripes] Hosting Databases AI & Auth / ships for $0." On mobile the graphic splits the sentence in two, and at 1280px "ships for $0." runs to the edge of the screen. Put a **search box and category chips in the hero**, since most visitors come to find something.
2. **Home logo band**: in my scroll test the big black band showed only two logos. Check that it fills in without scroll-triggered animation, and that it isn't just empty space with reduced motion turned on.
3. **Tool page**: above the fold, add a compact limits table (storage / requests / seats / pause rules), "Card required: No" and a **"Free alternatives"** row linking to 3 peers. That internal linking also helps SEO.
4. **Type hierarchy** on About, Compare, Blog and Graveyard: the design hook flagged that heading and body sizes are too close. Add one stronger step for H2s in long-form pages, and cap line length at about 70 characters.
5. **Mobile nav** (above), and check tap targets of 44px or more on the chips and filters.
6. Keep at most one moving element per screen (per your design standard). The home page currently has the motion band, logo float and letters in the footer. Turn off what doesn't help scanning.

---

## 7. Getting links (rankings need them, not just good pages)

- **Monthly "Free tier changes" report**: post a summary to r/webdev, r/selfhosted, Hacker News and dev.to, with the canonical URL set to your site.
- **A post when a free tier dies**, the same day, using a graveyard page. These spread fast and earn links.
- **A badge for tool vendors** ("Free plan verified by freedevtools"). Vendors like linking to proof that their plan is free.
- The GitHub repo README already ranks on GitHub. Keep every README row linking to its `/tool/` page (it already does).
- Keep the site free of affiliate links. That's part of what sets it apart, so say so on the editorial policy page.

---

## 8. Phased rollout

**Phase 1: fixes (about 1 day)**
- [ ] Home `<h1>` and hero search
- [ ] Mobile hamburger nav
- [ ] Title and description templates (section 3), the `..` bug, honest "verified" wording
- [ ] Test that guards title and description lengths and duplicates
- [ ] Footer with 4 columns; Privacy, Terms, Editorial policy, Contact and Submit pages
- [ ] Remove the `www.google.com` preconnect

**Phase 2: new page types (about 1 week)**
- [ ] `/alternatives/{tool}/` ×181
- [ ] `/no-credit-card/` hub plus a filter for each category
- [ ] One page per graveyard entry
- [ ] Monthly changes reports
- [ ] Sitemap index split by type; real `lastmod`
- [ ] A generated OG image for each page
- [ ] Self-hosted fonts and minified assets

**Phase 3: growth (ongoing)**
- [ ] Custom domain decision, made **before** outreach
- [ ] `/for/{use-case}/` pages (needs `tags:` added to `data/tools/*.yml`)
- [ ] More comparisons: the top 2–3 pairs in each category
- [ ] Search Console review at weeks 4 and 8; rewrite the titles of pages with high impressions but low clicks
- [ ] Outreach cadence from section 7
