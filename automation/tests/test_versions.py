import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from lib import versions as v  # noqa: E402


class Versions(unittest.TestCase):
    def order(self, fn, *pairs):
        for a, b in pairs:
            self.assertLess(fn(a, b), 0, (a, b))
            self.assertGreater(fn(b, a), 0, (b, a))
            self.assertEqual(fn(a, a), 0)

    def test_rpm(self):
        self.order(v.rpm, ("5.14.0-687.61.1.el9_8", "5.14.0-741.38.1.el9_9"), ("1.0~rc1-1", "1.0-1"), ("1.0-1", "1.0^git1-1"), ("1.0^git1-1", "1.0.1-1"),
                   ("0:2.0-1", "1:1.0-1"), ("1.9-1", "1.10-1"), ("1.0a-1", "1.0.1-1"))

    def test_rpm_epoch_unknown_on_one_side(self):
        self.assertEqual(v.rpm("3.5.10-1.el9", "1:3.5.10-1.el9"), 0)

    def test_deb(self):
        self.order(v.deb, ("6.12.113-1", "6.12.122-1"), ("1.0~rc1-1", "1.0-1"), ("1.0-1", "1.0-1+b1"), ("1.0-1+deb13u1", "1.0-1+deb13u2"),
                   ("9.9-1", "1:0.1-1"), ("3.0.20-1~deb12u2", "3.0.20-1"), ("1.0-9", "1.0-10"))

    def test_pacman(self):
        self.order(v.pacman, ("7.2.11.arch1-1", "7.3.9.arch1-1"), ("10.6p1-2", "10.6p2-1"), ("9-1", "1:1-1"))

    def test_pkg(self):
        self.order(v.pkg, ("14.5_3", "14.5_5"), ("14.5", "14.5_1"), ("1.9,1", "1.0,2"), ("1.2.9", "1.2.10"), ("15.1p6", "15.1p8"))


if __name__ == "__main__":
    unittest.main()
