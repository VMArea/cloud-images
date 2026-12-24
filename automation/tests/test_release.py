import datetime as dt
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, os.path.join(HERE, ".."))
from lib import common, inventory  # noqa: E402


def program(path):
    loader = importlib.machinery.SourceFileLoader(os.path.basename(path), os.path.join(ROOT, path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    sys.dont_write_bytecode = True
    loader.exec_module(mod)
    return mod


gate, retention, status, versions, watch = (program(p) for p in ("automation/gate", "publish/retention", "publish/status", "automation/versions", "automation/watch"))


def release(tag, body="", draft=False, day="2026-12-01"):
    return {"tag_name": tag, "draft": draft, "body": body, "published_at": day + "T00:00:00Z", "assets": []}


class Gate(unittest.TestCase):
    def run_(self, **kw):
        a = dict(size=100, updates=[], packages={"openssl": "2", "cloud-init": "1"}, test={}, facts={"users": ["root:0", "sshd:98"], "ports": ["tcp 22"]}, old_facts=None, old_size=100)
        a.update(kw)
        man = {"name": a.get("name", "debian"), "sha256": "d", "pending_updates_after_build": 0, "packages": [{"name": n, "version": v} for n, v in a["packages"].items()]}
        test = {"result": "pass", "checks": {"boot": True}, "image_sha256": "d", "facts": a["facts"], **a["test"]}
        old = {"packages": [{"name": "openssl", "version": "1"}, {"name": "cloud-init", "version": "1"}], "size_bytes": a["old_size"]}
        return gate.check(man, test, "d", a["size"], a["updates"], old, {"facts": a["old_facts"] or {"users": ["root:0", "sshd:99"], "ports": ["tcp 22"]}})

    def test_good_build(self):
        hard, soft, notes, lines = self.run_()
        self.assertEqual((hard, soft, lines), ([], [], ["~ openssl 1 -> 2"]))

    def test_open_urgent_hole(self):
        for level in ("exploited", "critical"):
            self.assertEqual(len(self.run_(updates=[{"package": "openssl", "urgency": level}])[0]), 1)
        self.assertEqual(self.run_(updates=[{"package": "openssl", "urgency": "normal"}])[0], [])

    def test_failed_or_foreign_test(self):
        self.assertTrue(self.run_(test={"result": "fail"})[0])
        self.assertTrue(self.run_(test={"checks": {"boot": True, "x": False}})[0])
        self.assertTrue(self.run_(test={"checks": {}})[0])
        self.assertTrue(self.run_(test={"image_sha256": "other"})[0])

    def test_vanished_package(self):
        self.assertTrue(self.run_(packages={"cloud-init": "1"})[1])
        self.assertFalse(self.run_(packages={"cloud-init": "1"}, name="arch")[1])
        self.assertTrue(self.run_(packages={"openssl": "1"}, name="arch")[1])

    def test_accepted_package(self):
        old = [{"name": n, "version": "1"} for n in ("bluez", "sudo", "cloud-init")]
        man = {"name": "centos-stream", "sha256": "d", "packages": [{"name": "sudo", "version": "1"}, {"name": "cloud-init", "version": "1"}]}
        test = {"result": "pass", "checks": {"boot": True}, "image_sha256": "d"}

        def soft(accept, gone=()):
            new = {**man, "packages": [p for p in man["packages"] if p["name"] not in gone]}
            return gate.check(new, test, "d", 100, [], {"packages": old, "size_bytes": 100}, None, accept)[1:3]
        self.assertEqual(soft({})[0], ["packages vanished: bluez"])
        self.assertEqual(soft({"bluez": "why"}), ([], ["no longer included: bluez (why)"]))
        self.assertEqual(soft({"bluez": "why"}, ["sudo"])[0], ["packages vanished: sudo"])
        self.assertEqual(soft({"bluez": "why", "cloud-init": "no"}, ["cloud-init"])[0], ["packages vanished: cloud-init"])

    def test_accepted_list(self):
        with open(os.path.join(ROOT, "automation", "accepted.yaml")) as f:
            entries = common.yaml.safe_load(f)
        self.assertLessEqual(set(entries), set(common.recipes()))
        for image, packages in entries.items():
            with self.subTest(image):
                self.assertFalse(set(packages) & gate.REQUIRED)
                self.assertTrue(all(isinstance(r, str) and len(r) > 10 for r in packages.values()))
        self.assertNotIn("lvm2", common.accepted("almalinux-10"))
        self.assertEqual(common.accepted("debian-13"), {})

    def test_new_kernel_name_is_no_vanished_package(self):
        blocks, _ = gate.compare_packages("debian", [{"name": "linux-image-6.12.122+deb13-cloud-amd64", "version": "2"}], [{"name": "linux-image-6.12.113+deb13-cloud-amd64", "version": "1"}])
        self.assertEqual(blocks, [])

    def test_size(self):
        self.assertTrue(self.run_(old_size=79)[1])
        self.assertFalse(self.run_(old_size=81)[1])
        self.assertTrue(self.run_(size=2 * 1024 ** 3, old_size=2 * 1024 ** 3)[0])
        self.assertIn("95%", self.run_(size=int(1.9 * 1024 ** 3), old_size=2 * 1024 ** 3)[2][0])

    def test_new_exposure(self):
        soft = self.run_(facts={"users": ["root:0", "toor:0", "sshd:98"], "ports": ["tcp 22", "tcp 8080"], "privileged": ["/bin/x"]})[1]
        self.assertEqual(soft, ["new users: toor:0", "new open ports: tcp 8080", "new files with special rights: /bin/x"])


class Inventory(unittest.TestCase):
    def test_tags(self):
        self.assertIsNone(inventory.from_release(release("2026.11.03")))
        self.assertIsNone(inventory.from_release(release("debian-13-20261223.4", draft=True)))
        self.assertIsNone(inventory.from_release(release("debian-13-20261223")))
        b = inventory.from_release(release("opensuse-leap-16.0-20261223.4"))
        self.assertEqual((b["image"], b["build"]), ("opensuse-leap-16.0", "20261223.4"))

    def test_newest_and_withdrawn(self):
        b = inventory.by_image(inventory.from_release(release(t, w)) for t, w in (
            ("debian-13-20261223.9", ""), ("debian-13-20261223.10", "Withdrawn: does not boot\n\nmore"), ("debian-12-20261224.11", "")))
        self.assertEqual([x["build"] for x in b["debian-13"]], ["20261223.10", "20261223.9"])
        self.assertEqual(b["debian-13"][0]["withdrawn"], "does not boot")
        self.assertEqual(inventory.current(b["debian-13"])["build"], "20261223.9")


class Retention(unittest.TestCase):
    NOW = dt.datetime(2027, 3, 1, tzinfo=dt.timezone.utc)

    def tags(self, items):
        builds = inventory.by_image(inventory.from_release(release(*i)) for i in items)
        return retention.expired("debian-13", builds["debian-13"], self.NOW)

    def test_keeps_three_and_thirty_days(self):
        old = [(f"debian-13-2026120{n}.{n}", "") for n in range(1, 6)]
        self.assertEqual(self.tags(old), ["debian-13-20261202.2", "debian-13-20261201.1"])
        self.assertEqual(self.tags([(t, b, False, "2027-02-20") for t, b in old]), [])

    def test_withdrawn_builds_do_not_count(self):
        self.assertEqual(self.tags([("debian-13-20261205.5", "Withdrawn: broken"), ("debian-13-20261204.4", ""), ("debian-13-20261203.3", "")]), [])

    def test_never_another_image(self):
        builds = [inventory.from_release(release(f"debian-12-2026120{n}.{n}")) for n in range(9, 0, -1)]
        self.assertEqual(retention.expired("debian-13", builds, self.NOW), [])


class Status(unittest.TestCase):
    def test_nothing_disappears_and_withdrawn_is_shown(self):
        specs = {k: v for k, v in common.recipes().items() if k in ("fedora-43", "debian-13")}
        legacy = {"os": "fedora", "version": "43", "date": "20261101", "file": "f.qcow2", "links": {}}
        builds = {"fedora-43": [{"image": "fedora-43", "build": "20261101", "tag": "2026.11.03", "legacy": legacy, "withdrawn": None}],
                  "debian-13": [{"image": "debian-13", "build": "20261101", "tag": "2026.11.03", "legacy": legacy, "withdrawn": "bad"}]}
        rows = {f"{r['os']}-{r['version']}": r for r in status.make_rows(builds, specs, common.public_names(), None, "2026-12-23")}
        self.assertTrue(rows["fedora-43"]["deprecated"])
        self.assertIsNone(rows["debian-13"]["build"])
        self.assertEqual(rows["debian-13"]["withdrawn"], [{"tag": "2026.11.03", "reason": "bad"}])

    def test_page_data_cannot_close_the_script(self):
        page = status.render({"images": [], "x": "</script><script>alert(1)</script>"})
        self.assertNotIn("<script>alert", page)


class Versions(unittest.TestCase):
    def test_new_versions(self):
        dates = {"fedora": [{"cycle": "45", "releaseDate": "2026-11-03", "eol": "2027-12-08"}, {"cycle": "46", "releaseDate": "2027-04-20", "eol": "2028-06-01"}, {"cycle": "42", "releaseDate": "2025-04-15", "eol": "2026-05-27"}],
                 "ubuntu": [{"cycle": "26.10", "releaseDate": "2026-10-15", "eol": "2027-07-15", "lts": False}],
                 "freebsd": [{"cycle": "15", "releaseDate": "2025-12-02", "eol": "2029-12-31"}, {"cycle": "15.2", "releaseDate": "2026-12-15", "eol": "2027-09-30"}, {"cycle": "14.4", "releaseDate": "2026-03-10", "eol": "2026-12-31"}]}
        have = {"fedora": {"43", "44"}, "ubuntu": {"24.04"}, "freebsd": {"14.5", "15.1"}}
        self.assertEqual(versions.new_versions(have, dates, "2026-12-23"), ["fedora 45", "freebsd 15.2"])

    def test_readme_table_matches_the_recipes(self):
        with open(os.path.join(ROOT, "README.md")) as f:
            text = f.read()
        self.assertEqual(versions.with_table(text, versions.table(common.recipes().values(), common.public_names())), text, "run automation/versions --write --offline")


class Runs(unittest.TestCase):
    def test_runs(self):
        def run(title, status_, conclusion, at):
            return {"displayTitle": title, "status": status_, "conclusion": conclusion, "createdAt": at, "updatedAt": at}
        got = watch.runs_for("debian-13", [run("Build debian-13 (normal)", "in_progress", "", "2026-12-03T00:00:00Z"), run("Build debian-13 (critical)", "completed", "failure", "2026-12-02T00:00:00Z"),
                                           run("Build debian-13 (critical)", "completed", "failure", "2026-11-01T00:00:00Z"), run("Build debian-12 (critical)", "completed", "failure", "2026-12-02T00:00:00Z"),
                                           run("Build debian-13 (critical)", "completed", "success", "2026-12-02T00:00:00Z")], "2026-12-01T00:00:00Z")
        self.assertEqual(got, {"active": "normal", "failures": 1, "last_failure": "2026-12-02T00:00:00Z"})


class Recipes(unittest.TestCase):
    def test_every_recipe(self):
        eol = common.load_json(os.path.join(common.AUTO, "eol.json"))
        cfg = program_config()
        for image, s in common.recipes().items():
            with self.subTest(image):
                self.assertRegex(image, common.IMAGE_ID)
                self.assertEqual(common.TAG.fullmatch(image + "-20261223.1")["id"], image)
                self.assertIn(s["name"], cfg)
                self.assertTrue(s["source"]["url"].startswith("https://") and s["checksum"]["url"].startswith("https://"))
                if s.get("eol"):
                    self.assertIn(str(s["eol"]["cycle"]), eol[s["eol"]["product"]])
                if "codenames" in cfg[s["name"]]:
                    self.assertIn(s["version"], cfg[s["name"]]["codenames"])

    def test_ubuntu_and_windows_are_never_public(self):
        self.assertFalse({n for n in common.public_names() if "ubuntu" in n or "windows" in n})

    def test_digest_changes_with_the_recipe(self):
        r = common.recipes()
        self.assertNotEqual(common.inputs_digest(r["debian-12"]), common.inputs_digest(r["debian-13"]))


def program_config():
    from lib import feeds
    return feeds.config()


class Sign(unittest.TestCase):
    def test_missing_key_is_an_error_and_makes_no_key(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "f"), "w").close()
            fake = os.path.join(d, "bin")
            os.mkdir(fake)
            with open(os.path.join(fake, "cosign"), "w") as f:
                f.write("#!/bin/sh\necho called >> " + d + "/calls\n")
            os.chmod(os.path.join(fake, "cosign"), 0o755)
            env = {"PATH": fake + ":" + os.environ["PATH"], "HOME": d, "PUBLISH_BIN": fake}
            for args in ([d], ["--key", os.path.join(d, "none.key"), d]):
                r = subprocess.run([os.path.join(ROOT, "publish", "sign"), *args], env=env, capture_output=True, text=True)
                self.assertNotEqual(r.returncode, 0)
            self.assertFalse(os.path.exists(os.path.join(d, "calls")))
            self.assertFalse(os.path.exists(os.path.join(d, ".cosign")))


if __name__ == "__main__":
    unittest.main()
