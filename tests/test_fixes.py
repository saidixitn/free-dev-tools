"""Regression tests for fixes across fetch, ai, catalog, watch, cli, content, submit, readme, view, markdown, and site."""
from __future__ import annotations

import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from freedevtools import ai, catalog, cli, content, fetch, github, markdown, readme, site, submit, view, watch


class FetchFixTests(unittest.TestCase):
    def test_get_handles_http_exception(self):
        with mock.patch("freedevtools.fetch.urllib.request.urlopen",
                        side_effect=http.client.IncompleteRead(b"partial")):
            resp = fetch.get("https://example.com/pricing")
        self.assertIsNone(resp.status)
        self.assertEqual(resp.error, "connection")

    def test_decode_strips_quotes_around_charset(self):
        raw = "café".encode("latin-1")
        decoded = fetch._decode(raw, 'text/html; charset="latin-1"')
        self.assertEqual(decoded, "café")

    def test_allowed_by_robots_thread_safe(self):
        calls = 0
        lock = threading.Lock()

        def fake_get(url, timeout=10):
            nonlocal calls
            with lock:
                calls += 1
            time.sleep(0.01)
            return fetch.Response(url, 200, url, "User-agent: *\nDisallow: /private\n")

        with mock.patch.dict(fetch._robots_cache, {}, clear=True), \
             mock.patch("freedevtools.fetch.get", side_effect=fake_get):
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(
                    fetch.allowed_by_robots,
                    [f"https://robots-thread.example/p/{i}" for i in range(16)],
                ))
            self.assertTrue(all(results))
            self.assertFalse(fetch.allowed_by_robots("https://robots-thread.example/private/x"))


class AIFixTests(unittest.TestCase):
    def _fresh_ai(self):
        with mock.patch.object(ai, "USAGE_FILE", Path("/nonexistent/ai_usage.json")):
            return ai.AI(max_per_run=10, max_per_day=10, enabled=True)

    def test_chat_handles_http_exception_and_falls_back(self):
        inst = self._fresh_ai()
        inst.models = {"groq": ["llama-3.3-70b-versatile"], "gemini": ["gemini-flash-latest"]}
        calls = []

        def fake_request(url, key, payload=None, timeout=90):
            calls.append(url)
            if "groq" in url:
                raise http.client.BadStatusLine("bad")
            return {"choices": [{"message": {"content": '{"verdict": "matches"}'}}]}

        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "k1", "GEMINI_API_KEY": "k2"}, clear=False), \
             mock.patch("freedevtools.ai._request", side_effect=fake_request):
            res, provider = inst.chat("sys", "usr", max_tokens=600)
        self.assertEqual(res, {"verdict": "matches"})
        self.assertEqual(provider, "gemini")
        self.assertEqual(len(calls), 2)

    def test_chat_respects_max_tokens_for_non_reasoning_and_floors_reasoning(self):
        inst = self._fresh_ai()
        inst.models = {"groq": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"]}
        seen_tokens = []

        def fake_request(url, key, payload=None, timeout=90):
            seen_tokens.append(payload["max_tokens"])
            if payload["model"] == "llama-3.3-70b-versatile":
                return {"choices": [{"message": {"content": "not json"}}]}
            return {"choices": [{"message": {"content": '{"ok": true}'}}]}

        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "k1"}, clear=False), \
             mock.patch("freedevtools.ai._request", side_effect=fake_request):
            res, _ = inst.chat("sys", "usr", max_tokens=400)
        self.assertEqual(res, {"ok": True})
        self.assertEqual(seen_tokens, [400, 1500])


class CatalogFixTests(unittest.TestCase):
    def test_load_catalog_normalizes_null_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools_dir = Path(tmp) / "tools"
            tools_dir.mkdir()
            (tools_dir / "dev-tools.yml").write_text(
                "category:\n"
                "  slug: dev-tools\n"
                "  name: Dev Tools\n"
                "  description: Developer utilities.\n"
                "tools:\n"
                "  - name: Null Tool\n"
                "    url: https://nulltool.example\n"
                "    pricing_url: null\n"
                "    description: A tool with explicit nulls.\n"
                "    free_tier: Free forever.\n"
                "    tags: null\n"
            )
            cfg_file = Path(tmp) / "config.yml"
            cfg_file.write_text("category_order: [dev-tools]\n")
            with mock.patch.object(catalog, "TOOLS_DIR", tools_dir), \
                 mock.patch.object(catalog, "CONFIG_FILE", cfg_file):
                cats = catalog.load_catalog()
        tool = cats[0]["tools"][0]
        self.assertEqual(tool["pricing_url"], "https://nulltool.example")
        self.assertEqual(tool["tags"], [])
        self.assertEqual(catalog.validate(cats), [])

    def test_validate_rejects_empty_slug_bad_tags_and_missing_pricing_url(self):
        cats = [{
            "file": "dev-tools.yml",
            "slug": "dev-tools",
            "name": "Dev Tools",
            "description": "Tools",
            "tools": [{
                "name": "!!!",
                "slug": "",
                "url": "https://example.com",
                "pricing_url": "http://example.com/pricing",
                "description": "Desc",
                "free_tier": "Free",
                "tags": "not-a-list",
            }, {
                "name": "No Pricing",
                "slug": "no-pricing",
                "url": "https://example.org",
                "pricing_url": "",
                "description": "Desc",
                "free_tier": "Free",
                "tags": [],
            }],
        }]
        problems = catalog.validate(cats)
        joined = "\n".join(problems)
        self.assertIn("empty slug", joined)
        self.assertIn("pricing_url must start with https://", joined)
        self.assertIn("tags must be a list of strings", joined)
        self.assertIn("missing 'pricing_url'", joined)


class WatchFixTests(unittest.TestCase):
    def setUp(self):
        github.enabled = lambda: False

    def _run(self, replies=None, status=None, dry_run=True):
        cats = catalog.load_catalog()
        tool = next(t for c in cats for t in c["tools"] if t["slug"] == "supabase")
        from tests.test_verify_flow import FakeAI
        run = watch.Run(cats, status or {"tools": {}, "meta": {}}, catalog.load_config(),
                        FakeAI(replies or []), dry_run=dry_run)
        return run, tool

    def test_numbers_on_page_rejects_substring_numbers(self):
        lines = ["Free tier includes 500 GB bandwidth and 100 requests"]
        self.assertFalse(watch.numbers_on_page("50 GB bandwidth", lines))
        self.assertFalse(watch.numbers_on_page("10 requests", lines))
        self.assertTrue(watch.numbers_on_page("500 GB and 100 requests", lines))
        self.assertTrue(watch.numbers_on_page("50000 users", ["50,000 monthly active users"]))

    def test_dry_run_never_calls_github_comment_on_clear_or_bury(self):
        run, tool = self._run(dry_run=True)
        st = {"flag": {"kind": "removed", "since": "2026-01-01", "issue": 42,
                       "checks": [{"date": "2026-01-01", "provider": "groq", "evidence": "gone"}]}}
        with mock.patch("freedevtools.watch.github.comment") as m_comment, \
             mock.patch("freedevtools.watch.save_graveyard") as m_grave, \
             mock.patch("freedevtools.watch.save_category") as m_cat:
            run._clear_flag(tool, dict(st))
            run._bury(tool, st, "No free plan", "gemini")
        m_comment.assert_not_called()
        m_grave.assert_not_called()
        m_cat.assert_not_called()

    def test_fetch_tool_checks_robots_on_homepage_and_classifies_network_error(self):
        tool = {"name": "Acme", "slug": "acme", "url": "https://acme.example",
                "pricing_url": "https://acme.example/pricing"}
        with mock.patch("freedevtools.watch.fetch.allowed_by_robots", side_effect=[False, True]), \
             mock.patch("freedevtools.watch.fetch.get_with_retry",
                        return_value=fetch.Response(tool["pricing_url"], None, error="timeout")):
            res = watch.fetch_tool(tool)
        self.assertEqual(res.link_state, "blocked")
        self.assertEqual(res.plan_state, "error")

    def test_apply_link_preserves_dead_and_ok_on_blocked(self):
        run, tool = self._run()
        run.status["tools"][tool["slug"]] = {"link": "dead", "dead_since": "2026-12-01", "fail_streak": 2}
        run._apply_link(watch.Fetched(tool, "blocked", 403, None))
        st = run.status["tools"][tool["slug"]]
        self.assertEqual(st["link"], "dead")
        self.assertEqual(st["dead_since"], "2026-12-01")
        self.assertEqual([e for e in run.events if e["type"] == "link_recovered"], [])

    def test_same_day_flag_does_not_fall_through_to_changed_ai_call(self):
        status = {"tools": {}, "meta": {}}
        run, tool = self._run([("groq", {"verdict": "matches", "evidence": "500 MB database size", "confidence": 0.9})],
                              status=status)
        status["tools"][tool["slug"]] = {
            "link": "ok",
            "checked": run.when,
            "flag": {"kind": "removed", "since": run.today, "issue": None,
                     "checks": [{"date": run.today, "provider": "groq", "evidence": "none"}]},
        }
        fetched = watch.Fetched(tool, "ok", 200, tool["url"], plan_state="ok", plan_via="direct",
                                lines=["Free", "500 MB database size", "50,000 monthly active users"],
                                old_lines=["Old", "Lines"], changed=True)
        run.verify([fetched])
        self.assertEqual(run.ai.run_calls, 0)

    def test_ungrounded_reaudit_preserves_previous_evidence(self):
        status = {"tools": {}, "meta": {}}
        run, tool = self._run([("groq", {"verdict": "no_free_tier", "evidence": "Invented quote not on page",
                                         "confidence": 0.99})], status=status)
        status["tools"][tool["slug"]] = {
            "link": "ok",
            "verified": "2026-01-01T00:00:00Z",
            "audit": {"time": "2026-01-01T00:00:00Z", "verdict": "matches", "evidence": "500 MB database size"},
        }
        fetched = watch.Fetched(tool, "ok", 200, tool["url"], plan_state="ok", plan_via="direct",
                                lines=["Free", "500 MB database size", "50,000 monthly active users"],
                                changed=True)
        run.verify([fetched])
        st = run.status["tools"][tool["slug"]]
        self.assertEqual(st["audit"]["verdict"], "unclear")
        self.assertEqual(st["audit"]["evidence"], "500 MB database size")


class CLIFixTests(unittest.TestCase):
    def test_dry_run_does_not_write_commit_msg_or_usage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            usage_file = root / "ai_usage.json"
            with mock.patch.object(cli, "ROOT", root), \
                 mock.patch.object(ai, "USAGE_FILE", usage_file), \
                 mock.patch.object(cli.Run, "check", return_value=[]), \
                 mock.patch.object(cli.Run, "verify", return_value=None), \
                 mock.patch.object(cli.Run, "bury_long_dead", return_value=None), \
                 mock.patch("freedevtools.cli.save_status") as m_status, \
                 mock.patch("freedevtools.cli.readme.write") as m_readme, \
                 mock.patch("freedevtools.cli.content.run") as m_content:
                rc = cli.main(["run", "--dry-run", "--no-ai", "--limit", "1"])
            self.assertEqual(rc, 0)
            self.assertFalse((root / ".commit-msg").exists())
            self.assertFalse(usage_file.exists())
            m_status.assert_not_called()
            m_readme.assert_not_called()
            m_content.assert_not_called()

    def test_invalid_shard_returns_error_code(self):
        with mock.patch("sys.stderr"):
            rc = cli.main(["run", "--shard", "not-a-number"])
            rc_oob = cli.main(["run", "--shard", "99"])
        self.assertEqual(rc, 2)
        self.assertEqual(rc_oob, 2)

    def test_indexnow_maps_removed_to_graveyard_and_handles_null_last_run(self):
        submitted = []

        class FakeResp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake_urlopen(req, timeout=20):
            submitted.append(json.loads(req.data.decode()))
            return FakeResp()

        changes = [
            {"time": "2026-12-08T10:00:00Z", "type": "removed", "slug": "old-tool"},
            {"time": "2026-12-08T10:00:00Z", "type": "updated", "slug": "live-tool"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            cmp_dir = Path(tmp) / "compare"
            blog_dir = Path(tmp) / "blog"
            cmp_dir.mkdir()
            blog_dir.mkdir()
            (cmp_dir / "a-vs-b.md").write_text("---\ndate: '2026-12-08'\n---\n\nhi\n")
            (blog_dir / "2026-12-08-post.md").write_text("---\ndate: '2026-12-08'\n---\n\nhi\n")
            with mock.patch.object(content, "COMPARE", cmp_dir), \
                 mock.patch.object(content, "BLOG", blog_dir), \
                 mock.patch("freedevtools.cli.load_status", return_value={"meta": {"last_run": "2026-12-08T10:00:00Z"}}), \
                 mock.patch("freedevtools.cli.load_changes", return_value=changes), \
                 mock.patch("freedevtools.cli.urllib.request.urlopen", side_effect=fake_urlopen):
                rc = cli.cmd_indexnow(None)
        self.assertEqual(rc, 0)
        urls = submitted[0]["urlList"]
        self.assertIn("https://saidixitn.github.io/free-dev-tools/graveyard/", urls)
        self.assertNotIn("https://saidixitn.github.io/free-dev-tools/tool/old-tool/", urls)
        self.assertIn("https://saidixitn.github.io/free-dev-tools/tool/live-tool/", urls)
        self.assertIn("https://saidixitn.github.io/free-dev-tools/compare/a-vs-b/", urls)
        self.assertIn("https://saidixitn.github.io/free-dev-tools/blog/2026-12-08-post/", urls)

        submitted.clear()
        with mock.patch("freedevtools.cli.load_status", return_value={"meta": {}}), \
             mock.patch("freedevtools.cli.urllib.request.urlopen", side_effect=fake_urlopen):
            rc = cli.cmd_indexnow(None)
        self.assertEqual(rc, 0)
        self.assertEqual(len(submitted), 1)


class ContentFixTests(unittest.TestCase):
    def test_compare_candidates_excludes_dead_links_and_prefers_verified(self):
        cats = [{"slug": "db", "tools": [
            {"slug": "dead-t"}, {"slug": "unverified-t"}, {"slug": "verified-a"}, {"slug": "verified-b"}
        ]}]
        status = {"tools": {
            "dead-t": {"link": "dead"},
            "verified-a": {"link": "ok", "verified": "2026-12-01T00:00:00Z"},
            "verified-b": {"link": "ok", "verified": "2026-12-01T00:00:00Z"},
        }}
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(content, "COMPARE", Path(tmp)):
            pairs = content.compare_candidates(cats, status)
        slugs_in_pairs = {(a["slug"], b["slug"]) for _, a, b in pairs}
        self.assertTrue(all("dead-t" not in pair for pair in slugs_in_pairs))
        self.assertEqual((pairs[0][1]["slug"], pairs[0][2]["slug"]), ("verified-a", "verified-b"))

    def test_guide_due_checks_all_categories_for_today_and_bad_dates(self):
        now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
        cats = [{"slug": "cat-a"}, {"slug": "cat-b"}]
        with tempfile.TemporaryDirectory() as tmp:
            guides = Path(tmp)
            (guides / "cat-b.md").write_text("---\nupdated: '2026-12-08'\n---\n\nbody\n")
            with mock.patch.object(content, "GUIDES", guides):
                self.assertIsNone(content.guide_due(cats, now))

            # Invalid/missing updated date should not crash and should be picked for refresh when none written today.
            (guides / "cat-a.md").write_text("---\nupdated: ''\n---\n\nbody\n")
            (guides / "cat-b.md").write_text("---\nupdated: 'not-a-date'\n---\n\nbody\n")
            with mock.patch.object(content, "GUIDES", guides):
                picked = content.guide_due(cats, now)
            self.assertEqual(picked["slug"], "cat-a")

    def test_write_weekly_ignores_invalid_timestamps_and_links_removed_to_graveyard(self):
        now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
        status = {"meta": {"first_run": "2026-11-01T00:00:00Z"}, "tools": {}}
        changes = [
            {"time": "invalid-ts", "type": "updated", "slug": "bad", "name": "BadTs"},
            {"time": "2026-12-08T08:00:00Z", "type": "removed", "slug": "gone", "name": "GoneTool",
             "evidence": "No free tier"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            blog_dir = Path(tmp)
            with mock.patch.object(content, "BLOG", blog_dir), \
                 mock.patch("freedevtools.content.load_changes", return_value=changes):
                title = content.write_weekly([], status, ai.AI(0, 0, enabled=False), now)
            md = (blog_dir / "2026-12-07-weekly-report.md").read_text()
        self.assertIsNotNone(title)
        self.assertNotIn("BadTs", md)
        self.assertIn("[GoneTool](/graveyard/)", md)
        self.assertNotIn("/tool/gone/", md)

    def test_ai_paragraph_respects_max_chars_without_double_dots(self):
        class LongAI:
            def available(self): return True
            def chat(self, *a, **kw):
                return ("First sentence is solid and long enough to pass the minimum length threshold easily. "
                        + "Second sentence pushes the total well past the limit " * 10), "groq"
        out = content._ai_paragraph(LongAI(), "prompt", max_chars=140)
        self.assertIsNotNone(out)
        self.assertLessEqual(len(out), 140)
        self.assertFalse(out.endswith(".."))


class SubmitReadmeViewFixTests(unittest.TestCase):
    def test_submit_allows_shared_domain_different_path_and_rejects_empty_slug(self):
        cats = catalog.load_catalog()
        no_ai = ai.AI(0, 0, enabled=False)
        tool, msg, _ = submit.review({"tool name": "!!!", "website": "https://example.com"}, cats, no_ai)
        self.assertIsNone(tool)
        self.assertIn("letter or digit", msg)

        fetched_ok = watch.Fetched(
            {"name": "GitHub Copilot CLI", "url": "https://github.com/features/copilot-cli-test"},
            "ok", 200, "https://github.com/features/copilot-cli-test",
            plan_state="ok", lines=["Free tier", "100 requests per month"],
        )
        with mock.patch("freedevtools.submit.fetch_tool", return_value=fetched_ok):
            tool, msg, _ = submit.review({
                "tool name": "GitHub Copilot CLI Test",
                "website": "https://github.com/features/copilot-cli-test",
                "what is free?": "100 free requests per month",
                "category": "ai-apis",
            }, cats, no_ai)
        self.assertIsNotNone(tool, msg)

        # Exact normalized URL duplicate (with trailing slash) is still rejected
        tool_dup, msg_dup, _ = submit.review({
            "tool name": "GitHub Actions Clone",
            "website": "https://github.com/features/actions/",
        }, cats, no_ai)
        self.assertIsNone(tool_dup)
        self.assertIn("already", msg_dup)

    def test_readme_computes_dynamic_frequency_and_has_no_internal_leaks(self):
        cats = catalog.load_catalog()
        cfg = catalog.load_config()
        cfg_custom = dict(cfg, checks={"shards": 4, "every_hours": 3})
        out = readme.build(cats, {"tools": {}, "meta": {}}, cfg_custom)
        self.assertIn("2%C3%97%20a%20day", out)
        self.assertIn("**Every 3 hours** an automated check reviews a quarter of the list", out)
        self.assertIn("every 12 hours (2 times a day)", out)
        for leak in ("github.com/saidixitn/free-dev-tools", "CC BY 4.0", "actions/workflows",
                     "Source code", "JSON API", "Code MIT", "## License", "MIT license",
                     "data/snapshots/", "data/changes.jsonl", "data/tools/", "GitHub Actions bot"):
            self.assertNotIn(leak, out)

    def test_view_short_date_handles_date_and_invalid_strings(self):
        self.assertEqual(view.short_date(date(2026, 12, 8)), "Dec 8, 2026")
        self.assertEqual(view.short_date(datetime(2026, 1, 5, 14, 30, tzinfo=timezone.utc)), "Jan 5, 2026")
        self.assertEqual(view.short_date("2026-04-02"), "Apr 2, 2026")
        self.assertEqual(view.short_date("not-a-date"), "")
        self.assertEqual(view.short_date(None), "")


class MarkdownAndSiteFixTests(unittest.TestCase):
    def test_markdown_url_ampersand_and_code_spans_and_tables_callouts(self):
        out = markdown.to_html(
            "See [query](https://a.com/?x=1&y=2) and `*not em*` and `[not](https://b.com)`.\n\n"
            "> [!TIP] Keep keys local.\n\n"
            "| Tool | Limit |\n|---|---:|\n| Neon | 500 MB |\n"
        )
        self.assertIn('href="https://a.com/?x=1&amp;y=2"', out)
        self.assertNotIn("&amp;amp;", out)
        self.assertIn("<code>*not em*</code>", out)
        self.assertIn("<code>[not](https://b.com)</code>", out)
        self.assertIn('class="callout callout-tip"', out)
        self.assertIn("<table>", out)
        self.assertIn('style="text-align:right">500 MB</td>', out)

    def test_site_fixes_card_unknown_graveyard_links_no_github_report_jsonld_timeline(self):
        cats = [{
            "slug": "dev-tools",
            "name": "Dev Tools",
            "description": "Developer utilities.",
            "tools": [{
                "name": "Foo & Bar #1",
                "slug": "foo-and-bar-1",
                "category": "dev-tools",
                "url": "https://foobar.example",
                "pricing_url": "https://foobar.example/pricing",
                "description": "Tests </script> safety & quotes.",
                "free_tier": "Free </script> tier.",
                "card_required": None,
                "tags": ["cli"],
            }],
        }]
        status = {"tools": {}, "meta": {"last_run": "2026-12-08T10:00:00Z"}}
        cfg = catalog.load_config()
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            changes = [{"time": "2026-12-08T10:00:00Z", "date": "2026-12-08", "type": "removed",
                        "slug": "gone-tool", "name": "Gone Tool", "evidence": "Removed"}]
            graveyard = [{"name": "Gone Tool", "category": "dev-tools", "date": date(2026, 5, 1),
                          "what_happened": "Shut down", "alternatives": ["Foo & Bar #1"],
                          "source": "https://foobar.example"}]
            with mock.patch.object(site, "OUT", out_dir), \
                 mock.patch("freedevtools.site.load_changes", return_value=changes), \
                 mock.patch("freedevtools.site.load_graveyard", return_value=graveyard):
                s = site.Site(cats, status, cfg, base="")
                card_html = s.card(cats[0]["tools"][0])
                self.assertIn('data-card="unknown"', card_html)
                self.assertIn('href="/graveyard/gone-tool/"', s.change_list(changes))
                self.assertNotIn('/tool/gone-tool/', s.change_list(changes))
                tl_html = s.timeline()
                self.assertIn("May 1, 2026", tl_html)
                self.assertEqual(s._hhmm(date(2026, 12, 8)), "Dec 8, 2026")
                s.tool(cats[0], cats[0]["tools"][0])
                s.feed()
                tool_html = (out_dir / "tool" / "foo-and-bar-1" / "index.html").read_text()
                feed_xml = (out_dir / "feed.xml").read_text()
                self.assertNotIn("github.com/saidixitn/free-dev-tools", tool_html)
                self.assertNotIn("Something wrong? Report it", tool_html)
                self.assertNotIn("</script> tier.", tool_html)
                self.assertIn(r"<\/script>", tool_html)
                self.assertIn("/graveyard/#2026-12-08T10:00:00Z", feed_xml)
                self.assertNotIn("/tool/gone-tool/", feed_xml)

    def test_privacy_headers_and_weekly_have_no_internal_repo_or_bot_leaks(self):
        self.assertNotIn("github.com/saidixitn/free-dev-tools", fetch.USER_AGENT)
        self.assertIn("https://saidixitn.github.io/free-dev-tools", fetch.USER_AGENT)

        seen_headers = {}

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b'{"ok": true}'

        def fake_urlopen(req, timeout=90):
            seen_headers.update(dict(req.header_items()))
            return FakeResp()

        with mock.patch("freedevtools.ai.urllib.request.urlopen", side_effect=fake_urlopen):
            res = ai._request("https://openrouter.ai/api/v1/chat/completions", "k", {"a": 1})
        self.assertEqual(res, {"ok": True})
        self.assertEqual(seen_headers.get("Http-referer"), "https://saidixitn.github.io/free-dev-tools")

        now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)
        status = {"meta": {"first_run": "2026-11-01T00:00:00Z"}, "tools": {}}
        changes = [{"time": "2026-12-08T08:00:00Z", "type": "reduced", "slug": "t", "name": "ToolX",
                    "old": "10 GB", "new": "5 GB", "evidence": "5 GB free"}]
        with tempfile.TemporaryDirectory() as tmp:
            blog_dir = Path(tmp)
            with mock.patch.object(content, "BLOG", blog_dir), \
                 mock.patch("freedevtools.content.load_changes", return_value=changes):
                content.write_weekly([], status, ai.AI(0, 0, enabled=False), now)
            md = (blog_dir / "2026-12-07-weekly-report.md").read_text()
        self.assertNotIn("GitHub Actions bot", md)
        self.assertNotIn("the bot", md.lower())

    def test_site_build_no_api_no_leaks_and_new_ui_features(self):
        import re
        cats = catalog.load_catalog()
        status = catalog.load_status()
        cfg = catalog.load_config()
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            with mock.patch.object(site, "OUT", out_dir):
                s = site.Site(cats, status, cfg, base="")
                count = s.build()
            self.assertGreater(count, 200)

            # 1. No /api/ directory or bulk JSON endpoints
            self.assertFalse((out_dir / "api").exists())
            bulk = [p.name for p in out_dir.rglob("*.json")
                    if p.name in ("tools.json", "changes.json", "graveyard.json", "stats.json")]
            self.assertEqual(bulk, [])

            # 2. search.json minimal and free of JSON API
            sj = json.loads((out_dir / "search.json").read_text())
            self.assertEqual(set(sj.keys()), {"tools", "cats", "posts", "compares", "pages"})
            self.assertNotIn("JSON API", [p["n"] for p in sj["pages"]])
            self.assertEqual(len(sj["tools"]), len([t for c in cats for t in c["tools"]]))
            self.assertEqual(len(sj["cats"]), len(cats))
            self.assertGreaterEqual(len(sj["posts"]), 6)

            # 3. No internal leaks across built HTML/XML/JSON
            leak_res = [
                ("github_repo", re.compile(r"github\.com/saidixitn/free-dev-tools", re.I)),
                ("cc_by_4", re.compile(r"CC\s*BY\s*4\.0", re.I)),
                ("actions_workflows", re.compile(r"actions/workflows", re.I)),
                ("source_code_link", re.compile(r">Source code<", re.I)),
                ("json_api", re.compile(r"JSON API", re.I)),
                ("mit_footer", re.compile(r"\bCode\s+MIT\b|\bMIT\s+license\b|License:\s*MIT", re.I)),
                ("data_paths", re.compile(r"data/(?:snapshots/|changes\.jsonl|tools/|graveyard\.yml)", re.I)),
            ]
            for p in out_dir.rglob("*"):
                if not p.is_file() or p.suffix not in (".html", ".xml", ".json"):
                    continue
                txt = p.read_text(errors="replace")
                for label, rx in leak_res:
                    self.assertIsNone(rx.search(txt), f"Leak {label} found in {p}")

            # 4. Home basics; the directory UI (sort control, cat pills, collapsible stack builder) lives on /tools/
            home = (out_dir / "index.html").read_text()
            self.assertIn('data-base=""', home)
            self.assertIn('href="/assets/style.css', home)
            self.assertIn('href="/tools/"', home)
            home = (out_dir / "tools" / "index.html").read_text()
            self.assertIn('id="sort-tools"', home)
            self.assertIn('class="cat-pills"', home)
            self.assertIn('id="stack-builder"', home)
            self.assertIn('class="stack-box is-collapsed', home)
            self.assertIn('id="stack-expand"', home)
            self.assertIn('id="stack-drawer" hidden', home)

            # 5. Compare Quick-Compare bar
            cmp_index = (out_dir / "compare" / "index.html").read_text()
            self.assertIn('id="quick-compare"', cmp_index)
            self.assertIn('id="qc-data"', cmp_index)

            # 6. Blog TOC, tables, and callouts render cleanly across all blog posts
            blog_posts = [p for p in (out_dir / "blog").iterdir() if p.is_dir()]
            self.assertGreaterEqual(len(blog_posts), 6)
            for bp in blog_posts:
                html_txt = (bp / "index.html").read_text()
                self.assertIn('class="toc', html_txt, bp.name)
                self.assertIn("<table>", html_txt, bp.name)
                self.assertIn('class="callout', html_txt, bp.name)

            # 7. All 18 category pages render intro + table + callout cleanly
            cat_dirs = [p for p in (out_dir / "category").iterdir() if p.is_dir()]
            self.assertEqual(len(cat_dirs), 18)
            for cd in cat_dirs:
                html_txt = (cd / "index.html").read_text()
                self.assertIn('class="lead prose"', html_txt, cd.name)
                self.assertIn("<table>", html_txt, cd.name)
                self.assertIn('class="callout', html_txt, cd.name)

            # 8. Fenced code block data-lang
            code_html = markdown.to_html("```bash\necho hi\n```")
            self.assertIn('<pre data-lang="bash"><code>echo hi</code></pre>', code_html)


if __name__ == "__main__":
    unittest.main()
