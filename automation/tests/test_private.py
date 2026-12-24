import datetime as dt
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_release import program  # noqa: E402

cycle, dog = program("private/build-cycle"), program("private/watchdog")
NOW = dt.datetime(2026, 12, 23, 12, 0, tzinfo=dt.timezone.utc)


def ago(hours):
    return dog.stamp(NOW - dt.timedelta(hours=hours))


def seen(hours, **kw):
    return {"checked_at": ago(hours), "paused": False, "images": {}, **kw}


class Watchdog(unittest.TestCase):
    def subjects(self, *args):
        restart, messages, state = dog.judge(NOW, *args)
        return restart, [m[0] for m in messages], state

    def test_healthy(self):
        self.assertEqual(self.subjects(None, seen(1), {})[:2], (False, []))

    def test_restart_after_three_hours_but_not_every_time(self):
        restart, messages, state = self.subjects(None, seen(4), {})
        self.assertEqual((restart, messages), (True, []))
        self.assertFalse(self.subjects(None, seen(4), state)[0])

    def test_message_after_six_hours_once_a_day(self):
        _, messages, state = self.subjects(None, seen(7), {})
        self.assertEqual(messages, ["The hourly image check is silent"])
        self.assertEqual(self.subjects(None, seen(7), state)[1], [])

    def test_unreachable_page_counts_as_silence(self):
        self.assertTrue(self.subjects(None, None, {"checked_at": ago(7)})[0])
        self.assertFalse(self.subjects(None, None, {})[0])
        self.assertTrue(self.subjects(None, None, {"blind_since": ago(7)})[0])

    def test_new_and_missing_images(self):
        index = {"images": [{"os": "debian", "version": "13", "tag": "debian-13-2"}, {"os": "fedora", "version": "44"}]}
        self.assertEqual(self.subjects(index, seen(1), {})[1], [])
        self.assertEqual(self.subjects(index, seen(1), {"tags": {"debian-13": "debian-13-1", "fedora-44": "x"}})[1], ["New images are published", "Images are no longer offered"])

    def test_late_image_is_told_once(self):
        watch = seen(1, images={"debian-13": {"late": True, "due": ago(2), "urgency": "exploited", "reason": "linux"}})
        _, messages, state = self.subjects(None, watch, {})
        self.assertEqual(messages, ["Urgent images are late"])
        self.assertEqual(self.subjects(None, watch, state)[1], [])


class Windows(unittest.TestCase):
    def state(self, built_days_ago, kb, row_days_ago, listed=None):
        today = dt.date.today()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "windows-2022-20261201.1.json")
            cycle.write_json(path, {"date": (today - dt.timedelta(days=built_days_ago)).strftime("%Y%m%d"), "updates": [{"role": "cu", "kb": "KB1"}]})
            build = {"tag": "windows-2022-20261201.1", "assets": {"windows-2022-20261201.1.json": "file:" + path}}
            return cycle.windows_state({"version": "2022"}, build, listed or {}, {"cu": {"kb": kb, "date": today - dt.timedelta(days=row_days_ago)}})

    def test_new_update(self):
        self.assertEqual(self.state(10, "KB2", 1)["urgency"], "critical")

    def test_exploited(self):
        hole = {"CVE-1": {"vendorProject": "Microsoft", "product": "Windows", "dateAdded": dt.date.today().isoformat()}}
        self.assertEqual(self.state(10, "KB2", 1, hole)["urgency"], "exploited")

    def test_nothing_new_or_left_out_on_purpose(self):
        self.assertIsNone(self.state(10, "KB1", 1))
        self.assertIsNone(self.state(10, "KB0", 40))

    def test_monthly(self):
        self.assertEqual(self.state(30, "KB1", 40)["reason"], "monthly rebuild")


class Store(unittest.TestCase):
    def test_place_and_tidy(self):
        with tempfile.TemporaryDirectory() as d:
            out, store = os.path.join(d, "out"), os.path.join(d, "store")
            os.mkdir(out)
            open(os.path.join(out, "SHA256SUMS"), "w").close()
            for n in range(1, 6):
                cycle.place(out, store, "ubuntu-24.04", f"ubuntu-24.04-2026100{n}.1")
            self.assertEqual(os.readlink(os.path.join(store, "current", "ubuntu-24.04")), "../ubuntu-24.04-20261005.1")
            cycle.tidy(store, dt.date(2026, 10, 20))
            self.assertEqual(len(os.listdir(store)), 6)
            cycle.tidy(store, dt.date(2026, 12, 1))
            self.assertEqual(sorted(os.listdir(store)), ["current"] + [f"ubuntu-24.04-2026100{n}.1" for n in (3, 4, 5)])


if __name__ == "__main__":
    unittest.main()
