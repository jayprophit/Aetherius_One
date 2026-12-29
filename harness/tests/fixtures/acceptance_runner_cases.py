"""Deliberate negative controls, not collected by normal test discovery."""
import unittest


class AcceptanceCases(unittest.TestCase):
    def test_pass(self):
        self.assertEqual(2 + 2, 4)

    @unittest.skip("deliberate skip")
    def test_skip(self):
        self.fail("not executed")

    @unittest.expectedFailure
    def test_expected_failure(self):
        self.fail("deliberate expected failure")

    def test_fail(self):
        self.fail("deliberate failure")


class ZeroCase(unittest.TestCase):
    def run(self, result=None):
        # Simulates a custom suite/runner that returns without any execution.
        return result

    def test_zero(self):
        self.fail("not executed")


class OtherClass(unittest.TestCase):
    def test_pass(self):
        pass
