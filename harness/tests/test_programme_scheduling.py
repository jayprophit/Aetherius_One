"""Tests for dependency-aware scheduling in ProgrammeControlStore (Stage 36)."""
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from harness import programme_control as PC  # noqa: E402


def make(task_id, *, deps=None, title="Task", tags=None, refs=None, env="gha-linux", priority="P2"):
    return {"task_id": task_id, "title": title, "project": "Aetherius_One", "priority": priority,
            "acceptance_criteria": ["criterion"], "evidence_required": ["sha256:x"],
            "execution_environment": env, "source_refs": list(refs or []),
            "dependencies": list(deps or []), "tags": list(tags or [])}


class TestProgrammeScheduling(unittest.TestCase):
    def seed(self, store):
        store.register_task(make("TASK-ROOT", title="Enable runtime integration for Genesis", tags=["functional"], priority="P1"), session="s", now=100)
        store.register_task(make("TASK-SEC", title="Fix bridge transaction security defect", deps=["TASK-ROOT"], refs=["TCB-F021"], tags=["security"], priority="P1"), session="s", now=100)
        store.register_task(make("TASK-VERIFY", title="Independent verification review package", deps=["TASK-SEC"], tags=["verification"], priority="P2"), session="s", now=100)
        store.register_task(make("TASK-ADMIN", title="Administrative registry inventory", tags=["administrative"], env="local", priority="P3"), session="s", now=100)
        store.register_task(make("TASK-BLOCKED", title="Dependent integration after verification", deps=["TASK-VERIFY"], tags=["functional"], priority="P0"), session="s", now=100)
        store.register_task(make("TASK-ISOLATED", title="Independent documentation cleanup", tags=["documentation"], env="local", priority="P4"), session="s", now=100)

    def test_ready_blocked_independent_unblocking_critical_security_and_environment(self):
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            self.seed(store)
            report = store.scheduling_report(now=101)
            self.assertEqual(report["schema"], "aetherius.scheduling-report/v1")
            self.assertEqual(report["counts"]["total"], 6)
            self.assertEqual(report["counts"]["ready"], 3)  # ROOT, ADMIN, ISOLATED
            self.assertEqual(report["counts"]["blocked"], 3)
            self.assertEqual(set(report["independent_ready"]), {"TASK-ADMIN", "TASK-ISOLATED"})
            self.assertEqual(report["unblocking_ready"], ["TASK-ROOT"])
            self.assertIn("TASK-ROOT", report["critical_path"])
            self.assertIn("TASK-SEC", report["critical_path"])
            self.assertIn("TASK-VERIFY", report["critical_path"])
            self.assertIn("TASK-BLOCKED", report["critical_path"])
            self.assertEqual(report["security_critical_ready"], [])
            self.assertEqual(report["functional_integration_ready"], ["TASK-ROOT"])
            self.assertEqual(set(report["administrative_ready"]), {"TASK-ADMIN", "TASK-ISOLATED"})
            self.assertEqual(report["suggested_order"][0], "TASK-ROOT")
            local = store.scheduling_report(now=101, environment="local")
            self.assertEqual(set(local["resource_compatible_ready"]), {"TASK-ADMIN", "TASK-ISOLATED"})
            self.assertEqual(local["suggested_order"][0], "TASK-ADMIN")

    def test_security_critical_and_verification_tasks_become_ready_after_completion(self):
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            self.seed(store)
            store.acquire_lease("TASK-ROOT", session="worker", now=102)
            store.complete_task("TASK-ROOT", session="worker", evidence_digest="sha256:" + "a" * 64, now=103)
            report = store.scheduling_report(now=104)
            self.assertEqual(report["security_critical_ready"], ["TASK-SEC"])
            self.assertEqual(report["suggested_order"][0], "TASK-SEC")
            self.assertEqual(report["unblocking_ready"], ["TASK-SEC"])
            store.acquire_lease("TASK-SEC", session="worker", now=105)
            store.complete_task("TASK-SEC", session="worker", evidence_digest="sha256:" + "b" * 64, now=106)
            report2 = store.scheduling_report(now=107)
            self.assertEqual(report2["verification_ready"], ["TASK-VERIFY"])
            missing = [x for x in report2["blocked"] if x["task_id"] == "TASK-BLOCKED"][0]
            self.assertIn("TASK-VERIFY", missing["missing_dependencies"])

    def test_leased_tasks_are_not_ready_and_limit_is_advisory(self):
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            self.seed(store)
            store.acquire_lease("TASK-ROOT", session="worker", now=102)
            report = store.scheduling_report(now=103, limit=1)
            self.assertEqual(len(report["ready"]), 1)
            self.assertNotIn("TASK-ROOT", report["suggested_order"])
            body = store.get_task("TASK-ROOT", now=103)["body"]
            self.assertEqual(body["status"], "leased")

    def test_registry_tasks_read_only_analysis(self):
        tasks = [make("TASK-A", title="Integrate kernel compute runtime", priority="P1"),
                 make("TASK-B", title="Verify integration security", deps=["TASK-A"], refs=["TCB-F021"], priority="P1")]
        tasks[0]["status"] = "queued"; tasks[1]["status"] = "queued"
        with tempfile.TemporaryDirectory() as td:
            store = PC.ProgrammeControlStore(td)
            report = store.scheduling_report(registry_tasks=tasks)
            self.assertEqual(report["counts"]["ready"], 1)
            self.assertEqual(report["suggested_order"], ["TASK-A"])
            self.assertEqual(report["unblocking_ready"], ["TASK-A"])
            self.assertIn("TASK-B", report["critical_path"])
            self.assertEqual(store.list_tasks()["tasks"], [])


if __name__ == "__main__":
    unittest.main()
