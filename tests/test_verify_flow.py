"""Simulates AI verdicts to test the verification rules end to end (no network, no file writes)."""
import unittest
from datetime import timedelta

from freedevtools import github
from freedevtools.ai import AI
from freedevtools.catalog import load_catalog, load_config
from freedevtools.watch import Fetched, Run

LINES = ["Free", "Perfect for passion projects", "Limit of 2 active projects.", "500 MB database size",
         "50,000 monthly active users", "Pro $25/month"]


class FakeAI(AI):
    def __init__(self, replies):
        super().__init__(max_per_run=99, max_per_day=99)
        self.replies = list(replies)
        self.seen_avoid = []

    def available(self):
        return bool(self.replies)

    def chat(self, system, user, max_tokens=900, want_json=True, avoid=None):
        self.seen_avoid.append(avoid)
        self.run_calls += 1
        provider, reply = self.replies.pop(0)
        return reply, provider


def make_run(replies, status=None):
    cats = load_catalog()
    run = Run(cats, status or {"tools": {}, "meta": {}}, load_config(), FakeAI(replies), dry_run=True)
    tool = next(t for c in cats for t in c["tools"] if t["slug"] == "supabase")
    run.status["tools"].setdefault("supabase", {"link": "ok", "checked": run.when})
    return run, tool


class VerifyFlowTests(unittest.TestCase):
    def setUp(self):
        github.enabled = lambda: False  # never call the GitHub API from tests

    def fetched(self, tool, changed=False):
        return Fetched(tool, "ok", 200, tool["url"], plan_state="ok", plan_via="direct",
                       lines=LINES, old_lines=LINES[:-1] + ["Pro $20/month", "x"] if changed else [], changed=changed)

    def test_grounded_match_verifies(self):
        run, tool = make_run([("groq", {"verdict": "matches", "evidence": "500 MB database size", "confidence": 0.9})])
        run.verify([self.fetched(tool)])
        st = run.status["tools"]["supabase"]
        self.assertTrue(st.get("verified"))
        self.assertEqual(st["audit"]["verdict"], "matches")

    def test_ungrounded_answer_is_ignored(self):
        run, tool = make_run([("groq", {"verdict": "no_free_tier", "evidence": "There is no free plan at all anymore",
                                        "confidence": 0.99})])
        run.verify([self.fetched(tool)])
        st = run.status["tools"]["supabase"]
        self.assertNotIn("flag", st)
        self.assertNotIn("verified", st)
        self.assertEqual(st["audit"]["verdict"], "unclear")
        self.assertEqual(run.events, [])

    def test_correction_before_verification_is_a_data_fix(self):
        run, tool = make_run([("groq", {"verdict": "outdated", "direction": "worse",
                                        "evidence": "Limit of 2 active projects.", "confidence": 0.9,
                                        "free_tier": "2 active projects with a 500 MB database and 50,000 monthly active users; perfect for passion projects and simple apps."}), ("gemini", {"supported": True, "evidence": "500 MB database size"})])
        run.verify([self.fetched(tool)])
        self.assertEqual([e["type"] for e in run.events], ["corrected"])
        self.assertTrue(run.status["tools"]["supabase"].get("verified"))

    def test_change_after_verification_is_news(self):
        status = {"tools": {"supabase": {"link": "ok", "verified": "2026-01-01T00:00:00Z",
                                         "audit": {"time": "2026-01-01T00:00:00Z"}}}, "meta": {}}
        run, tool = make_run([("groq", {"verdict": "outdated", "direction": "worse",
                                        "evidence": "Limit of 2 active projects.", "confidence": 0.9,
                                        "free_tier": "2 active projects with a 500 MB database and 50,000 monthly active users; perfect for passion projects and simple apps."}), ("gemini", {"supported": True, "evidence": "500 MB database size"})],
                             status)
        run.verify([self.fetched(tool, changed=True)])
        self.assertEqual([e["type"] for e in run.events], ["reduced"])

    def _outdated(self, free_tier, evidence="Limit of 2 active projects."):
        return ("groq", {"verdict": "outdated", "direction": "worse", "evidence": evidence, "confidence": 0.9,
                         "free_tier": free_tier})

    def test_correction_with_invented_number_is_rejected(self):
        run, tool = make_run([self._outdated("3 active projects with a 500 MB database and 50,000 monthly active users; "
                                             "perfect for passion projects and simple apps.")])
        run.verify([self.fetched(tool)])
        self.assertEqual(run.events, [])
        self.assertEqual(run.status["tools"]["supabase"]["audit"]["rejected"], "number not on page")

    def test_correction_that_drops_detail_is_rejected(self):
        run, tool = make_run([self._outdated("Free plan for passion projects.")])
        run.verify([self.fetched(tool)])
        self.assertEqual(run.events, [])
        self.assertIn(run.status["tools"]["supabase"]["audit"]["rejected"], ("length", "lost detail"))

    def test_correction_needs_second_opinion(self):
        run, tool = make_run([self._outdated("2 active projects with a 500 MB database and 50,000 monthly active users; "
                                             "perfect for passion projects and simple apps."),
                              ("gemini", {"supported": False, "evidence": "Pro $25/month", "problem": "paid plan"})])
        run.verify([self.fetched(tool)])
        self.assertEqual(run.events, [])
        self.assertEqual(run.status["tools"]["supabase"]["audit"]["rejected"], "second opinion disagreed")
        self.assertEqual(run.ai.seen_avoid[1], {"groq"})

    def test_open_source_tools_are_not_flagged(self):
        run, tool = make_run([("groq", {"verdict": "no_free_tier", "evidence": "Pro $25/month", "confidence": 0.95})])
        tool["free_tier"] = "Open source (MIT) and free to self-host."
        run.verify([self.fetched(tool)])
        self.assertNotIn("flag", run.status["tools"]["supabase"])
        self.assertEqual(run.events, [])

    def test_removal_needs_two_days(self):
        no_plan = {"verdict": "no_free_tier", "evidence": "Pro $25/month", "confidence": 0.9}
        run, tool = make_run([("groq", dict(no_plan))])
        run.verify([self.fetched(tool)])
        st = run.status["tools"]["supabase"]
        self.assertEqual(st["flag"]["kind"], "removed")
        self.assertEqual([e["type"] for e in run.events], ["flagged"])

        # Same day again: no second check is even queued.
        run2, tool = make_run([("gemini", dict(no_plan))], run.status)
        run2.verify([self.fetched(tool)])
        self.assertEqual(run2.events, [])

        # Next day, a different provider agrees: moved to the graveyard.
        run3, tool = make_run([("gemini", dict(no_plan))], run.status)
        run3.now += timedelta(days=1)
        run3.today = run3.now.strftime("%Y-%m-%d")
        run3.verify([self.fetched(tool)])
        self.assertEqual([e["type"] for e in run3.events], ["removed"])
        self.assertEqual(run3.ai.seen_avoid[0], {"groq"})  # asked a different provider first

    def test_flag_cleared_when_plan_is_back(self):
        status = {"tools": {"supabase": {"link": "ok", "audit": {"time": "2026-01-01T00:00:00Z"},
                                         "flag": {"kind": "removed", "since": "2026-01-01", "issue": None,
                                                  "checks": [{"date": "2026-01-01", "provider": "groq", "evidence": "x"}]}}},
                  "meta": {}}
        run, tool = make_run([("gemini", {"verdict": "matches", "evidence": "500 MB database size", "confidence": 0.9})],
                             status)
        run.verify([self.fetched(tool)])
        self.assertNotIn("flag", run.status["tools"]["supabase"])
        self.assertEqual([e["type"] for e in run.events], ["flag_cleared"])


if __name__ == "__main__":
    unittest.main()
