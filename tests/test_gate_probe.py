"""Temporary failing assertion used to exercise the PR gate. Never merge."""
import unittest

from failrecall.scoring import Evidence, score


class ProtectionProbe(unittest.TestCase):
    def test_deliberately_wrong_expectation(self):
        # Simulate an incorrect expectation for a wrapper that hides exit 1.
        report = score("probe", b"TestCart", b"TestCart", Evidence(("TestCart",), ()), 1, 0)
        self.assertTrue(report.passed, "Expected failure for required-check validation")
