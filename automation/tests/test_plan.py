import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from lib import plan  # noqa: E402

NOW = dt.datetime(2026, 12, 23, 12, 0, tzinfo=dt.timezone.utc)


def ago(**kw):
    return plan.stamp(NOW - dt.timedelta(**kw))


def update(urgency, seen, package="openssl", security=True):
    return {"package": package, "available": "2", "urgency": urgency, "security": security, "first_seen": seen, "since": seen, "exploited": []}


def decide(built=None, updates=(), errors=(), previous=None, runs=None, digest="a", deprecated=False):
    published = {"build_date": built, "inputs_sha256": "a"} if built else None
    return plan.decide("debian-13", NOW, published, None if updates is None else list(updates), list(errors), previous,
                       runs or {"active": None, "failures": 0}, digest, deprecated)


class Decide(unittest.TestCase):
    def is_(self, d, action, urgency):
        self.assertEqual((d["action"], d["urgency"]), (action, urgency), d)

    def test_first_build(self):
        self.is_(decide(), "build", "normal")

    def test_nothing_to_do(self):
        self.is_(decide(ago(days=3)), "none", "none")

    def test_exploited_starts_at_once_and_is_due_after_six_hours(self):
        d = decide(ago(days=1), [update("exploited", ago(hours=1)), update("normal", ago(hours=1), "bash")])
        self.is_(d, "build", "exploited")
        self.assertEqual(d["due"], plan.stamp(NOW + dt.timedelta(hours=5)))
        self.assertFalse(d["late"])
        self.assertIn("openssl", d["reason"])
        self.assertNotIn("bash", d["reason"])

    def test_late(self):
        self.assertTrue(decide(ago(days=2), [update("exploited", ago(hours=7))])["late"])
        self.assertFalse(decide(ago(days=2), [update("critical", ago(hours=7))])["late"])
        self.assertTrue(decide(ago(days=2), [update("critical", ago(hours=25))])["late"])

    def test_normal_waits_for_the_week(self):
        self.is_(decide(ago(days=3), [update("normal", ago(days=1))]), "wait", "normal")
        self.is_(decide(ago(days=7), [update("normal", ago(days=1))]), "build", "normal")

    def test_monthly(self):
        self.is_(decide(ago(days=27)), "none", "none")
        self.is_(decide(ago(days=28)), "build", "normal")

    def test_own_change_joins_the_weekly_build(self):
        self.is_(decide(ago(days=1), digest="b"), "wait", "normal")
        self.is_(decide(ago(days=8), digest="b"), "build", "normal")

    def test_deprecated_still_gets_fixes_but_no_monthly_build(self):
        self.is_(decide(ago(days=40), deprecated=True), "none", "none")
        self.is_(decide(ago(days=1), [update("critical", ago(hours=1))], deprecated=True), "build", "critical")

    def test_update_that_a_new_build_did_not_solve_does_not_loop(self):
        self.is_(decide(ago(hours=2), [update("exploited", ago(hours=5))]), "none", "none")
        self.is_(decide(ago(hours=25), [update("exploited", ago(hours=30))]), "build", "exploited")

    def test_running_build_is_not_started_twice(self):
        u = [update("critical", ago(hours=1))]
        self.is_(decide(ago(days=1), u, runs={"active": "critical", "failures": 0}), "running", "critical")
        self.is_(decide(ago(days=1), u, runs={"active": "normal", "failures": 0}), "build", "critical")

    def test_failed_builds_wait_longer_each_time(self):
        u = [update("exploited", ago(hours=1))]
        for failures, hours, action in ((1, 0.5, "backoff"), (1, 1, "build"), (3, 3, "backoff"), (3, 4, "build"), (9, 23, "backoff"), (9, 24, "build")):
            self.is_(decide(ago(days=1), u, runs={"active": None, "failures": failures, "last_failure": ago(hours=hours)}), action, "exploited")

    def test_broken_feed_raises_the_urgency_after_six_hours(self):
        u = [update("normal", ago(hours=1))]
        self.is_(decide(ago(days=1), u, ["down"]), "wait", "normal")
        self.is_(decide(ago(days=1), u, ["down"], {"feed_failing_since": ago(hours=7)}), "build", "critical")
        self.is_(decide(ago(days=1), [update("normal", ago(hours=1), security=False)], ["down"], {"feed_failing_since": ago(hours=7)}), "wait", "normal")

    def test_unknown_is_not_reported_as_fine(self):
        d = decide(ago(days=1), None, ["down"])
        self.assertFalse(d["checked"])
        self.assertEqual(d["feed_failing_since"], plan.stamp(NOW))

    def test_first_seen_is_kept(self):
        new = [{"package": "a", "available": "2", "urgency": "normal"}, {"package": "b", "available": "3", "urgency": "normal"}]
        plan.with_first_seen(new, {"updates": [{"package": "a", "available": "2", "first_seen": ago(days=2)}, {"package": "b", "available": "2", "first_seen": ago(days=2)}]}, NOW)
        self.assertEqual([u["first_seen"] for u in new], [ago(days=2), plan.stamp(NOW)])

    def test_clock_starts_when_the_urgency_rises(self):
        u = {**update("exploited", ago(days=9)), "since": None}
        plan.with_first_seen([u], {"updates": [update("normal", ago(days=9))]}, NOW)
        self.assertEqual((u["first_seen"], u["since"]), (ago(days=9), plan.stamp(NOW)))
        self.assertFalse(decide(ago(days=10), [u])["late"])

    def test_reason_is_plain_text(self):
        d = decide(ago(days=1), [update("critical", ago(hours=1), "x`$(id)`\n\"<b>")])
        self.assertRegex(d["reason"], r"\A[A-Za-z0-9 .,:+_-]*\Z")


class Choose(unittest.TestCase):
    def some(self):
        return [{"image": f"i{n}", "action": "build", "urgency": u, "due": ago(hours=n)} for n, u in enumerate(["normal"] * 4 + ["critical", "exploited", "exploited"])]

    def test_urgent_first_and_never_held_back(self):
        got = plan.choose(self.some(), 3, False)
        self.assertEqual([d["urgency"] for d in got], ["exploited", "exploited", "critical"])
        self.assertEqual(len(plan.choose(self.some(), 1, False)), 2)

    def test_paused(self):
        self.assertEqual(plan.choose(self.some(), 9, True), [])


if __name__ == "__main__":
    unittest.main()
