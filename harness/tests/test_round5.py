"""Round 5 tests: PCE v0.1 end-to-end demonstration + targeted A1/A2/A3 regressions."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import approvals, pagination, project_engine
from harness.demo_project import make_demo_project, FIXES
from harness.project_engine import CompletionEngine, snapshot_digest
from harness.policy import PolicyPathError
from harness.tasks import TaskBoard, VerificationError, EvidenceError


class TestProjectCompletionEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.src = make_demo_project(os.path.join(self.root, "original"))
        self.work = os.path.join(self.root, "work")

    def test_demo_fails_before_passes_after_and_original_unchanged(self):
        before_digest, before_files = snapshot_digest(self.src)
        eng = CompletionEngine(self.src, self.work, fixes=FIXES)
        state = eng.run("demo-inventory")
        # genuine failing test before, passing after
        self.assertFalse(state["tests_before"]["ok"]); self.assertGreater(state["tests_before"]["failed"] + state["tests_before"]["errors"], 0)
        self.assertTrue(state["tests_after"]["ok"]); self.assertEqual(state["tests_after"]["failed"], 0)
        # reviewer PASS from artefacts, task verified in harness
        self.assertTrue(state["verdict"]["PASS"])
        self.assertEqual(state["completion_error"] if "completion_error" in state else None, None)
        b = TaskBoard(eng.state_root)
        self.assertEqual(b.get(state["task_id"])["status"], "verified")
        # original project unchanged (source digest identical), change only in staging copy
        after_digest, _ = snapshot_digest(self.src)
        self.assertEqual(before_digest, after_digest)
        self.assertEqual(before_files, snapshot_digest(self.src)[1])
        self.assertNotEqual(state["source_files"], snapshot_digest(eng.staging)[1])
        # evidence, patch and handover produced
        self.assertGreater(state["patch_bytes"], 0)
        self.assertIn('+    ITEMS.append({"name": name, "price": price, "qty": qty})', open(state["patch_path"]).read())
        self.assertTrue(os.path.isfile(state["handover_path"]))
        # review bound to the REAL project source snapshot digest (not generated evidence hash)
        self.assertTrue(state["source_digest"].startswith("sha256:"))
        v = b.get(state["task_id"])["verification"]
        self.assertEqual(v["source_revision"], state["reviewed_revision"])
        self.assertTrue(state["reviewed_revision"].startswith("staging:sha256:"))
        self.assertNotEqual(state["source_digest"], "sha256:" + __import__("hashlib").sha256(open(state["evidence_after"], "rb").read()).hexdigest())

    def test_checkpoint_and_resume(self):
        eng = CompletionEngine(self.src, self.work, fixes=FIXES)
        partial = eng.run("demo-inventory", stop_after="applied")
        self.assertEqual(partial.get("stopped_at"), "applied")
        self.assertTrue(os.path.isfile(eng.cp_path))
        eng2 = CompletionEngine(self.src, self.work, fixes=FIXES)
        final = eng2.run("demo-inventory", resume=True)
        self.assertTrue(final["tests_after"]["ok"])
        self.assertTrue(final["verdict"]["PASS"])
        self.assertEqual(final["task_id"], partial["checkpoint"]["task_id"])  # same task recovered, not duplicated
        self.assertEqual(len(TaskBoard(eng.state_root).list()), 1)

    def test_unauthorised_destination_rejected(self):
        eng = CompletionEngine(self.src, self.work, fixes=FIXES)
        eng.run("demo-inventory")
        for bad in ("../escape.py", "/etc/passwd", os.path.join(self.src, "inventory.py")):
            with self.assertRaises(PolicyPathError):
                eng._staging_path(bad)

    def test_no_fix_available_is_reported_incomplete_not_faked(self):
        eng = CompletionEngine(self.src, self.work, fixes={})
        state = eng.run("demo-inventory")
        self.assertFalse(state["tests_after"]["ok"])
        self.assertFalse(state["verdict"]["PASS"])
        self.assertIn("completion_error", state)
        self.assertNotEqual(TaskBoard(eng.state_root).get(state["task_id"])["status"], "verified")


class TestA1Round5(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = self.tmp.name
        self.board = TaskBoard(self.root)

    def _task(self, evidence_paths, acceptance=("c",), rev="sha256:" + "a" * 64):
        t = self.board.create("x", acceptance=list(acceptance))
        self.board.start(t["id"]); self.board.submit_evidence(t["id"], evidence_paths)
        self.board.verify(t["id"], "reviewer", evidence_paths, source_revision=rev)
        return t["id"]

    def test_nested_evidence_completes(self):
        os.makedirs(os.path.join(self.root, "nested", "dir"), exist_ok=True)
        p = os.path.join(self.root, "nested", "dir", "out.txt"); open(p, "w").write("ok\n")
        tid = self._task([p])
        self.assertEqual(self.board.complete(tid)["status"], "verified")

    def test_changed_canonical_evidence_not_masked_by_same_named_elsewhere(self):
        p = os.path.join(self.root, "evidence.txt"); open(p, "w").write("orig\n")
        tid = self._task([p])
        # attacker changes the canonical file and plants the original content under another dir/name
        open(p, "w").write("changed\n")
        os.makedirs(os.path.join(self.root, "evidence"), exist_ok=True)
        open(os.path.join(self.root, "evidence", "evidence.txt"), "w").write("orig\n")
        with self.assertRaises(EvidenceError):
            self.board.complete(tid)          # exact canonical file is validated; alternate path never consulted
        self.assertNotEqual(self.board.get(tid)["status"], "verified")
        # restore, complete legitimately, then tamper: access revalidation must reject
        open(p, "w").write("orig\n")
        self.assertEqual(self.board.complete(tid)["status"], "verified")
        open(p, "w").write("tampered\n")
        with self.assertRaises(EvidenceError):
            self.board.get(tid)
        self.assertEqual(self.board.list("verified"), [])   # stale verified task is not listed

    def test_deleted_verified_evidence_not_listed_as_verified(self):
        p = os.path.join(self.root, "e.txt"); open(p, "w").write("x\n")
        tid = self._task([p]); self.board.complete(tid)
        self.assertEqual([t["id"] for t in self.board.list("verified")], [tid])
        os.remove(p)
        self.assertEqual(self.board.list("verified"), [])   # no stale verified tasks reported

    def test_import_strips_untrusted_verification_for_all_statuses(self):
        p = os.path.join(self.root, "e.txt"); open(p, "w").write("x\n")
        tid = self._task([p])
        # export an awaiting_evidence task that still carries verified_by/verification (tampered export)
        export = os.path.join(self.root, "s.json")
        self.board.export_state(export)
        import json
        d = json.load(open(export)); d["tasks"][tid]["status"] = "awaiting_evidence"   # still has verified_by
        json.dump(d, open(export, "w"))
        b2 = TaskBoard(os.path.join(self.root, "other")); b2.import_state(export)
        open(os.path.join(self.root, "other", "e.txt"), "w").write("x\n")
        t = b2.get(tid)
        self.assertIsNone(t["verified_by"]); self.assertNotIn("verification", t)
        with self.assertRaises(VerificationError):
            b2.complete(tid)


class TestA2Round5(unittest.TestCase):
    def test_all_bindings_enforced(self):
        tmp = tempfile.TemporaryDirectory(); root = tmp.name
        a = approvals.Approvals(root)
        r = a.request("genesis", "git_push", task="T1", resource="repo:Pi-Agent", payload_digest="sha256:dead", nonce="n-1")
        a.decide(r["id"], "owner", True)
        self.assertFalse(a.consume(r["id"], "genesis", "git_push", task="T1"))                              # bindings omitted
        self.assertFalse(a.consume(r["id"], "genesis", "git_push", task="T1", resource="repo:Other", payload_digest="sha256:dead", nonce="n-1"))
        self.assertFalse(a.consume(r["id"], "genesis", "git_push", task="T1", resource="repo:Pi-Agent", payload_digest="sha256:WRONG", nonce="n-1"))
        self.assertFalse(a.consume(r["id"], "genesis", "git_push", task="T1", resource="repo:Pi-Agent", payload_digest="sha256:dead", nonce="bad"))
        self.assertTrue(a.consume(r["id"], "genesis", "git_push", task="T1", resource="repo:Pi-Agent", payload_digest="sha256:dead", nonce="n-1"))
        self.assertFalse(a.consume(r["id"], "genesis", "git_push", task="T1", resource="repo:Pi-Agent", payload_digest="sha256:dead", nonce="n-1"))


class TestA3Round5(unittest.TestCase):
    def test_crash_mid_page_keeps_rest_of_queue_and_continues_after_reconcile(self):
        tmp = tempfile.TemporaryDirectory(); root = tmp.name
        sp = os.path.join(root, "pg.json")
        pages = {None: {"items": [{"id": "1"}, {"id": "2"}, {"id": "3"}], "next": "P2"},
                 "P2": {"items": [{"id": "4"}], "next": None}}
        processed = []
        class Crash(BaseException): pass
        def on_item(it):
            processed.append(it["id"])
            if it["id"] == "2": raise SystemExit(7)      # process dies after side effect on item 2
        p = pagination.Paginator(sp)
        try: p.run(lambda c: pages[c], on_item=on_item)
        except SystemExit: pass
        self.assertEqual(processed, ["1", "2"])
        # disk state retains the FULL remaining queue (item 3) + successor cursor
        import json
        st = json.load(open(sp))
        self.assertEqual([i["id"] for i in st["pending"]], ["2", "3"])
        self.assertEqual(st["cursor"], "P2")
        p2 = pagination.Paginator(sp)
        s = p2.run(lambda c: pages[c], on_item=processed.append)   # reconciliation required first
        self.assertEqual(s["stopped_on"], "uncertain"); self.assertEqual(s["uncertain_count"], 1)
        self.assertEqual(p2.resolve_uncertain("2", succeeded=True), "processed")
        s2 = p2.run(lambda c: pages[c], on_item=lambda it: processed.append(it["id"]))  # continue queue then page P2
        self.assertEqual(processed, ["1", "2", "3", "4"])
        self.assertEqual([i["id"] for i in p2.items], ["1", "2", "3", "4"])
        self.assertTrue(s2["done"])

    def test_callback_exception_after_side_effect_is_uncertain_not_retried(self):
        tmp = tempfile.TemporaryDirectory(); root = tmp.name
        sp = os.path.join(root, "pg.json")
        pages = {None: {"items": [{"id": "1"}, {"id": "2"}], "next": None}}
        calls = []
        def on_item(it):
            calls.append(it["id"])
            if it["id"] == "2": raise RuntimeError("downstream side effect then error")
        p = pagination.Paginator(sp)
        s = p.run(lambda c: pages[c], on_item=on_item)
        self.assertEqual(calls, ["1", "2"]); self.assertEqual(s["stopped_on"], "uncertain")
        p2 = pagination.Paginator(sp)
        s2 = p2.run(lambda c: pages[c], on_item=lambda it: calls.append(it["id"]))
        self.assertEqual(calls, ["1", "2"])          # NOT retried automatically (side effect may have happened)
        self.assertEqual(s2["uncertain_count"], 1)
        p2.resolve_uncertain("2", succeeded=True)
        s3 = p2.run(lambda c: pages[c]); self.assertTrue(s3["done"]); self.assertEqual([i["id"] for i in p2.items], ["1", "2"])
