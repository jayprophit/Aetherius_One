"""Stage 38 verification that the recovered 620-record requirement baseline is intact."""
import hashlib
import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

BASELINE = os.path.join(ROOT, "audit", "2026-12-25", "requirements_baseline.json")
RECOVERED = os.path.join(ROOT, "programme", "recovered", "REQUIREMENT_CROSSWALK.recovered-fd11f78.json")
REGISTRY = os.path.join(ROOT, "registry", "REQUIREMENT_CROSSWALK.json")


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class RequirementsBaselineTests(unittest.TestCase):
    def test_620_original_ids_unique_and_ordered(self):
        doc = _load(BASELINE)
        reqs = doc["requirements"]
        ids = [r["requirement_id"] for r in reqs]
        self.assertEqual(len(ids), 620)
        self.assertEqual(len(set(ids)), 620)
        self.assertEqual(ids[0], "INF-001")
        self.assertEqual(ids[-1], "INF-620")
        self.assertEqual(doc["requirements_total"], 620)
        self.assertEqual(doc["independent_verified"], 0)

    def test_recovered_and_registry_crosswalk_are_byte_identical(self):
        with open(RECOVERED, "rb") as f:
            a = hashlib.sha256(f.read()).hexdigest()
        with open(REGISTRY, "rb") as f:
            b = hashlib.sha256(f.read()).hexdigest()
        self.assertEqual(a, b)
        recovered = _load(RECOVERED)["requirements"]
        registry = _load(REGISTRY)["requirements"]
        self.assertEqual(len(recovered), 620)
        self.assertEqual([r["requirement_id"] for r in recovered],
                         [r["requirement_id"] for r in registry])

    def test_baseline_ids_equal_crosswalk_ids(self):
        baseline = {r["requirement_id"] for r in _load(BASELINE)["requirements"]}
        recovered = {r["requirement_id"] for r in _load(RECOVERED)["requirements"]}
        self.assertEqual(baseline, recovered)
        self.assertEqual(len(baseline), 620)


if __name__ == "__main__":
    unittest.main()
