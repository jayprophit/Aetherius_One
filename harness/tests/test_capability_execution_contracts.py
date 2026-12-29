"""Negative controls for provider-reported test execution evidence."""
import unittest
from copy import deepcopy
from harness.capability_result_contracts import validate_capability_result
from harness.tests.test_scheduler_federation_adapter import TEST_PAYLOAD, valid_result


class ExecutionContractTests(unittest.TestCase):
    def setUp(self):
        self.payload = deepcopy(TEST_PAYLOAD)
        self.result = valid_result("engineering.test_execute", self.payload)

    def check(self, result, payload=None, expected=False):
        self.assertEqual(validate_capability_result("engineering.test_execute",
                         {"ok": True, "result": result}, self.payload if payload is None else payload)[0], expected)

    def test_valid_execution(self):
        self.check(self.result, expected=True)

    def test_digest_is_bound_to_command(self):
        self.check(dict(self.result, argv_sha256="0"*64))
        self.check(self.result, dict(self.payload, argv=["python3", "-m", "unittest", "tests.other"]))

    def test_request_requires_explicit_safe_selection(self):
        for selection in (None, [], ["../secrets"], ["/tmp"], ["src", "src"], ["src", "src/app.py"]):
            with self.subTest(selection=selection):
                self.check(self.result, dict(self.payload, include_paths=selection))

    def test_request_rejects_ambiguous_command_and_timeout(self):
        for argv in ([], ["bash","-c","true"], ["python","-m","unittest","-v"],
                     ["python","-m","unittest","discover","-s","../tests"]):
            self.check(self.result, dict(self.payload, argv=argv))
        for timeout in (True, 0, 301, "60"):
            self.check(self.result, dict(self.payload, timeout_seconds=timeout))

    def test_missing_or_false_sandbox_metadata(self):
        for key in ("git_dir_absent", "aetherius_state_absent", "writes_contained", "explicit_selection"):
            result = deepcopy(self.result)
            result["sandbox"][key] = False
            self.check(result)
        for key, value in (("mode","custom"), ("files_copied",0), ("files_copied",True),
                           ("files_copied",2001), ("bytes_copied", 50*1024*1024+1),
                           ("bytes_copied",-1), ("excluded_credentials",-1)):
            result = deepcopy(self.result)
            result["sandbox"][key] = value
            self.check(result)

    def test_zero_or_only_skipped_tests_not_accepted(self):
        for tail in ("", "Ran 0 tests in 0.000s\n\nOK\n",
                     "Ran 1 test in 0.001s\n\nOK (skipped=1)\n",
                     "Ran 1 test in 0.001s\n\nOK (expected failures=1)\n",
                     "Ran 1 test in 0.001s\n\nFAILED (failures=1)\n"):
            self.check(dict(self.result, stderr_tail=tail))
        self.check(dict(self.result, stderr_tail="Ran 2 tests in 0.003s\n\nOK (skipped=1)\n"), expected=True)
