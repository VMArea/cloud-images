import contextlib
import datetime as dt
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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

    def test_without_an_app_it_only_reports(self):
        restart, messages, state = dog.judge(NOW, None, seen(4), {}, None, False)
        self.assertEqual((restart, [m[0] for m in messages], list(state["problems"])), (False, ["The hourly image check is silent"], ["silent"]))
        _, messages, state = dog.judge(NOW, None, seen(4), state, None, False)
        self.assertEqual((messages, list(state["problems"])), ([], ["silent"]))
        self.assertEqual(dog.judge(NOW, None, seen(1), state, None, False)[2]["problems"], {})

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


    def test_place_takes_no_second_space(self):
        with tempfile.TemporaryDirectory() as d:
            out, store = os.path.join(d, "out"), os.path.join(d, "store")
            os.mkdir(out)
            with open(os.path.join(out, "a.qcow2"), "w") as f:
                f.write("image")
            cycle.place(out, store, "ubuntu-24.04", "ubuntu-24.04-20261001.1")
            self.assertTrue(os.path.samefile(os.path.join(out, "a.qcow2"), os.path.join(store, "ubuntu-24.04-20261001.1", "a.qcow2")))

    def test_windows_files_go_when_the_hosts_have_them(self):
        with tempfile.TemporaryDirectory() as store:
            for day in (1, 2):
                tag = f"windows-2022-2026100{day}.1"
                os.mkdir(os.path.join(store, tag))
                for name in ("SHA256SUMS", tag + ".qcow2"):
                    open(os.path.join(store, tag, name), "w").close()

            def images():
                return sorted(f for _, _, files in os.walk(store) for f in files if f.endswith(".qcow2"))
            cycle.tidy(store, dt.date(2026, 10, 3))
            self.assertEqual(images(), ["windows-2022-20261002.1.qcow2"])
            open(os.path.join(store, tag, "TAKEN"), "w").close()
            cycle.tidy(store, dt.date(2026, 10, 3))
            self.assertEqual((images(), len(os.listdir(store))), ([], 2))


class Round(unittest.TestCase):
    """A whole round with made-up steps."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.env = {"STORE_DIR": d + "/store", "WORK_DIR": d + "/work", "PROBLEMS_DIR": d + "/problems", "SIGNING_KEY": __file__, "ISO_CACHE": d + "/iso", "COSIGN_PASSWORD": "secret"}
        self.due, self.made, self.free, self.fails = [], [], 500, set()

    def round(self, *args):
        def make(item, store, work, now):
            log = os.path.join(work, "x.log")
            with open(log, "w") as f:
                f.write("first\nthe reason\n")
            self.made.append(item["image"])
            return ("build" if item["image"] in self.fails else None), log
        ubuntu = [d for d in self.due if d["image"].startswith("ubuntu")]

        def run(*cmd, **kw):
            cycle.write_json(os.path.join(self.env["WORK_DIR"], "starts.json"), ubuntu)
            return 0
        root = self.tmp.name + "/root"
        with mock.patch.dict(os.environ, self.env), mock.patch.multiple(cycle, make=make, run=run, ROOT=root, free_gb=lambda p: self.free, notify=lambda *a: None,
                                                                       windows_due=lambda s: [d for d in self.due if d["image"].startswith("windows")]), \
                mock.patch.object(sys, "argv", ["build-cycle", *args]), contextlib.redirect_stdout(io.StringIO()):
            os.makedirs(root + "/work/windows-2022", exist_ok=True)
            return cycle.main()

    def problems(self):
        d = self.env["PROBLEMS_DIR"]
        return sorted(f for f in os.listdir(d) if not f.startswith("."))

    def want(self, *images):
        self.due = [{"image": i, "urgency": u, "reason": "test", "recipe": "x"} for i, u in images]

    def test_one_windows_image_per_round_and_urgent_first(self):
        self.want(("windows-2019", "normal"), ("windows-2022", "critical"), ("ubuntu-24.04", "exploited"))
        self.assertEqual(self.round(), 0)
        self.assertEqual(self.made, ["ubuntu-24.04", "windows-2022"])
        self.assertFalse(os.path.exists(self.tmp.name + "/root/work"))

    def test_full_disk(self):
        self.want(("windows-2022", "critical"), ("ubuntu-24.04", "normal"))
        self.free = 40
        self.round()
        self.assertEqual((self.made, self.problems()), (["ubuntu-24.04"], ["disk"]))
        self.made, self.free = [], 20
        self.round()
        self.assertEqual((self.made, self.problems()), ([], ["disk"]))
        self.made, self.free = [], 200
        self.round()
        self.assertEqual((self.made, self.problems()), (["windows-2022"], []))

    def test_failure_is_written_down_and_waits(self):
        self.want(("ubuntu-24.04", "normal"))
        self.fails = {"ubuntu-24.04"}
        self.round()
        with open(os.path.join(self.env["PROBLEMS_DIR"], "ubuntu-24.04")) as f:
            lines = f.read().splitlines()
        self.assertEqual((len(lines), "the reason" in lines[2]), (3, True))
        self.round()
        self.assertEqual((len(self.made), self.problems()), (1, ["ubuntu-24.04"]))
        self.want()
        self.round()
        self.assertEqual(self.problems(), [])

    def test_dry_run_changes_nothing(self):
        self.want(("ubuntu-24.04", "normal"))
        self.round("--dry-run")
        self.assertEqual(self.made, [])
        self.assertTrue(os.path.exists(self.tmp.name + "/root/work/windows-2022"))
        self.assertFalse(os.path.exists(self.env["PROBLEMS_DIR"]))


class Steps(unittest.TestCase):
    def test_password_only_for_signing(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"COSIGN_PASSWORD": "secret"}):
            log = os.path.join(d, "log")
            self.assertEqual(cycle.run("sh", "-c", "echo [$COSIGN_PASSWORD]", log=log), 0)
            self.assertEqual(cycle.run("sh", "-c", "echo [$COSIGN_PASSWORD]", log=log, secret=True), 0)
            with open(log) as f:
                self.assertEqual(f.read(), "[]\n[secret]\n")

    def test_step_ends_when_the_disk_fills_up(self):
        real = subprocess.Popen.wait

        def wait(p, timeout=None):
            return real(p, 0.1 if timeout == 10 else timeout)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cycle, "free_gb", lambda p: 3), mock.patch.object(subprocess.Popen, "wait", wait), mock.patch.object(cycle.time, "sleep"):
            log = os.path.join(d, "log")
            self.assertEqual(cycle.run("sleep", "60", log=log), 1)
            with open(log) as f:
                self.assertIn("less than", f.read())


if __name__ == "__main__":
    unittest.main()
