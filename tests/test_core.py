import unittest

from freedevtools import ai, content, extract, fetch, markdown, submit, watch
from freedevtools.catalog import load_catalog, slugify, validate


class ExtractTests(unittest.TestCase):
    def test_html_to_text_skips_scripts_and_keeps_inline_prices(self):
        html = ("<html><head><title>x</title></head><body><script>var a=1</script>"
                "<div><h2>Free</h2><p><span>$</span><span>0</span>/month</p>"
                "<li>500 MB database</li></div></body></html>")
        text = extract.html_to_text(html)
        self.assertNotIn("var a", text)
        self.assertIn("$0/month", text)

    def test_pricing_lines_filter_and_dedupe(self):
        text = "About us\nFree plan\n500 MB database\n500 MB database\nCareers\nUpdated 2026-01-01 10:00 50 GB"
        lines = extract.pricing_lines(text)
        self.assertEqual(lines, ["Free plan", "500 MB database", "Updated 50 GB"])

    def test_evidence_must_be_on_page(self):
        lines = ["Free plan", "Includes 500 MB database and 50,000 monthly active users"]
        self.assertTrue(extract.evidence_in("500 MB database and 50,000 monthly active users", lines))
        self.assertTrue(extract.evidence_in("“500 MB  Database and 50,000 monthly active users”", lines))
        self.assertFalse(extract.evidence_in("1 GB database and 50,000 monthly active users", lines))
        self.assertFalse(extract.evidence_in("Free", lines))  # too short to prove anything

    def test_diff_lines(self):
        removed, added = extract.diff_lines(["a", "b", "c"], ["a", "c", "d"])
        self.assertEqual((removed, added), (["b"], ["d"]))


class LinkTests(unittest.TestCase):
    def test_classify(self):
        r = fetch.Response
        self.assertEqual(watch.classify_link(r("u", 200, "https://x.com/a"), "https://x.com"), "ok")
        self.assertEqual(watch.classify_link(r("u", 200, "https://other.io/"), "https://x.com"), "moved")
        self.assertEqual(watch.classify_link(r("u", 403), "https://x.com"), "blocked")
        self.assertEqual(watch.classify_link(r("u", 429), "https://x.com"), "blocked")
        self.assertEqual(watch.classify_link(r("u", 404), "https://x.com"), "failing")
        self.assertEqual(watch.classify_link(r("u", None, error="dns"), "https://x.com"), "failing")
        self.assertEqual(watch.classify_link(r("u", None, error="timeout"), "https://x.com"), "error")

    def test_shards_are_stable_and_balanced(self):
        slugs = [f"tool-{i}" for i in range(400)]
        counts = [0] * 4
        for s in slugs:
            self.assertEqual(watch.shard_of(s, 4), watch.shard_of(s, 4))
            counts[watch.shard_of(s, 4)] += 1
        self.assertTrue(all(60 < c < 140 for c in counts), counts)


class AITests(unittest.TestCase):
    def test_parse_json_handles_fences_and_chatter(self):
        self.assertEqual(ai.parse_json('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(ai.parse_json('Sure! {"verdict": "matches"} hope that helps'), {"verdict": "matches"})
        self.assertIsNone(ai.parse_json("no json here"))
        self.assertIsNone(ai.parse_json("[1, 2]"))

    def test_budget_blocks_calls(self):
        a = ai.AI(max_per_run=0, max_per_day=10)
        self.assertEqual(a.remaining(), 0)
        self.assertEqual(a.chat("s", "u"), (None, None))


class SubmitTests(unittest.TestCase):
    def test_parse_issue_form(self):
        body = ("### Tool name\n\nAcme DB\n\n### Website\n\nhttps://acme.dev\n\n### Free plan page\n\n_No response_\n\n"
                "### Category\n\ndatabases (Databases)\n\n### What is free?\n\n1 GB storage")
        fields = submit.parse_issue_form(body)
        self.assertEqual(fields["tool name"], "Acme DB")
        self.assertEqual(fields["free plan page"], "")
        self.assertEqual(fields["category"].split(" ")[0], "databases")

    def test_rejects_duplicates_and_bad_urls(self):
        cats = load_catalog()
        no_ai = ai.AI(0, 0, enabled=False)
        tool, msg, _ = submit.review({"tool name": "Supabase", "website": "https://supabase.com"}, cats, no_ai)
        self.assertIsNone(tool)
        self.assertIn("already", msg)
        tool, msg, _ = submit.review({"tool name": "X", "website": "http://x.com"}, cats, no_ai)
        self.assertIsNone(tool)
        tool, msg, _ = submit.review({"tool name": "X", "website": "https://bit.ly/abc"}, cats, no_ai)
        self.assertIn("shortener", msg)


class CatalogTests(unittest.TestCase):
    def test_catalog_is_valid(self):
        self.assertEqual(validate(load_catalog()), [])

    def test_slugify(self):
        self.assertEqual(slugify("draw.io (diagrams.net)"), "draw-io-diagrams-net")
        self.assertEqual(slugify("Docs & Wiki+"), "docs-and-wiki-plus")


class CompareTests(unittest.TestCase):
    def test_grounded_accepts_only_numbers_from_the_facts(self):
        facts = "500 MB database size\n50,000 monthly active users\nPaused after 1 week"
        self.assertTrue(content.grounded("500 MB and 50000 users, paused after 1 week.", facts))
        self.assertFalse(content.grounded("1 GB database and 50,000 users.", facts))
        self.assertTrue(content.grounded("No numbers at all, unlike Auth0's plan.", facts))
        self.assertTrue(content.grounded("5 GB\u2011hours of compute.", "Compute 5 GB-hours"))

    def test_candidates_spread_across_categories(self):
        cats = [{"slug": s, "tools": [{"slug": f"{s}-{i}"} for i in range(3)]} for s in ("a", "b")]
        pairs = content.compare_candidates(cats, {"tools": {}})
        self.assertEqual([p[0]["slug"] for p in pairs[:2]], ["a", "b"])  # one per category before repeating


class MarkdownTests(unittest.TestCase):
    def test_render_is_escaped(self):
        out = markdown.to_html("## Hi\n\n- **bold** <script>\n- [link](https://a.com)")
        self.assertIn("<h3>Hi</h3>", out)
        self.assertIn("&lt;script&gt;", out)
        self.assertIn('<a href="https://a.com">link</a>', out)
        self.assertNotIn('href="javascript', markdown.to_html("[x](javascript:alert(1))"))


if __name__ == "__main__":
    unittest.main()
