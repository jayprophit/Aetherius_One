"""Actual registration, lease and completion authority boundary regressions."""
import json
from pathlib import Path
import tempfile
import unittest

from harness import programme_control as PC, programme_sync as SYNC
from harness.tests.test_programme_control import task


class ProgrammeAuthorityBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = PC.ProgrammeControlStore(str(self.root / "control"))
        self.first = "TASK-DEPENDENCY-A"
        self.second = "TASK-DEPENDENCY-B"

    def snapshot(self):
        return {p.name: p.read_bytes() for p in (Path(self.store.state_path), Path(self.store.journal_path)) if p.exists()}

    def test_forged_initial_completion_or_lease_status_refused(self):
        for status in ("completed","in_progress","leased","blocked","cancelled"):
            with self.subTest(status=status):
                with self.assertRaisesRegex(PC.ProgrammeControlError,"queued status"):
                    self.store.register_task(task(self.first,status=status),session="fixture",now=1)
        for prop in ("completion","completion_evidence"):
            with self.assertRaisesRegex(PC.ProgrammeControlError,"without completion"):
                self.store.register_task(task(self.first,**{prop:{"evidence_digest":"sha256:"+"a"*64}}),
                                         session="fixture",now=1)
        self.assertEqual(self.store.list_tasks()["tasks"],[])
        self.assertEqual(self.store.journal(),[])

    def test_unmet_dependencies_cannot_acquire_effect_capable_lease(self):
        self.store.register_task(task(self.first),session="fixture",now=1)
        self.store.register_task(task(self.second,dependencies=[self.first]),session="fixture",now=2)
        before=self.snapshot()
        with self.assertRaisesRegex(PC.ProgrammeControlError,"dependency not completed"):
            self.store.acquire_lease(self.second,session="direct-worker",now=3)
        self.assertEqual(self.snapshot(),before)
        self.assertIsNone(self.store.get_task(self.second,now=4)["lease"])
        lease=self.store.acquire_lease(self.first,session="fixture",now=4)["lease"]
        self.store.complete_task(self.first,session="fixture",lease_id=lease["lease_id"],
                                 evidence_digest="sha256:"+"a"*64,now=5)
        self.assertEqual([r["task_id"] for r in self.store.eligible_tasks(now=6)],[self.second])
        self.assertTrue(self.store.acquire_lease(self.second,session="direct-worker",now=6)["lease"]["lease_id"])

    def test_legacy_completed_status_without_receipt_cannot_unlock_dependency(self):
        self.store.register_task(task(self.first),session="fixture",now=1)
        self.store.register_task(task(self.second,dependencies=[self.first]),session="fixture",now=2)
        # Simulate the old defective persisted status-only registration.
        path=Path(self.store.state_path);raw=json.loads(path.read_text())
        raw["tasks"][self.first]["body"]["status"]="completed"
        path.write_text(json.dumps(raw))
        self.assertEqual(self.store.eligible_tasks(now=3),[])
        self.assertNotIn(self.second, self.store.scheduling_report(now=3)["ready"])
        with self.assertRaisesRegex(PC.ProgrammeControlError,"dependency not completed"):
            self.store.acquire_lease(self.second,session="direct-worker",now=3)

    def test_malformed_completion_digest_does_not_mutate_or_release(self):
        self.store.register_task(task(self.first),session="fixture",now=1)
        lease=self.store.acquire_lease(self.first,session="fixture",now=2)["lease"]
        before=self.snapshot()
        for malformed in ("sha256:","sha256:xyz","sha256:"+"A"*64,"sha256:"+"b"*63,"sha256:"+"b"*65):
            with self.subTest(malformed=malformed):
                with self.assertRaises(PC.ProgrammeControlError):
                    self.store.complete_task(self.first,session="fixture",lease_id=lease["lease_id"],
                                             evidence_digest=malformed,now=3)
        self.assertEqual(self.snapshot(),before)
        self.assertEqual(self.store.get_task(self.first,now=3)["lease"]["lease_id"],lease["lease_id"])

    def test_sync_missing_historical_completion_is_conflict_not_new_authority(self):
        historical=task(self.first,status="completed",completion_evidence={
            "evidence_digest":"sha256:"+"a"*64,"completed_at":"fixture","independent_verification":False})
        doc={"tasks":[historical,task(self.second,dependencies=[self.first])]}
        path=self.root/"registry.json";path.write_text(json.dumps(doc))
        receipt=SYNC.apply_sync(str(self.root/"control"),str(path))
        self.assertFalse(receipt["applied"])
        self.assertEqual(receipt["task_register_calls"],0)
        self.assertEqual(receipt["plan"]["conflicts"][0]["task_id"],self.first)
        self.assertIn("missing_historical_state_requires_verified_restore",
                      receipt["plan"]["conflicts"][0]["differences"])
        self.assertEqual(self.store.list_tasks()["tasks"],[])
        self.assertEqual(self.store.journal(),[])

    def test_self_or_duplicate_dependency_rejected_before_registration(self):
        for deps in ([self.first],[self.second,self.second]):
            with self.assertRaises(PC.ProgrammeControlError):
                self.store.register_task(task(self.first,dependencies=deps),session="fixture",now=1)
        self.assertEqual(self.store.list_tasks()["tasks"],[])


    def test_direct_federation_never_dispatches_unmet_dependency(self):
        from harness.tests import test_scheduler_federation_adapter as fixture_module
        fixture=fixture_module.AdapterTests(methodName="test_automatically_selected_dependency_chain_completes_through_route")
        try:
            fixture.setUp()
            fixture.store.register_task(fixture_module.task(self.first),session="fixture")
            fixture.store.register_task(fixture_module.task(self.second,deps=[self.first]),session="fixture")
            result=fixture.orch.dispatch_task(self.second,capability="engineering.discover",
                                              payload={"max_files":5},verify=fixture_module.VERIFY)
            self.assertFalse(result["ok"],result)
            self.assertEqual(fixture.node.calls,[])
            self.assertIsNone(fixture.store.get_task(self.second)["lease"])
            self.assertNotEqual(fixture.store.get_task(self.second)["status"],"completed")
        finally:
            fixture.tearDown()

    def test_completion_rechecks_dependency_receipt_after_lease(self):
        self.store.register_task(task(self.first),session="fixture",now=1)
        self.store.register_task(task(self.second,dependencies=[self.first]),session="fixture",now=2)
        first_lease=self.store.acquire_lease(self.first,session="fixture",now=3)["lease"]
        self.store.complete_task(self.first,session="fixture",lease_id=first_lease["lease_id"],
                                 evidence_digest="sha256:"+"a"*64,now=4)
        second_lease=self.store.acquire_lease(self.second,session="fixture",now=5)["lease"]
        # Synthetic corrupted historical state after lease, not a real edit.
        path=Path(self.store.state_path);state=json.loads(path.read_text())
        state["tasks"][self.first]["body"].pop("completion")
        path.write_text(json.dumps(state))
        before=self.snapshot()
        with self.assertRaisesRegex(PC.ProgrammeControlError,"dependency not completed"):
            self.store.complete_task(self.second,session="fixture",lease_id=second_lease["lease_id"],
                                     evidence_digest="sha256:"+"b"*64,now=6)
        self.assertEqual(self.snapshot(),before)
