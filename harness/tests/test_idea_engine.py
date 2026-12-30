import json, os, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.idea_engine import interpret_idea

class IdeaEngineTests(unittest.TestCase):
    def test_app_idea_generates_traceable_plan_and_work_packages(self):
        p = interpret_idea("Build a secure appointment booking web app with login, database and mobile-friendly interface. It must support staff calendars and notifications.", mode="auto", audience="clinics")
        self.assertEqual(p["mode"], "applications")
        self.assertEqual(p["feasibility"]["verdict"], "not_yet_assessed")
        self.assertFalse(p["external_actions_executed"])
        self.assertTrue(any("frontend" in d for d in p["deliverables"]))
        self.assertTrue(any("authentication" in d for d in p["deliverables"]))
        ids = {c["id"] for c in p["capability_mapping"]}
        self.assertIn("UCR-010", ids); self.assertIn("UCR-011", ids)
        titles = " ".join(w["title"].lower() for w in p["work_packages"])
        phases = {w["phase"] for w in p["work_packages"]}
        for expected in ("frontend", "backend"):
            self.assertIn(expected, titles)
        for phase in ("testing", "release", "build", "requirements"):
            self.assertIn(phase, phases)
        self.assertTrue(p["plan_id"].startswith("IDEA-"))
    def test_physical_invention_is_not_claimed_as_validated(self):
        p = interpret_idea("Design a low-cost robot device for sorting recyclable materials. It must be safe and include material and electronics analysis.", audience="engineering team")
        self.assertEqual(p["mode"], "physical-products")
        self.assertTrue(any("safety" in r.lower() for r in p["risks"]))
        self.assertEqual(p["feasibility"]["verdict"], "not_yet_assessed")
        titles = " ".join(w["title"].lower() for w in p["work_packages"])
        self.assertIn("engineering", titles)
    def test_short_idea_requires_clarification_and_persists(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "plan.json")
            p = interpret_idea("make something useful", audience="general", store_path=path)
            self.assertEqual(p["mode"], "ask")
            self.assertTrue(p["missing_information"])
            saved = json.load(open(path))
            self.assertEqual(saved["plan_id"], p["plan_id"])
            self.assertEqual(oct(os.stat(path).st_mode & 0o777), "0o600")
        with self.assertRaises(ValueError):
            interpret_idea("short")
        with self.assertRaises(ValueError):
            interpret_idea("build an app with enough words", mode="not-a-mode")
if __name__ == "__main__": unittest.main()
