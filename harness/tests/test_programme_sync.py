"""Stage 38 regression tests for authoritative programme registry synchronisation."""
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from harness import programme_control as PC  # noqa: E402
from harness import programme_sync as SYNC  # noqa: E402

TASKS = os.path.join(ROOT, "programme", "TASKS.json")
BLOCKERS = os.path.join(ROOT, "programme", "tracking", "blockers-register.json")
CONTROL_DIR = os.path.join(ROOT, "programme", "control-state")
SYNCED_CONTROL = os.path.join(CONTROL_DIR, "programme-control.json")


def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class ProgrammeSyncTests(unittest.TestCase):
    def setUp(self):
        # The live programme evolves. Keep the fixture's expected ID sets and
        # counts bound to the input registry, not the Stage 38 historical total.
        with open(TASKS, encoding="utf-8") as f:
            tasks = json.load(f)["tasks"]
        self.expected_completed = {t["task_id"] for t in tasks if t["status"] == "completed"}
        self.expected_queued = {t["task_id"] for t in tasks if t["status"] == "queued"}
        self.assertEqual(len(tasks), len(self.expected_completed) + len(self.expected_queued))
        self.assertTrue(self.expected_completed)
        self.assertGreaterEqual(len(self.expected_queued), 10)
        self.completed_count = len(self.expected_completed)
        self.queued_count = len(self.expected_queued)
        self.total_count = len(tasks)

    def _state_copy(self, td):
        """Build a fresh baseline control state with the registry-declared completed records.

        Uses the existing ProgrammeControlStore API so tests do not depend on whether the
        checked-in control state has already been synchronised.
        """
        control = os.path.join(td, "control")
        os.makedirs(control)
        source = _load_json(SYNCED_CONTROL)
        completed = [rec for rec in source["tasks"].values()
                     if rec.get("body", {}).get("status") == "completed"]
        self.assertEqual({r["body"]["task_id"] for r in completed}, self.expected_completed)
        store = PC.ProgrammeControlStore(control)
        remaining = {rec["body"]["task_id"]: rec for rec in completed}
        seeded = set()
        # Test fixture only: reproduce queued->lease->completion transitions
        # using the stored historical receipt fields, not forged registration.
        while remaining:
            ready = [tid for tid, rec in remaining.items()
                     if set(rec["body"].get("dependencies", [])) <= seeded]
            self.assertTrue(ready, "historical fixture dependencies must be complete")
            for tid in sorted(ready):
                rec = remaining.pop(tid)
                body = copy.deepcopy(rec["body"])
                completion = body.pop("completion")
                body.pop("completion_evidence", None)
                body["status"] = "queued"
                at = completion["at"]
                session = completion["by"]
                store.register_task(body, session=session, now=at-2,
                                    idempotency_key=rec.get("idempotency_key"))
                lease = store.acquire_lease(tid, session=session, now=at-1)["lease"]
                store.complete_task(tid, session=session, now=at, lease_id=lease["lease_id"],
                                    evidence_digest=completion["evidence_digest"],
                                    result_summary=completion["result_summary"])
                seeded.add(tid)
        self.assertEqual(len(store.list_tasks()["tasks"]), self.completed_count)
        self.assertEqual(len(store.list_blockers()["blockers"]), 0)
        return control

    def _apply(self, control, **kwargs):
        receipt = os.path.join(control, "receipt-%s.json" % kwargs.get("tag", "r"))
        return SYNC.apply_sync(control, kwargs.get("tasks", TASKS), kwargs.get("blockers", BLOCKERS),
                               receipt_path=receipt, dry_run=kwargs.get("dry_run", False),
                               fail_after=kwargs.get("fail_after"), store=kwargs.get("store"))

    def test_dry_run_plans_missing_tasks_and_blocks_without_writing(self):
        with tempfile.TemporaryDirectory() as td:
            control = self._state_copy(td)
            state = os.path.join(control, "programme-control.json")
            journal = os.path.join(control, "programme-events.jsonl")
            before = (_sha(state), _sha(journal))
            r = self._apply(control, dry_run=True)
            self.assertTrue(r["dry_run"])
            self.assertFalse(r["applied"])
            self.assertIsNone(r["error"])
            self.assertEqual(r["plan"]["missing_task_count"], self.queued_count)
            self.assertEqual(len(r["plan"]["preserved_completed"]), self.completed_count)
            self.assertEqual(len(r["plan"]["blockers_missing"]), 6)
            self.assertEqual((_sha(state), _sha(journal)), before)
            self.assertEqual(r["before"]["control_task_count"], self.completed_count)

    def test_apply_registers_all_preserves_completion_and_journal(self):
        with tempfile.TemporaryDirectory() as td:
            control = self._state_copy(td)
            tasks_doc = _load_json(TASKS)
            r = self._apply(control)
            self.assertIsNone(r["error"])
            self.assertTrue(r["applied"])
            self.assertEqual(len(r["registered_tasks"]), self.queued_count)
            self.assertEqual(r["registered_blockers"], ["BLK-001", "BLK-002", "BLK-003", "BLK-004", "BLK-005", "BLK-006"])
            self.assertEqual(r["after"]["control_task_count"], self.total_count)
            self.assertEqual(r["after"]["status_counts"], {"completed": self.completed_count, "queued": self.queued_count})
            self.assertEqual(r["after"]["control_blocker_count"], 6)
            self.assertTrue(r["after"]["journal_all_digests_valid"])
            self.assertTrue(r["verified"]["completed_evidence_preserved"])
            self.assertTrue(r["verified"]["journal_valid"])
            self.assertEqual(r["verified"]["expected_registry_total"], self.total_count)
            self.assertTrue(r["receipt_digest"].startswith("sha256:"))
            store = PC.ProgrammeControlStore(control)
            listed = store.list_tasks()
            self.assertEqual(listed["revision"], r["before"]["control_revision"] + self.queued_count + 6)
            self.assertEqual(len(listed["tasks"]), self.total_count)
            self.assertEqual({t["task_id"] for t in listed["tasks"] if t["status"] == "completed"}, self.expected_completed)
            self.assertEqual({t["task_id"] for t in listed["tasks"] if t["status"] == "queued"}, self.expected_queued)
            completed = {t["task_id"] for t in tasks_doc["tasks"] if t["status"] == "completed"}
            for tid in completed:
                rec = store.get_task(tid)
                expected = next(t for t in tasks_doc["tasks"] if t["task_id"] == tid)["completion_evidence"]
                self.assertEqual(rec["status"], "completed")
                self.assertEqual(rec["body"]["completion"]["evidence_digest"], expected["evidence_digest"])
            self.assertEqual(len(store.journal()), listed["revision"])
            self.assertTrue(all(e["verified"] for e in store.journal()))

    def test_second_run_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            control = self._state_copy(td)
            r1 = self._apply(control, tag="first")
            state = os.path.join(control, "programme-control.json")
            journal = os.path.join(control, "programme-events.jsonl")
            before = (_sha(state), _sha(journal))
            r2 = self._apply(control, tag="second")
            self.assertEqual(r2["registered_tasks"], [])
            self.assertEqual(r2["registered_blockers"], [])
            self.assertEqual(r2["plan"]["missing_task_count"], 0)
            self.assertEqual(r2["after"]["control_revision"], r1["after"]["control_revision"])
            self.assertEqual((_sha(state), _sha(journal)), before)

    def test_conflicting_existing_record_blocks_application(self):
        with tempfile.TemporaryDirectory() as td:
            control = self._state_copy(td)
            tasks_doc = _load_json(TASKS)
            completed = next(t for t in tasks_doc["tasks"] if t["status"] == "completed")
            completed["title"] = completed["title"] + " (conflicting edit)"
            tasks_path = os.path.join(td, "TASKS-conflict.json")
            with open(tasks_path, "w", encoding="utf-8") as f:
                json.dump(tasks_doc, f)
            state = os.path.join(control, "programme-control.json")
            before = _sha(state)
            r = self._apply(control, tasks=tasks_path)
            self.assertFalse(r["applied"])
            self.assertIn("conflicts", r["error"])
            self.assertEqual(r["plan"]["conflicts"][0]["task_id"], completed["task_id"])
            self.assertEqual(_sha(state), before)

    def test_duplicate_unknown_dependency_and_cycle_detection(self):
        tasks_doc = _load_json(TASKS)
        # duplicate id
        dup = copy.deepcopy(tasks_doc)
        dup["tasks"].append(copy.deepcopy(dup["tasks"][0]))
        a = SYNC.analyse_tasks(dup)
        self.assertFalse(a["ok"])
        self.assertTrue(any("duplicate task ids" in e for e in a["errors"]))
        # unknown dependency
        unknown = copy.deepcopy(tasks_doc)
        unknown["tasks"][0].setdefault("dependencies", []).append("TASK-DOES-NOT-EXIST")
        a2 = SYNC.analyse_tasks(unknown)
        self.assertFalse(a2["ok"])
        self.assertEqual(a2["unknown_dependencies"][0]["dependency"], "TASK-DOES-NOT-EXIST")
        # cycle
        cyc = copy.deepcopy(tasks_doc)
        x, y = cyc["tasks"][1], cyc["tasks"][2]
        xid, yid = x["task_id"], y["task_id"]
        x["dependencies"] = [yid]
        y["dependencies"] = [xid]
        a3 = SYNC.analyse_tasks(cyc)
        self.assertFalse(a3["ok"])
        self.assertTrue(a3["cycles"])

    def test_queued_and_completed_state_semantics(self):
        tasks_doc = _load_json(TASKS)
        # queued cannot carry completion evidence
        bad = copy.deepcopy(tasks_doc)
        q = next(t for t in bad["tasks"] if t["status"] == "queued")
        q["completion_evidence"] = {"completed_at": "x", "evidence_digest": "sha256:" + "0" * 64}
        self.assertFalse(SYNC.analyse_tasks(bad)["ok"])
        # completed cannot lose evidence
        bad2 = copy.deepcopy(tasks_doc)
        c = next(t for t in bad2["tasks"] if t["status"] == "completed")
        c.pop("completion_evidence")
        self.assertFalse(SYNC.analyse_tasks(bad2)["ok"])
        # compare existing: a completed control record cannot be reopened by registry edit
        existing_body = {"task_id": "T", "title": "t", "project": "Aetherius_One", "priority": "P1",
                         "acceptance_criteria": ["a"], "evidence_required": ["sha256:x"],
                         "execution_environment": "github-actions-linux-x64", "source_refs": ["r"],
                         "dependencies": [], "status": "completed",
                         "completion": {"by": "s", "at": 1, "evidence_digest": "sha256:" + "1" * 64, "result_summary": ""}}
        reg_reopen = dict(existing_body, status="queued")
        reg_reopen.pop("completion")
        diffs = SYNC._compare_existing(existing_body, reg_reopen)
        self.assertTrue(diffs)

    def test_blocker_sync_mapping_and_idempotence(self):
        with tempfile.TemporaryDirectory() as td:
            control = self._state_copy(td)
            self._apply(control, tag="b1")
            store = PC.ProgrammeControlStore(control)
            blockers = store.list_blockers()["blockers"]
            self.assertEqual(len(blockers), 6)
            by_id = {b["blocker_id"]: b for b in blockers}
            self.assertEqual(by_id["BLK-001"]["category"], "missing_verification")
            self.assertEqual(by_id["BLK-002"]["selected_strategy"], "elaborate_criteria")
            self.assertEqual(by_id["BLK-003"]["category"], "architectural_conflict")
            self.assertEqual(by_id["BLK-004"]["selected_strategy"], "route_execution_environment")
            self.assertEqual(by_id["BLK-006"]["status"], "open")
            self.assertEqual(by_id["BLK-003"]["status"], "in_progress")
            # full stored body has source fields preserved and valid required schema
            raw = _load_json(os.path.join(control, "programme-control.json"))
            for bid in by_id:
                body = raw["blockers"][bid]["body"]
                for key in ("blocker_id", "title", "category", "affected_projects", "severity", "root_cause",
                            "resolution_strategies", "selected_strategy", "resource_requirements",
                            "authorisation_status", "closure_criteria", "source_id"):
                    self.assertIn(key, body)
                self.assertTrue(body["affected_projects"])
            revision = store.list_tasks()["revision"]
            r2 = self._apply(control, tag="b2")
            self.assertEqual(r2["registered_blockers"], [])
            self.assertEqual(r2["after"]["control_revision"], revision)
            self.assertEqual(len(store.list_blockers()["blockers"]), 6)

    def test_partial_failure_is_resumable_and_journal_stays_valid(self):
        with tempfile.TemporaryDirectory() as td:
            control = self._state_copy(td)
            r1 = self._apply(control, fail_after=10, tag="partial")
            self.assertFalse(r1["applied"])
            self.assertIn("injected partial failure", r1["error"])
            self.assertEqual(len(r1["registered_tasks"]), 10)
            store = PC.ProgrammeControlStore(control)
            self.assertEqual(len(store.list_tasks()["tasks"]), self.completed_count + 10)
            self.assertEqual(store.list_tasks()["revision"], r1["before"]["control_revision"] + 10)
            self.assertEqual(r1["after"]["control_task_count"], self.completed_count + 10)
            self.assertEqual(r1["after"]["control_revision"], r1["before"]["control_revision"] + 10)
            self.assertTrue(all(e["verified"] for e in store.journal()))
            self.assertEqual(len(store.list_blockers()["blockers"]), 0)
            # Restart with the same operation resumes remaining registrations idempotently.
            r2 = self._apply(control, tag="resume")
            self.assertTrue(r2["applied"])
            self.assertEqual(len(r2["registered_tasks"]), self.queued_count - 10)
            self.assertEqual(r2["after"]["control_task_count"], self.total_count)
            self.assertEqual(len(r2["registered_blockers"]), 6)
            self.assertTrue(r2["verified"]["journal_valid"])
            self.assertTrue(r2["verified"]["completed_evidence_preserved"])

    def test_concurrent_apply_threads_are_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            control = self._state_copy(td)
            results = {}
            errors = []

            def worker(name):
                try:
                    results[name] = self._apply(control, tag=name)
                except BaseException as exc:  # noqa: BLE001
                    errors.append(repr(exc))

            threads = [threading.Thread(target=worker, args=("t%d" % i,)) for i in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=60)
            self.assertEqual(errors, [])
            for r in results.values():
                self.assertIsNone(r["error"])
            store = PC.ProgrammeControlStore(control)
            self.assertEqual(len(store.list_tasks()["tasks"]), self.total_count)
            self.assertEqual(len(store.list_blockers()["blockers"]), 6)
            self.assertTrue(all(e["verified"] for e in store.journal()))
            combined = sorted(results["t0"]["registered_tasks"] + results["t1"]["registered_tasks"])
            self.assertEqual(len(combined), self.queued_count)
            self.assertEqual(set(combined), self.expected_queued)


if __name__ == "__main__":
    unittest.main()
