"""Cross-process coordination test for ProgrammeControlStore (TASK-SYNC-002).

Runs tools/coordination_demo.py, which spawns genuinely separate OS processes that
contend for one file-backed store. The test asserts the demo's own machine-checked
assertions. On a runtime that cannot spawn processes the test is skipped with an explicit
reason (never silently passed).

This is coordination evidence, not independent verification of any requirement.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "tools" / "coordination_demo.py"


class CrossProcessCoordinationTests(unittest.TestCase):
    def test_multiprocess_coordination_demo_passes(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "report.json"
            try:
                proc = subprocess.run([sys.executable, str(DEMO), "--out", str(out)],
                                      cwd=str(ROOT), capture_output=True, text=True, timeout=180)
            except (OSError, PermissionError) as e:
                self.skipTest(f"process spawning unavailable in this runtime: {e}")
            self.assertTrue(out.exists(), msg=f"demo produced no report; stderr={proc.stderr[-400:]}")
            report = json.loads(out.read_text())
            if report.get("process_spawning") is False:
                self.skipTest(report.get("error", "process spawning unavailable"))
            self.assertEqual(proc.returncode, 0, msg=json.dumps(report.get("assertions")) + proc.stderr[-400:])
            self.assertTrue(report["all_passed"])
            a = report["assertions"]
            for key in ("lease_exclusivity_race", "optimistic_revision_race", "crash_and_lease_recovery",
                        "heartbeat_exclusivity", "idempotent_registration_race", "journal_integrity"):
                self.assertTrue(a.get(key), key)
            r = report["results"]
            self.assertEqual(r["lease_exclusivity_race"]["acquired"], 1)
            self.assertEqual(r["lease_exclusivity_race"]["lease_conflicts"], 5)
            self.assertEqual(len(set(r["lease_exclusivity_race"]["pids"])), 6)
            self.assertEqual(r["crash_and_lease_recovery"]["crash_exit_code"], 3)
            self.assertEqual(r["crash_and_lease_recovery"]["reacquired_outcome"], "acquired")
            self.assertTrue(r["journal_integrity"]["all_verified"])
            self.assertFalse(report.get("independent_verification", False))


if __name__ == "__main__":
    unittest.main()
