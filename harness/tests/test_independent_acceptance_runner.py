"""Exact cited-test execution rather than exit-code-only acceptance."""
import unittest

from tools import independent_acceptance as runner

PATH = "harness/tests/fixtures/acceptance_runner_cases.py"
MODULE = "harness.tests.fixtures.acceptance_runner_cases"


class CitedAcceptanceRunnerTests(unittest.TestCase):
    def test_exact_positive(self):
        r = runner.run_node(MODULE, "AcceptanceCases.test_pass", 10)
        self.assertTrue(r["passed"], r)
        self.assertEqual(r["tests_run"], 1)
        self.assertEqual(r["executed_test_ids"], [MODULE + ".AcceptanceCases.test_pass"])

    def test_skip_not_pass(self):
        r = runner.run_node(MODULE, "AcceptanceCases.test_skip", 10)
        self.assertFalse(r["passed"], r)
        self.assertEqual(r["skipped"], 1)

    def test_expected_failure_not_pass(self):
        r = runner.run_node(MODULE, "AcceptanceCases.test_expected_failure", 10)
        self.assertFalse(r["passed"], r)
        self.assertEqual(r["expected_failures"], 1)

    def test_zero_test_not_pass(self):
        r = runner.run_node(MODULE, "ZeroCase.test_zero", 10)
        self.assertFalse(r["passed"], r)
        self.assertEqual(r["tests_run"], 0)

    def test_failure_not_pass(self):
        self.assertFalse(runner.run_node(MODULE, "AcceptanceCases.test_fail", 10)["passed"])

    def test_no_whole_class_or_nonexistent_qualified_method(self):
        for node in ("AcceptanceCases", "AcceptanceCases.missing", "AcceptanceCases.test_pass.extra"):
            with self.subTest(node=node):
                self.assertFalse(runner.run_node(MODULE, node, 10)["passed"])
                self.assertTrue(runner.resolve_citation(PATH, node)[1].startswith("unresolved"))

    def test_exact_source_and_ambiguous_bare_method(self):
        self.assertEqual(runner.resolve_citation(PATH, "AcceptanceCases.test_pass")[0],
                         "AcceptanceCases.test_pass")
        self.assertEqual(runner.resolve_citation(PATH, "test_skip")[0], "AcceptanceCases.test_skip")
        self.assertTrue(runner.resolve_citation(PATH, "test_pass")[1].startswith("unresolved"))
        self.assertTrue(runner.resolve_citation("../external.py", "Case.test_pass")[1].startswith("unresolved"))
        self.assertFalse(runner.run_node("os", "PathLike.test_pass", 10)["passed"])


if __name__ == "__main__":
    unittest.main()
