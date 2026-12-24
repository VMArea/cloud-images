import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from lib import feeds  # noqa: E402


def sample(name):
    with open(os.path.join(HERE, "samples", name), "rb") as f:
        return f.read()


LISTED = {v["cveID"]: v for v in json.loads(sample("exploited.json"))["vulnerabilities"]}


def rpm(installed):
    updates = feeds.rpm_updates(installed, [feeds.parse_primary(sample("primary.xml"))])
    feeds.apply_advisories(updates, feeds.parse_updateinfo(sample("updateinfo.xml")))
    return {u["package"]: u for u in updates}


class Rpm(unittest.TestCase):
    def test_repomd(self):
        self.assertIn("updateinfo", feeds.parse_repomd(sample("repomd.xml")))

    def test_old_kernel_has_an_exploited_hole(self):
        u = rpm({"kernel-core": "5.14.0-687.61.1.el9_8"})["kernel-core"]
        self.assertEqual(u["available"], "5.14.0-741.38.1.el9_9")
        self.assertTrue(u["security"])
        feeds.rate([u], LISTED, set(), "2026-11-01")
        self.assertEqual((u["urgency"], u["exploited"]), ("exploited", ["CVE-2026-52910"]))

    def test_kernel_with_the_fix_is_not_exploited(self):
        u = rpm({"kernel-core": "5.14.0-741.35.1.el9_9"})["kernel-core"]
        feeds.rate([u], LISTED, set(), "2026-12-12")
        self.assertEqual(u["urgency"], "normal")

    def test_current_package_is_no_update(self):
        self.assertEqual(rpm({"libtalloc": "2.4.4-2.el9_9", "unknown": "1-1"}), {})

    def test_bugfix_is_not_security(self):
        self.assertFalse(rpm({"libtalloc": "2.4.4-1.el9"})["libtalloc"]["security"])

    def test_rating_from_another_vendor(self):
        u = rpm({"sudo": "1.9.17p2-1.el9"})["sudo"]
        feeds.rate([u], {}, {"CVE-2026-96512"}, "2026-10-01")
        self.assertEqual(u["urgency"], "critical")

    def test_by_name_ignores_old_advisories(self):
        updates = feeds.rpm_updates({"kernel-core": "5.14.0-700.el9"}, [{"kernel-core": ["0:5.14.0-800.el9"]}])
        advisories = feeds.parse_updateinfo(sample("updateinfo.xml"))
        feeds.apply_advisories(updates, advisories, by_name_since="2026-12-12")
        self.assertEqual(updates[0]["cves"], set())
        feeds.apply_advisories(updates, advisories, by_name_since="2026-12-01")
        self.assertIn("CVE-2026-52910", updates[0]["cves"])

    def test_module_streams_do_not_mix(self):
        self.assertIsNone(feeds.newest_rpm("5.26.3-423.el8", []))
        self.assertEqual(feeds.newest_rpm("5.26.3-423.el8", ["0:5.32.1-1.module_el8.6", "4:5.26.3-424.el8"]), "4:5.26.3-424.el8")
        self.assertIsNone(feeds.newest_rpm("3.6.8-1.module_el8.6", ["0:3.8.1-1.module_el8.6"]))

    def test_slow_parser_gives_the_same_result(self):
        data = sample("primary.xml")
        self.assertEqual(feeds.parse_primary(data), feeds.parse_primary(data.replace(b' packages="', b' packages="9')))


class Deb(unittest.TestCase):
    def setUp(self):
        self.security = feeds.parse_deb_packages(sample("Packages"))
        self.tracker = json.loads(sample("debian-tracker.json"))

    def find(self, installed):
        updates = feeds.deb_updates(installed, [], [self.security])
        feeds.apply_debian_tracker(updates, self.tracker, "trixie")
        return {u["package"]: u for u in updates}

    def test_signed_kernel_uses_the_linux_entries(self):
        u = self.find({"linux-image-cloud-amd64": "6.12.113-1"})["linux-image-cloud-amd64"]
        self.assertEqual(u["cves"], {"CVE-2026-143053", "CVE-2026-143094"})

    def test_older_kernel_gets_the_exploited_one_too(self):
        u = self.find({"linux-image-cloud-amd64": "6.12.90-1"})["linux-image-cloud-amd64"]
        feeds.rate([u], LISTED, set(), "2026-11-01")
        self.assertEqual(u["urgency"], "exploited")

    def test_security_archive_without_tracker_entry(self):
        self.assertTrue(self.find({"sudo": "1.9.16p2-3+deb13u8"})["sudo"]["security"])

    def test_ubuntu_notice(self):
        notice = json.loads(sample("ubuntu-notices.json"))["notices"][0]
        p = notice["release_packages"]["noble"][0]
        updates = feeds.deb_updates({p["name"]: "0"}, [{p["name"]: (p["version"], p["name"], p["version"])}], [])
        feeds.apply_ubuntu_notices(updates, [notice], "noble")
        self.assertEqual(updates[0]["cves"], set(notice["cves_ids"]))


class Others(unittest.TestCase):
    def test_freebsd_base_patch_level(self):
        updates = []
        installed = {"freebsd-base": "14.5-RELEASE-p3", "curl": "8.22.0"}
        vulns = feeds.parse_vuxml(sample("vuxml.xml"))
        feeds.apply_vuxml(updates, installed, vulns)
        self.assertEqual((updates[0]["package"], updates[0]["available"], updates[0]["cves"]), ("freebsd-base", "14.5_5", {"CVE-2026-127756"}))
        updates = []
        feeds.apply_vuxml(updates, {"freebsd-base": "14.5-RELEASE-p5"}, vulns)
        self.assertEqual(updates, [])

    def test_freebsd_package(self):
        updates = feeds.simple_updates({"curl": "8.22.0"}, {"curl": "8.23.0"}, feeds.versions.pkg)
        feeds.apply_vuxml(updates, {"curl": "8.22.0"}, feeds.parse_vuxml(sample("vuxml.xml")))
        self.assertIn("CVE-2026-86414", updates[0]["cves"])

    def test_arch_severity(self):
        updates = feeds.simple_updates({"php": "8.5.11-1"}, {"php": "8.5.13-1"}, feeds.versions.pacman)
        feeds.apply_arch_tracker(updates, json.loads(sample("arch-tracker.json")))
        feeds.rate(updates, LISTED, set(), "2026-12-01", has_cves=False)
        self.assertEqual(updates[0]["urgency"], "critical")

    def test_product_name_is_only_used_without_hole_lists(self):
        def kernel():
            return feeds.simple_updates({"linux": "7.2.11.arch1-1"}, {"linux": "7.3.9.arch1-1"}, feeds.versions.pacman)
        self.assertEqual(feeds.rate(kernel(), LISTED, set(), "2026-11-01", has_cves=False)[0]["urgency"], "exploited")
        self.assertEqual(feeds.rate(kernel(), LISTED, set(), "2026-12-10", has_cves=False)[0]["urgency"], "normal")
        self.assertEqual(feeds.rate(kernel(), LISTED, set(), "2026-11-01")[0]["urgency"], "normal")

    def test_fetcher_remembers_failures(self):
        calls = []

        def broken():
            calls.append(1)
            raise OSError("down")
        f = feeds.Fetcher()
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                f("x", broken)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
