"""Regression tests for the reusable independent verification request/result contract."""
import copy
import json
from pathlib import Path
import unittest

from harness import independent_verification as IV

ROOT = Path(__file__).resolve().parents[2]


def make_request():
    return {
        "schema": IV.REQUEST_SCHEMA,
        "request_id": "VR-INF-616-0001",
        "requirement_ids": ["INF-616"],
        "repository": "jayprophit/Aetherius_One",
        "base_commit": "a" * 64,
        "branch": "main",
        "candidate_commit": "b" * 64,
        "tree_sha": "c" * 64,
        "ci_run_id": 12345,
        "verification_mode": "merged_baseline",
        "controller_id": "aetherius-one-controller",
        "verifier_id": "github-actions:aone-independent-verify",
        "verifier_workflow": "jayprophit/Aetherius_One/.github/workflows/aone-independent-verify.yml",
        "allowed_files": ["harness/a.py", "registry/b.json"],
        "test_modules": ["harness.tests.test_aone_independent_verification"],
        "criteria_digest": "sha256:" + "d" * 64,
        "authorization": "standing-owner-authority:WP-AONE-VERIFY-001",
        "created_at": "2026-12-30T13:50:00Z",
    }


def make_result(request, *, failed_checks=()):
    checks = {name: name not in failed_checks for name in sorted(IV.REQUIRED_CHECKS)}
    verified = all(checks.values())
    result = {
        "schema": IV.RESULT_SCHEMA,
        "request_id": request["request_id"],
        "repository": request["repository"],
        "base_commit": request["base_commit"],
        "branch": request["branch"],
        "candidate_commit": request["candidate_commit"],
        "tree_sha": request["tree_sha"],
        "ci_run_id": request["ci_run_id"],
        "verification_mode": request["verification_mode"],
        "verifier_id": request["verifier_id"],
        "verifier_workflow": request["verifier_workflow"],
        "generated_at": "2026-12-30T13:55:00Z",
        "changed_files": list(request["allowed_files"]),
        "checks": checks,
        "docker_tests": {"exit_code": 0 if verified else 1, "passed": verified, "log_excerpt": "Ran 3 tests\nOK"},
        "security_scan": {"patterns": 7, "scanned_bytes": {"harness/a.py": 10}, "hits": []},
        "criteria_digest": request["criteria_digest"],
        "evidence_digest": "",
        "verified": verified,
        "outcome": "verified" if verified else "rejected",
    }
    result["evidence_digest"] = IV.compute_evidence_digest(result)
    return result


class RequestValidationTests(unittest.TestCase):
    def test_prepared_inf616_request_is_valid(self):
        raw = (ROOT / "programme/verification/requests/VR-INF-616-0001.json").read_text(encoding="utf-8")
        request = IV.load_json_strict(raw)
        self.assertEqual(IV.validate_request(request)["request_id"], "VR-INF-616-0001")
        self.assertNotEqual(request["controller_id"], request["verifier_id"])

    def test_request_identity_separation_and_authorization_required(self):
        request = make_request()
        request["verifier_id"] = request["controller_id"]
        with self.assertRaises(IV.VerificationError):
            IV.validate_request(request)
        for field, value in (
            ("authorization", "because"),
            ("allowed_files", []),
            ("test_modules", ["bad module name"]),
            ("criteria_digest", "md5:abc"),
            ("ci_run_id", "12345"),
            ("base_commit", "short"),
            ("verifier_workflow", "workflow.yml"),
            ("schema", "other"),
        ):
            bad = make_request()
            bad[field] = value
            with self.subTest(field=field), self.assertRaises(IV.VerificationError):
                IV.validate_request(bad)

    def test_duplicate_json_keys_rejected(self):
        with self.assertRaises(IV.VerificationError):
            IV.load_json_strict('{"a":1,"a":2}')


class ResultEvaluationTests(unittest.TestCase):
    def test_verified_result_is_eligible_but_not_automatically_accepted(self):
        request = make_request()
        result = make_result(request)
        IV.validate_result(result)
        decision = IV.evaluate_result(request, result)
        self.assertTrue(decision["eligible_for_independent_acceptance"])
        self.assertFalse(decision["acceptance_granted"])
        self.assertTrue(decision["controller_acceptance_required"])
        self.assertEqual(decision["independent_reviewer_identity"], request["verifier_id"])
        self.assertEqual(decision["evidence_digest"], result["evidence_digest"])

    def test_rejected_result_reports_failed_checks(self):
        request = make_request()
        result = make_result(request, failed_checks=("docker_tests_passed", "security_scan_clean"))
        decision = IV.evaluate_result(request, result)
        self.assertFalse(decision["eligible_for_independent_acceptance"])
        self.assertEqual(decision["outcome"], "rejected")
        self.assertIn("docker_tests_passed", decision["reasons"])
        self.assertIn("security_scan_clean", decision["reasons"])

    def test_tampered_evidence_digest_rejected(self):
        request = make_request()
        result = make_result(request)
        result["docker_tests"]["log_excerpt"] = "tampered"
        with self.assertRaises(IV.VerificationError):
            IV.validate_result(result)

    def test_binding_mismatch_rejected(self):
        request = make_request()
        result = make_result(request)
        for field, value in (
            ("candidate_commit", "e" * 64),
            ("tree_sha", "f" * 64),
            ("request_id", "VR-INF-616-0002"),
            ("verifier_id", "someone-else"),
            ("criteria_digest", "sha256:" + "0" * 64),
        ):
            bad = copy.deepcopy(result)
            bad[field] = value
            bad["evidence_digest"] = IV.compute_evidence_digest(bad)
            with self.subTest(field=field), self.assertRaises(IV.VerificationError):
                IV.evaluate_result(request, bad)

    def test_changed_files_must_equal_requested_allowed_files(self):
        request = make_request()
        result = make_result(request)
        result["changed_files"] = ["harness/a.py"]
        result["evidence_digest"] = IV.compute_evidence_digest(result)
        with self.assertRaises(IV.VerificationError):
            IV.evaluate_result(request, result)

    def test_verified_and_outcome_cannot_contradict_checks(self):
        request = make_request()
        for mutate in (
            lambda r: r.update(verified=False),
            lambda r: r.update(outcome="rejected"),
            lambda r: r["checks"].update(security_scan_clean=False),
        ):
            bad = make_result(request)
            mutate(bad)
            bad["evidence_digest"] = IV.compute_evidence_digest(bad)
            with self.assertRaises(IV.VerificationError):
                IV.validate_result(bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
