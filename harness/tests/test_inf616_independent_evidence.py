"""Durable evidence binding checks for INF-616 independent verification result."""
import hashlib
import json
from pathlib import Path
import unittest

from harness import independent_verification as IV

ROOT = Path(__file__).resolve().parents[2]
REQ = ROOT / "programme/verification/requests/VR-INF-616-0001.json"
RES = ROOT / "programme/verification/independent/VR-INF-616-0001.result.json"
EVAL = ROOT / "programme/verification/independent/VR-INF-616-0001.evaluation.json"


class Inf616IndependentEvidenceTests(unittest.TestCase):
    def test_result_binds_to_authorised_request_and_attestation_subject(self):
        request = IV.load_json_strict(REQ.read_bytes())
        result = IV.load_json_strict(RES.read_bytes())
        evaluation = json.loads(EVAL.read_text(encoding="utf-8"))
        self.assertEqual(result["request_id"], "VR-INF-616-0001")
        self.assertEqual(result["requirement_ids"] if "requirement_ids" in result else request["requirement_ids"], ["INF-616"])
        self.assertEqual(result["candidate_commit"], request["candidate_commit"])
        self.assertEqual(result["tree_sha"], request["tree_sha"])
        self.assertEqual(result["verifier_id"], request["verifier_id"])
        self.assertEqual(result["evidence_digest"], IV.compute_evidence_digest(result))
        self.assertEqual(evaluation["result_evidence"]["evidence_digest"], result["evidence_digest"])
        self.assertEqual(evaluation["result_evidence"]["subject_sha256"],
                         "sha256:" + hashlib.sha256(RES.read_bytes()).hexdigest())
        self.assertEqual(evaluation["result_evidence"]["subject_sha256"],
                         "sha256:0d4e962f0e3c837ae78d52d36afa8e15ad6fc4b5f2ccd41cb819155eaeae96f6")
        decision = IV.evaluate_result(request, result)
        self.assertTrue(decision["eligible_for_independent_acceptance"])
        self.assertFalse(decision["acceptance_granted"])
        self.assertTrue(decision["controller_acceptance_required"])
        self.assertEqual(evaluation["evaluation"]["acceptance_granted"], False)
        self.assertEqual(evaluation["evaluation"]["eligible_for_independent_acceptance"], True)
        self.assertEqual(evaluation["attestation_binding"]["resolved_commit"],
                         "74b5cd4e93c0547882f83426b020ac6cb23507964a3be66e8184e113d470adb1")
        self.assertEqual(evaluation["result_evidence"]["workflow_run_id"], 52794201906)


if __name__ == "__main__":
    unittest.main(verbosity=2)
