"""Durable work-package registry regression tests (WPK-A..G)."""
import json
import os
import unittest

from harness import schema

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REGISTRY = "registry/WORK_PACKAGES.json"


class TestWorkPackageRegistry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obj = json.load(open(os.path.join(ROOT, REGISTRY), encoding="utf-8"))

    def test_registry_validates_and_contains_b_through_g(self):
        self.assertEqual(schema.validate_json_object("work_packages", self.obj, ROOT), [])
        ids = [w["id"] for w in self.obj["work_packages"]]
        self.assertEqual(len(ids), len(set(ids)))
        for required in ("WPK-A", "WPK-B", "WPK-C", "WPK-D", "WPK-E", "WPK-F", "WPK-G"):
            self.assertIn(required, ids)

    def test_repo_schema_includes_work_package_registry(self):
        res = schema.validate_repo(ROOT)
        self.assertTrue(res["ok"], res["errors"])

    def test_authoritative_criteria_registry_validates(self):
        obj = json.load(open(os.path.join(ROOT, "registry", "REQUIREMENT_CRITERIA.json"), encoding="utf-8"))
        self.assertEqual(schema.validate_json_object("requirement_criteria", obj, ROOT), [])
        ids = {r["requirement_id"]: [c["id"] for c in r["criteria"]] for r in obj["requirements"]}
        self.assertEqual(len(ids["INF-411"]), 5)
        self.assertEqual(len(ids["INF-412"]), 5)
        self.assertEqual(len(ids["INF-413"]), 4)
        self.assertEqual(len(ids["INF-414"]), 4)

    def test_research_candidates_are_proposed_and_crosswalked(self):
        obj = json.load(open(os.path.join(ROOT, "registry", "RESEARCH_CANDIDATES.json"), encoding="utf-8"))
        self.assertEqual(schema.validate_json_object("research_candidates", obj, ROOT), [])
        self.assertEqual(len(obj["candidates"]), 280)
        self.assertEqual(len(obj["subsystems"]), 6)
        self.assertTrue(all(s["authoritative_requirement_added"] is False for s in obj["subsystems"]))
        self.assertTrue(obj["subsystem"]["authoritative_requirement_added"] is False)
        cross = json.load(open(os.path.join(ROOT, "registry", "REQUIREMENT_CROSSWALK.json"), encoding="utf-8"))
        valid = {r["requirement_id"] for r in cross["requirements"]}
        by_sub = {}
        for c in obj["candidates"]:
            self.assertFalse(c["authoritative_requirement_registered"])
            self.assertEqual(c["status"], "proposed_research_candidate")
            self.assertTrue(c["related_existing_requirements"])
            self.assertTrue(set(c["related_existing_requirements"]) <= valid, c["id"])
            by_sub[c["subsystem"]] = by_sub.get(c["subsystem"], 0) + 1
        self.assertEqual(by_sub.get("AU-CUE"), 40)
        self.assertEqual(by_sub.get("G-PWME"), 50)
        self.assertEqual(by_sub.get("ASHIE"), 70)
        self.assertEqual(by_sub.get("ASHIE-TRE"), 30)
        self.assertEqual(by_sub.get("ASHIE-QRE"), 50)
        self.assertEqual(by_sub.get("AUEH"), 40)
        self.assertEqual(len({c["id"] for c in obj["candidates"]}), 280)
        aueh = next(s for s in obj["subsystems"] if s["id"] == "AUEH")
        self.assertEqual(len(aueh["maturity_levels"]), 16)
        self.assertEqual(aueh["harness_categories_implemented"], [])

    def test_strict_integration_mode_toggle(self):
        from harness.integration_tests import test_requirement_package_artifacts as I
        self.assertFalse(I.strict_integration_enabled({}))
        self.assertTrue(I.strict_integration_enabled({"PI_AGENT_STRICT_INTEGRATION": "1"}))
        self.assertTrue(I.strict_integration_enabled({"PI_AGENT_REQUIRE_GENERATED_ARTIFACTS": "true"}))


if __name__ == "__main__":
    unittest.main()
