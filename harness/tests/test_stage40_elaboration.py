"""Verify the proposal batch against the immutable 620-ID source and task."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]

def read(path):
    return json.loads((ROOT / path).read_bytes())

class Stage40ElaborationTests(unittest.TestCase):
    def test_original_ids_and_proposal_fields(self):
        path = ROOT / "registry/REQUIREMENT_CROSSWALK.json"
        baseline = {r["requirement_id"]: r for r in read("registry/REQUIREMENT_CROSSWALK.json")["requirements"]}
        manifest = read("programme/requirements/INF-BATCH-001-PROPOSED-ELABORATION.json")
        task = next(t for t in read("programme/TASKS.json")["tasks"] if t["task_id"] == manifest["task_id"])
        self.assertEqual(len(baseline), 620)
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), manifest["baseline_sha256"])
        self.assertEqual(len(manifest["records"]), 25)
        self.assertEqual([r["requirement_id"] for r in manifest["records"]], task["source_refs"])
        for record in manifest["records"]:
            rid = record["requirement_id"]
            self.assertIn(rid, baseline)
            self.assertNotIn("evidence_status", baseline[rid])
            self.assertEqual(record["baseline_title"], baseline[rid]["name"])
            for key in ("purpose", "required_behaviour", "interfaces", "security_privacy",
                        "failure_recovery", "performance_measurement", "test_plan"):
                self.assertGreater(len(record[key]), 15, (rid, key))
            self.assertGreaterEqual(len(record["proposed_acceptance_criteria"]), 2)
            self.assertEqual(record["criteria_status"], "proposed_not_owner_approved")
            self.assertEqual(record["implementation_status"], "not_assessed")
            self.assertFalse(record["independent_accepted"])

    def test_source_candidates_not_asserted_equivalence(self):
        manifest = read("programme/requirements/INF-BATCH-001-PROPOSED-ELABORATION.json")
        links = read("programme/reconciliation/HANDOFF_REQUIREMENT_CANDIDATES.json")
        matched = 0
        for record in manifest["records"]:
            rid = record["requirement_id"]
            anchors = record["source_basis"]["historical_section_candidates"]
            self.assertEqual(anchors, links["candidate_requirements"].get(rid, []))
            self.assertTrue(set(anchors) <= set(links["section_locators"]))
            matched += bool(anchors)
        self.assertEqual(matched, 16)

if __name__ == "__main__":
    unittest.main()
