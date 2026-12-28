"""Stage 109D: capability-failure envelopes must never complete a programme task."""
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from harness.federation_orchestration import validate_result  # noqa: E402


class ResultValidationTests(unittest.TestCase):
    def test_ok_false_envelope_is_rejected_even_without_verify_spec(self):
        output = {"ok": False, "capability": "engineering.discover",
                  "error": {"code": "proxy_unreachable", "message": "ConnectionRefusedError"}}
        failures = validate_result(output, {"node_id": "node-b"}, {})
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["code"], "remote_reported_failure")
        self.assertIn("proxy_unreachable", failures[0]["detail"])

    def test_ok_true_envelope_processes_normally(self):
        output = {"ok": True, "result": {"value": 1}}
        self.assertEqual(validate_result(output, {}, {}), [])
        failures = validate_result(output, {}, {"expected_source_runtime": "Ergynth"})
        self.assertTrue(any(f["code"] == "unexpected_runtime" for f in failures))

    def test_structured_error_codes_are_surfaced(self):
        out = {"ok": False, "error": {"code": "permission_denied"}}
        failures = validate_result(out, {}, {"expected_source_runtime": "Ergynth"})
        codes = {f["code"] for f in failures}
        self.assertIn("remote_reported_failure", codes)
        self.assertIn("unexpected_runtime", codes)


if __name__ == "__main__":
    unittest.main()
