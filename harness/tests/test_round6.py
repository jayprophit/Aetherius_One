"""Round 6 regression tests: PCE trustworthiness (test integrity, staging binding, idempotent resume,
trust-mode gate), second synthetic project, conservative interruption, stale paginator instances."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import pagination, project_engine
from harness.demo_project import make_demo_project, make_expenses_project, FIXES, FIXES_EXPENSES
from harness.project_engine import CompletionEngine
from harness.tasks import TaskBoard, TaskError

# a malicious/nonsense 'fix' that only disables the acceptance tests
TEST_REMOVING_FIX = {
    "fix-load": {"depends_on": [], "changes": [
        {"file": "tests/test_inventory.py", "find": "    def test_add_quantity(self):", "replace": "    def _disabled_test_add_quantity(self):"},
        {"file": "tests/test_inventory.py", "find": "    def test_total_value(self):", "replace": "    def _disabled_test_total_value(self):"},
    ]}
}


class TestPCEv02(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name

    def test_removed_or_disabled_acceptance_tests_rejected(self):
        src = make_demo_project(os.path.join(self.root, "orig"))
        eng = CompletionEngine(src, os.path.join(self.root, "w"), fixes=TEST_REMOVING_FIX)
        st = eng.run("demo")
        self.assertFalse(st["verdict"]["PASS"])
        self.assertFalse(st["verdict"]["checks"]["tests_executed_nonzero"])   # zero tests is never a pass
        self.assertFalse(st["verdict"]["checks"]["tests_preserved"])
        self.assertIn("FAIL", st["completion_error"])
        self.assertNotEqual(TaskBoard(eng.state_root).get(st["task_id"])["status"], "verified")

    def test_test_file_tampering_detected_even_if_tests_still_pass(self):
        src = make_demo_project(os.path.join(self.root, "orig"))
        weaken = {"fix-load": {"depends_on": [], "changes": [
            {"file": "inventory.py", "find": '"qty": 1})   # BUG: ignores qty', "replace": '"qty": qty})'},
            {"file": "tests/test_inventory.py", "find": "self.assertEqual(inventory.total_value(), 6)", "replace": "self.assertTrue(True)"},
        ]}}
        eng = CompletionEngine(src, os.path.join(self.root, "w"), fixes=weaken)
        st = eng.run("demo")
        self.assertTrue(st["tests_after"]["ok"])
        self.assertFalse(st["verdict"]["checks"]["tests_preserved"])          # weakened acceptance test rejected
        self.assertFalse(st["verdict"]["PASS"])

    def test_staging_changed_after_review_invalidates_completion(self):
        src = make_demo_project(os.path.join(self.root, "orig")); work = os.path.join(self.root, "w")
        eng = CompletionEngine(src, work, fixes=FIXES)
        st = eng.run("demo")
        b = TaskBoard(eng.state_root); tid = st["task_id"]
        self.assertEqual(b.get(tid)["status"], "verified")
        # someone edits the staging source after review/verification
        open(os.path.join(eng.staging, "inventory.py"), "a").write("\n# sneaky post-review edit\n")
        st2 = CompletionEngine(src, work, fixes=FIXES).run("demo", resume=True)
        self.assertTrue(st2.get("staging_changed_after_review"))
        self.assertIn("changed after review", st2["completion_error"])
        self.assertNotEqual(TaskBoard(eng.state_root).get(tid)["status"], "verified")   # reopened, not stale-verified

    def test_idempotent_resume_of_completed_project(self):
        src = make_demo_project(os.path.join(self.root, "orig")); work = os.path.join(self.root, "w")
        eng = CompletionEngine(src, work, fixes=FIXES)
        first = eng.run("demo")
        b = TaskBoard(eng.state_root); tid = first["task_id"]
        ev_before = [e["sha256"] for e in b.get(tid)["evidence"]]; events_before = b.get(tid)["events"]
        second = CompletionEngine(src, work, fixes=FIXES).run("demo", resume=True)
        self.assertTrue(second.get("idempotent_resume"))
        self.assertIsNone(second.get("completion_error"))
        t = TaskBoard(eng.state_root).get(tid)
        self.assertEqual(t["status"], "verified")
        self.assertEqual([e["sha256"] for e in t["evidence"]], ev_before)   # no duplicate evidence submitted
        self.assertEqual(t["events"], events_before)                         # no extra transitions

    def test_second_synthetic_project_with_dependent_tasks(self):
        src = make_expenses_project(os.path.join(self.root, "orig2"))
        eng = CompletionEngine(src, os.path.join(self.root, "w2"), fixes=FIXES_EXPENSES)
        st = eng.run("expenses")
        self.assertEqual([s["key"] for s in st["plan"]], ["exp-1", "exp-2"])   # dependency order
        self.assertFalse(st["tests_before"]["ok"]); self.assertTrue(st["tests_after"]["ok"])
        self.assertTrue(st["verdict"]["PASS"]); self.assertIsNone(st["completion_error"])
        self.assertEqual(TaskBoard(eng.state_root).get(st["task_id"])["status"], "verified")
        patch = open(st["patch_path"]).read()
        self.assertIn('"qty": qty', patch); self.assertIn('sum(e["amount"]', patch)
        self.assertEqual(st["tests_after"]["total"], 2)

    def test_untrusted_trust_mode_refuses_execution(self):
        src = make_demo_project(os.path.join(self.root, "orig"))
        eng = CompletionEngine(src, os.path.join(self.root, "w"), fixes=FIXES, trust_mode="untrusted-import")
        st = eng.run("demo")
        self.assertIn("isolated worker", st.get("blocker", ""))
        self.assertFalse(st["verdict"]["PASS"])
        self.assertNotIn("tests_after", st)          # imported code was never executed

    def test_incompatible_checkpoint_rejected_safely(self):
        src = make_demo_project(os.path.join(self.root, "orig")); work = os.path.join(self.root, "w")
        import json
        os.makedirs(work, exist_ok=True)
        json.dump({"engine": "pce-0.1", "stage": "applied", "name": "demo", "source_digest": "sha256:" + "z" * 64}, open(os.path.join(work, "checkpoint.json"), "w"))
        eng = CompletionEngine(src, work, fixes=FIXES)
        st = eng.run("demo", resume=True)     # incompatible version + wrong digest → treated as fresh, not trusted
        self.assertTrue(st["tests_after"]["ok"]); self.assertTrue(st["verdict"]["PASS"])


class TestPaginationRound6(unittest.TestCase):
    def test_keyboardinterrupt_after_side_effect_is_conservative(self):
        tmp = tempfile.TemporaryDirectory(); root = tmp.name; sp = os.path.join(root, "pg.json")
        pages = {None: {"items": [{"id": "1"}, {"id": "2"}], "next": None}}
        calls = []
        def on_item(it):
            calls.append(it["id"])
            if it["id"] == "2": raise KeyboardInterrupt("user stop after the side effect")
        s = pagination.Paginator(sp).run(lambda c: pages[c], on_item=on_item)
        self.assertEqual(calls, ["1", "2"]); self.assertEqual(s["stopped_on"], "uncertain")
        p2 = pagination.Paginator(sp)
        s2 = p2.run(lambda c: pages[c], on_item=lambda it: calls.append(it["id"]))
        self.assertEqual(calls, ["1", "2"])            # NOT replayed automatically
        self.assertEqual(s2["uncertain_count"], 1)

    def test_stale_second_paginator_instance_cannot_reprocess(self):
        tmp = tempfile.TemporaryDirectory(); root = tmp.name; sp = os.path.join(root, "pg.json")
        pages = {None: {"items": [{"id": "1"}, {"id": "2"}], "next": None}}
        stale = pagination.Paginator(sp)               # instantiated BEFORE any work
        seen = []
        pagination.Paginator(sp).run(lambda c: pages[c], on_item=lambda it: seen.append(it["id"]))
        self.assertEqual(seen, ["1", "2"])
        s = stale.run(lambda c: pages[c], on_item=lambda it: seen.append(it["id"]))   # reloads under lock -> already done
        self.assertEqual(seen, ["1", "2"]); self.assertTrue(s["done"])

    def test_concurrent_worker_lock_blocks_second(self):
        tmp = tempfile.TemporaryDirectory(); root = tmp.name; sp = os.path.join(root, "pg.json")
        os.mkdir(sp + ".lock")                        # simulate another worker holding the lease
        with self.assertRaises(pagination.PaginationError):
            pagination.Paginator(sp).run(lambda c: {"items": [], "next": None})
