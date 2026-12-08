# Setup checklist (owner's to-do list)

Everything you need to do, in order. Total time: about 10–15 minutes, once. Everything here is **free, and none of it needs a credit card**.

Repository: https://github.com/saidixitn/free-dev-tools
Website: https://saidixitn.github.io/free-dev-tools/

---

## ✅ Already done for you

- Public repository created and pushed
- GitHub Pages turned on (source: GitHub Actions)
- Actions allowed to open pull requests (for the tool-suggestion bot)
- Labels created: `new-tool`, `needs-info`, `free-plan-alert`
- First verification run started
- Profile README updated with live badges

---

## 1. Get free AI keys (10 minutes)

The bot uses AI to check that each tool's free plan still matches the list. Get **at least two** keys so one can take over when the other hits its daily limit. Groq + Gemini is the recommended pair.

| # | Provider | Sign up / create key | Key name in `.env` | Needed? |
|---|---|---|---|---|
| 1 | **Groq** | https://console.groq.com/keys → *Create API Key* | `GROQ_API_KEY` | ⭐ Recommended |
| 2 | **Google Gemini** | https://aistudio.google.com/apikey → *Create API key* | `GEMINI_API_KEY` | ⭐ Recommended |
| 3 | OpenRouter | https://openrouter.ai/settings/keys → *Create Key* | `OPENROUTER_API_KEY` | Optional backup |
| 4 | Cloudflare Workers AI | https://dash.cloudflare.com/profile/api-tokens → *Create Token* → template **"Workers AI"**. Account ID: https://dash.cloudflare.com → right sidebar on any zone, or *Workers & Pages* overview | `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` | Optional backup |
| 5 | Mistral | https://console.mistral.ai/api-keys (choose the free *Experiment* plan; needs phone verification) | `MISTRAL_API_KEY` | Optional backup |

**Important for $0:**
- Gemini: do **not** click "Set up billing" or link a billing account to the Google project. Without billing it can never charge you.
- Groq, OpenRouter, Cloudflare, Mistral: do **not** add a card or buy credits. Hitting a free limit just pauses that provider for the day.

## 2. Add all keys to GitHub as ONE secret (2 minutes)

All keys go into a single secret called **`ENV_FILE`**, written exactly like a `.env` file. The workflows turn it into a `.env` file while they run and delete it afterwards.

1. Copy this template into a text editor and paste in the keys you got in step 1. Leave a line empty (or delete it) if you skipped that provider:

   ```dotenv
   GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   GEMINI_API_KEY=AIzaxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
   OPENROUTER_API_KEY=
   CLOUDFLARE_API_TOKEN=
   CLOUDFLARE_ACCOUNT_ID=
   MISTRAL_API_KEY=
   ```

   Rules: one `KEY=value` per line, no spaces around `=`, no quotes needed.
2. Open https://github.com/saidixitn/free-dev-tools/settings/secrets/actions/new
3. **Name:** `ENV_FILE`. **Secret:** paste the whole block from step 1 (all lines at once).
4. Click **Add secret**.

To add or change a key later: open https://github.com/saidixitn/free-dev-tools/settings/secrets/actions → `ENV_FILE` → ✏️ **Update**, and paste the full block again. GitHub never shows a secret's old value, so keep your filled-in block somewhere private, like a password manager.

Never paste keys into code, issues or commits.

## 3. Run the bot once with AI (1 minute)

1. Open https://github.com/saidixitn/free-dev-tools/actions/workflows/update.yml
2. Click **Run workflow** → shard: `all` → **Run workflow**
3. After 2–5 minutes, open the run. The log line `AI providers: groq, gemini` confirms the keys work, and `verified N` shows how many free plans were confirmed.

The first few days, the bot audits all ~180 tools (about 40 per run, within the free limits), so the "verified" count climbs from 0 to most of the list.

## 4. Google Search Console, so your site shows up on Google (5 minutes, recommended)

1. Open https://search.google.com/search-console → **Add property** → choose **URL prefix**
2. Enter `https://saidixitn.github.io/free-dev-tools/`
3. Choose the **HTML tag** method. Copy only the `content="..."` value, for example `abc123XYZ`.
4. Put it in [`data/config.yml`](data/config.yml):
   ```yaml
   seo:
     google_site_verification: "abc123XYZ"
   ```
   Edit it on GitHub directly: https://github.com/saidixitn/free-dev-tools/edit/main/data/config.yml → **Commit changes**. The site redeploys automatically in about 1 minute.
5. Back in Search Console click **Verify**.
6. Go to **Sitemaps** → enter `sitemap.xml` → **Submit**.

Bing is pinged automatically after every update (IndexNow). Optionally import the site from Search Console into https://www.bing.com/webmasters too.

## 5. Make the project visible (5 minutes, optional but worth it)

- **Pin it on your profile:** https://github.com/saidixitn → *Customize your pins* → tick `free-dev-tools`.
- **Share it once:** a short post on LinkedIn / X / Reddit (r/webdev, r/SideProject) with the website link. The Graveyard page is the most shareable part.
- **Get listed:** open a pull request adding the site to lists like `awesome-*` lists for developer resources.

## 6. That's it

From now on it runs by itself:

| What | When |
|---|---|
| Link and free-plan checks | every hour at :23 UTC; each tool is re-read every 4 hours |
| "X vs Y" free plan comparisons | up to 8 per day, one per run (needs an AI key) |
| Category guides | up to 1 per day (needs an AI key) |
| Weekly report | every Monday, after the first week |
| Tool suggestions from visitors | reviewed by the bot within minutes |

**Optional things you might see:**
- An issue labeled `free-plan-alert`: a tool may have dropped its free plan. Nothing to do; it closes itself or the tool moves to the Graveyard after a second check. Close it yourself if you know it's wrong.
- A pull request named `Add <tool>`: a visitor suggestion the bot wasn't sure about. Click **Merge** if it looks right, or close it.

---

## Running it on your own computer (optional)

Only needed if you want to run or change the bot locally.

```bash
git clone https://github.com/saidixitn/free-dev-tools.git
cd free-dev-tools
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # then paste your keys into .env
.venv/bin/python -m freedevtools run --shard all --dry-run   # test without saving anything
.venv/bin/python -m freedevtools build                       # build the site into site/
```

`.env` format (this file is ignored by git, so your keys never get committed):

```dotenv
# Free AI keys. Leave a line empty if you don't have that key.
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
GEMINI_API_KEY=AIzaxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
OPENROUTER_API_KEY=sk-or-v1-xxxxxxxxxxxxxxxxxxxxxxxx
CLOUDFLARE_API_TOKEN=
CLOUDFLARE_ACCOUNT_ID=
MISTRAL_API_KEY=

# Optional: force specific models (comma separated) instead of automatic selection
# AI_MODEL_GROQ=openai/gpt-oss-120b
# AI_MODEL_GEMINI=gemini-flash-lite-latest
```

## Troubleshooting

| Problem | Fix |
|---|---|
| Website shows 404 | Wait for the first **Update** or **Deploy site** run to finish: https://github.com/saidixitn/free-dev-tools/actions |
| Log says `AI providers: none (template mode)` | The `ENV_FILE` secret is missing, or the key names inside it are misspelled. Compare with the template in step 2 |
| `HTTP 429` lines in the log | A provider hit its free daily limit. Normal; the next provider takes over and the budget resets daily |
| Scheduled runs stopped | GitHub pauses schedules after 60 days with no activity. The bot commits every run, so this shouldn't happen; if it does, open the Actions tab and click **Enable workflow** |
| Tool suggestion bot didn't reply | Check https://github.com/saidixitn/free-dev-tools/settings/actions → *Workflow permissions* → "Allow GitHub Actions to create and approve pull requests" is ticked |
