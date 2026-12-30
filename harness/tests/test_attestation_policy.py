"""Positive/negative policy tests for hosted attestation verification bindings."""
import base64
import copy
import json
from pathlib import Path
import unittest

from harness import attestation_policy as AP

ROOT = Path(__file__).resolve().parents[2]
COMMIT = "74b5cd4e93c0547882f83426b020ac6cb23507964a3be66e8184e113d470adb1"
RUN_URI = "https://github.com/jayprophit/Aetherius_One/actions/runs/52794201906/attempts/1"
SUBJECT = "sha256:0d4e962f0e3c837ae78d52d36afa8e15ad6fc4b5f2ccd41cb819155eaeae96f6"
ZIP = "sha256:2351fc8678b0eb81f4b63c1421d63c2d68d3034b6e5a741b78972bbffa4cd78c"
SAN = "https://github.com/jayprophit/Aetherius_One/.github/workflows/aone-independent-verify.yml@refs/heads/main"


def make_request():
    return {
        "schema": AP.REQUEST_SCHEMA,
        "request_id": "VR-INF-616-0001",
        "requirement_ids": ["INF-616"],
        "repository": "jayprophit/Aetherius_One",
        "attested_artifact_id": 18267056165,
        "attested_artifact_zip_sha256": ZIP,
        "subject_name": "aone-independent-verification.json",
        "subject_sha256": SUBJECT,
        "expected_commit": COMMIT,
        "expected_workflow": ".github/workflows/aone-independent-verify.yml",
        "expected_ref": "refs/heads/main",
        "expected_run_id": 52794201906,
        "trusted_issuer": "https://token.actions.githubusercontent.com",
        "expected_runner_environment": "github-hosted",
        "expected_predicate_type": "https://slsa.dev/provenance/v1",
        "authorization": "standing-owner-authority:WP-AONE-TRUST-001",
        "created_at": "2026-12-30T19:00:00Z",
    }


def make_statement():
    return {
        "predicateType": "https://slsa.dev/provenance/v1",
        "subject": [{"name": "aone-independent-verification.json",
                     "digest": {"sha256": SUBJECT.split(":", 1)[1]}}],
        "predicate": {
            "buildDefinition": {
                "externalParameters": {
                    "workflow": {"repository": "https://github.com/jayprophit/Aetherius_One",
                                 "path": ".github/workflows/aone-independent-verify.yml",
                                 "ref": "refs/heads/main"}
                },
                "resolvedDependencies": [{"digest": {"gitCommit": COMMIT}}],
            },
            "runDetails": {"metadata": {"invocationId": RUN_URI}},
        },
    }


def make_gh_output():
    payload = base64.b64encode(json.dumps(make_statement()).encode()).decode()
    return [{
        "verificationResult": {"signature": {"certificate": {
            "subjectAlternativeName": SAN,
            "issuer": "https://token.actions.githubusercontent.com",
            "githubWorkflowSHA": COMMIT,
            "runInvocationURI": RUN_URI,
            "runnerEnvironment": "github-hosted",
        }}},
        "attestation": {"bundle": {"dsseEnvelope": {"payload": payload}}},
    }]


class AttestationPolicyTests(unittest.TestCase):
    def test_prepared_attestation_request_is_valid(self):
        raw = (ROOT / "programme/verification/requests/VR-INF-616-0001.attestation.json").read_text(encoding="utf-8")
        req = AP.load_json_strict(raw)
        AP.validate_request(req)
        self.assertEqual(req["subject_sha256"], SUBJECT)
        self.assertEqual(req["attested_artifact_zip_sha256"], ZIP)

    def test_positive_verified_policy(self):
        req = make_request()
        result = AP.verify_attestation_policy(
            make_gh_output(), req, generated_at="2026-12-30T19:05:00Z",
            artifact_zip_digest=ZIP, subject_file_sha256=SUBJECT)
        self.assertTrue(result["verified"], result)
        self.assertEqual(result["outcome"], "verified")
        self.assertTrue(all(result["checks"].values()))
        AP.validate_result(result)

    def test_negative_binding_controls(self):
        req = make_request()
        cases = [
            ("issuer", lambda o: o[0]["verificationResult"]["signature"]["certificate"].update(issuer="https://evil.example")),
            ("san", lambda o: o[0]["verificationResult"]["signature"]["certificate"].update(subjectAlternativeName="https://github.com/other/repo/.github/workflows/x.yml@refs/heads/main")),
            ("sha", lambda o: o[0]["verificationResult"]["signature"]["certificate"].update(githubWorkflowSHA="f" * 64)),
            ("run", lambda o: o[0]["verificationResult"]["signature"]["certificate"].update(runInvocationURI="https://github.com/jayprophit/Aetherius_One/actions/runs/1/attempts/1")),
            ("runner", lambda o: o[0]["verificationResult"]["signature"]["certificate"].update(runnerEnvironment="self-hosted")),
        ]
        for name, mutate in cases:
            out = copy.deepcopy(make_gh_output())
            mutate(out)
            result = AP.verify_attestation_policy(out, req, artifact_zip_digest=ZIP, subject_file_sha256=SUBJECT)
            with self.subTest(name=name):
                self.assertFalse(result["verified"], result)
                self.assertEqual(result["outcome"], "rejected")
        for kwargs in ({"artifact_zip_digest": "sha256:" + "0" * 64},
                       {"subject_file_sha256": "sha256:" + "1" * 64}):
            result = AP.verify_attestation_policy(make_gh_output(), req,
                                                  artifact_zip_digest=kwargs.get("artifact_zip_digest", ZIP),
                                                  subject_file_sha256=kwargs.get("subject_file_sha256", SUBJECT))
            self.assertFalse(result["verified"])

    def test_tampered_predicate_subject_commit_or_workflow_rejected(self):
        req = make_request()
        for mutate in (
            lambda s: s["subject"][0]["digest"].update(sha256="0" * 64),
            lambda s: s["predicate"]["buildDefinition"]["resolvedDependencies"][0]["digest"].update(gitCommit="e" * 64),
            lambda s: s["predicate"]["buildDefinition"]["externalParameters"]["workflow"].update(ref="refs/heads/other"),
            lambda s: s["predicate"]["buildDefinition"]["externalParameters"]["workflow"].update(path=".github/workflows/other.yml"),
            lambda s: s.update(predicateType="https://example.com/other"),
            lambda s: s["predicate"]["runDetails"]["metadata"].update(invocationId="https://github.com/jayprophit/Aetherius_One/actions/runs/1/attempts/1"),
        ):
            out = make_gh_output()
            stmt = json.loads(base64.b64decode(out[0]["attestation"]["bundle"]["dsseEnvelope"]["payload"]))
            mutate(stmt)
            out[0]["attestation"]["bundle"]["dsseEnvelope"]["payload"] = base64.b64encode(json.dumps(stmt).encode()).decode()
            result = AP.verify_attestation_policy(out, req, artifact_zip_digest=ZIP, subject_file_sha256=SUBJECT)
            self.assertFalse(result["verified"], result)

    def test_empty_or_malformed_gh_output_rejected(self):
        req = make_request()
        for bad in ([], {}, "x"):
            with self.assertRaises(AP.AttestationPolicyError):
                AP.verify_attestation_policy(bad, req)
        result = AP.verify_attestation_policy([{}], req)
        self.assertFalse(result["verified"])
        self.assertEqual(result["outcome"], "rejected")

    def test_request_authorization_and_duplicate_keys(self):
        req = make_request()
        req["authorization"] = "because"
        with self.assertRaises(AP.AttestationPolicyError):
            AP.validate_request(req)
        with self.assertRaises(AP.AttestationPolicyError):
            AP.load_json_strict('{"a":1,"a":2}')


if __name__ == "__main__":
    unittest.main(verbosity=2)
