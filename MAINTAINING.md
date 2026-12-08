# Maintaining Free Dev Tools

For the step-by-step owner checklist with all links, see [SETUP.md](SETUP.md).

The project runs itself. This page covers the one-time setup and the rules that keep it at $0.

## One-time setup

1. **Repository settings** (already done by the setup script):
   - Settings → Pages → Source: **GitHub Actions**
   - Settings → Actions → General → Workflow permissions: allow GitHub Actions to **create and approve pull requests** (needed by the submission bot)
   - Labels: `new-tool`, `needs-info`, `free-plan-alert`
2. **Free AI keys**: put them all in **one** repository secret named `ENV_FILE`, in `.env` format (`KEY=value` per line; details in [SETUP.md](SETUP.md)). Any of these keys; more keys = more resilience:

   | Key | Where to get it (free, no card) |
   |---|---|
   | `GROQ_API_KEY` | console.groq.com → API Keys |
   | `GEMINI_API_KEY` | aistudio.google.com → Get API key |
   | `OPENROUTER_API_KEY` | openrouter.ai → Keys |
   | `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` | dash.cloudflare.com → Workers AI (optional) |
   | `MISTRAL_API_KEY` | console.mistral.ai (optional, needs phone verification) |

   With no keys the bot still checks every link and rebuilds the site; it just can't verify free plans or write guides.
3. **Google Search Console** (optional, recommended): add `https://saidixitn.github.io/free-dev-tools/` as a URL-prefix property,
   choose the "HTML tag" method and put the `content` value into `seo.google_site_verification` in `data/config.yml`.
   After the next deploy, verify and submit `sitemap.xml`.

## Rules that keep it at $0

- Keep the repository **public**. Actions minutes are unlimited only for public repositories.
- Never enable billing on the Google project behind the Gemini key. Without billing Google can only refuse requests, never charge.
- Don't add a card or credits to Groq, OpenRouter, Cloudflare or Mistral. Hitting a free limit then just returns HTTP 429 and the bot moves to the next provider.

## Schedules and budgets

| What | When | Limit |
|---|---|---|
| `update.yml` | 00:23, 06:23, 12:23, 18:23 UTC | each run checks ~¼ of the list; every tool at least daily |
| AI calls | per run / per day | 40 / 150 (`data/config.yml` → `ai`), tracked in `data/ai_usage.json` |
| Weekly report | first run on/after Monday | written once per week, after the first 6 days of data |
| Category guide | at most one per day | each guide refreshed every 14+ days, only when AI is available |

## Commands

```bash
python -m freedevtools validate          # check data/tools/*.yml
python -m freedevtools run --shard all   # full verification pass (add --no-ai or --dry-run)
python -m freedevtools build             # build the site into site/ and refresh README.md
python -m unittest discover -s tests     # tests
```

## How decisions are made

- A link is **dead** only after two consecutive 404/410/DNS failures. 401/403/429/503 mean "blocked", never dead.
- AI verdicts count only if their quoted evidence is found word for word in the page text.
- Free plan corrections are applied automatically and logged in `data/changes.jsonl`.
- A **removal** needs two agreeing checks on different days (a different AI provider is tried first). Meanwhile an issue labeled `free-plan-alert` is open; it closes itself if a later check finds the free plan.
- A website unreachable for 14 days moves to the Graveyard.
- Suggestions from accounts older than 30 days are merged automatically when AI confidence is at least 0.85 and the quote checks out; everything else waits as a pull request. Set `submissions.auto_merge: false` in `data/config.yml` to review everything by hand.
