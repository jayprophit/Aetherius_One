"""Local bounded delegation authority/state regressions; all transports are fixtures."""
import concurrent.futures
import json
import tempfile
import threading
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from harness import delegation as dg, production_worker as pw, worker_results as wr
from harness.tests.test_stage65_delegation import base_task, child_task, response


class DelegationAuthorityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Path(self.tmp.name) / "store"
        self.rt = dg.DelegationRuntime(self.store)
        self.parent = base_task()
        self.children = [
            child_task("DEC-1", "W-SUB-1", "model", ["src/a.py"]),
            child_task("DEC-2", "W-SUB-2", "tests", ["tests/test_a.py"]),
        ]
        self.pid = self.parent["task_id"]

    def test_child_cannot_widen_repository_revision_permissions_or_path(self):
        for changes in (
            {"repository": "other/project"},
            {"base_commit": "a" * 40},
            {"tool_permissions": ["inference_only", "apply_patch"]},
            {"resource_budget": {"max_tokens": 200, "max_attempts": 2}},
            {"authorised_paths": ["src/./a.py"]},
            {"authorised_paths": ["src//a.py"]},
        ):
            with self.subTest(changes=changes):
                child = dict(self.children[0], **changes)
                with self.assertRaises(dg.DelegationError):
                    self.rt.plan(self.parent, [child])
        parent = dict(self.parent)
        parent.pop("authorised_paths")
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(parent, self.children)
        parent = dict(self.parent, resource_budget={"max_tokens": 600, "max_attempts": 1, "timeout_seconds": 10})
        with self.assertRaises(dg.DelegationError):
            self.rt.plan(parent, self.children)

    def test_immutable_plan_replay_does_not_replace_child_assignments(self):
        self.rt.delegate(self.parent, self.children)
        replay = self.rt.delegate(self.parent, self.children)
        self.assertEqual(replay["children"], self.rt.load(self.pid)["children"])
        changed = [dict(self.children[0], instruction="different work"), self.children[1]]
        with self.assertRaises(dg.DelegationError):
            self.rt.delegate(self.parent, changed)
        altered = self.rt.plan(self.parent, changed)
        with self.assertRaises(dg.DelegationError):
            self.rt.save_plan(altered, parent_task=self.parent)
        self.assertEqual(self.rt.load(self.pid)["children"], replay["children"])

    def test_parent_input_and_rejected_result_bound_before_integration(self):
        self.rt.delegate(self.parent, self.children)
        self.rt.run_child(self.pid, "DEC-1", lambda p, t: response("fixture one"))
        self.rt.run_child(self.pid, "DEC-2", lambda p, t: response("fixture two"))
        for changes in ({"worker_id": "WRONG-WORKER"}, {"base_commit": "a" * 40},
                        {"instruction": "different parent authority"}, {"batch_id": "wrong-batch"}):
            with self.subTest(changes=changes), self.assertRaises(dg.DelegationError):
                self.rt.integrate(dict(self.parent, **changes), self.pid)
        self.assertFalse((self.store / "records" / (self.pid + ".json")).exists())
        ok = self.rt.integrate(self.parent, self.pid)
        self.assertTrue(ok["summary"]["published"])
        again = self.rt.integrate(self.parent, self.pid)
        self.assertEqual(ok["summary"]["output_digest"], again["summary"]["output_digest"])

        failed_parent = dict(self.parent, task_id="P-FAIL")
        failed_child = dict(self.children[0], task_id="DEC-FAIL")
        self.rt.delegate(failed_parent, [failed_child])
        rejected = self.rt.run_child("P-FAIL", "DEC-FAIL", lambda p,t: {"http_status":500,"error":"synthetic"})
        self.assertFalse(rejected["published"])
        with self.assertRaises(dg.DelegationError):
            self.rt.integrate(failed_parent, "P-FAIL")

    def test_concurrent_distinct_children_keep_both_results(self):
        self.rt.delegate(self.parent, self.children)
        barrier = threading.Barrier(2, timeout=5)
        def run(cid):
            runtime = dg.DelegationRuntime(self.store)
            return runtime.run_child(self.pid, cid, lambda p,t: (barrier.wait(), response("fixture "+cid))[1])
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(run, ["DEC-1", "DEC-2"]))
        self.assertTrue(all(x["published"] for x in results))
        stored = self.rt.load(self.pid)
        self.assertEqual(set(stored["child_output_digests"]), {"DEC-1", "DEC-2"})
        self.assertTrue(self.rt.integrate(self.parent,self.pid)["summary"]["published"])

    def test_duplicate_inflight_is_not_dispatched_and_replay_uses_durable_result(self):
        self.rt.delegate(self.parent, self.children[:1])
        started=threading.Event()
        release=threading.Event()
        calls=[]
        def transport(p,t):
            calls.append(t["task_id"]);started.set()
            if not release.wait(5):
                raise RuntimeError("fixture timeout")
            return response("first result")
        other=dg.DelegationRuntime(self.store)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            running=pool.submit(self.rt.run_child,self.pid,"DEC-1",transport)
            try:
                self.assertTrue(started.wait(3))
                with self.assertRaises(dg.DelegationError):
                    other.run_child(self.pid,"DEC-1",lambda p,t: calls.append("duplicate") or response("duplicate"))
            finally:
                release.set()
            first=running.result(timeout=5)
        replay=other.run_child(self.pid,"DEC-1",lambda p,t: calls.append("replayed") or response("replayed"))
        self.assertEqual(replay["output_digest"],first["output_digest"])
        self.assertEqual(calls,["DEC-1"])

    def test_invalid_child_receipt_does_not_become_parent_evidence(self):
        self.rt.delegate(self.parent,self.children[:1])
        # The same task ID and nominal parent do not prove the request authority.
        child = dict(self.children[0], parent_task_id=self.pid, lead_id=self.parent["lead_id"],
                     instruction="wrong assignment")
        stored = pw.execute_worker_task(self.store, child, lambda p,t: response("different request"))
        self.assertTrue(stored["published"])
        calls=[]
        with self.assertRaises(dg.DelegationError):
            self.rt.run_child(self.pid,"DEC-1",lambda p,t: calls.append(1) or response("retry"))
        self.assertFalse(calls)
        with self.assertRaises(dg.DelegationError):
            self.rt.integrate(self.parent,self.pid)

    def test_legacy_and_malformed_state_refuse_without_overwriting(self):
        self.rt.delegate(self.parent, self.children[:1])
        path=self.store/"delegations"/(self.pid+".json")
        old=dict(self.rt.load(self.pid),schema="aetherius.delegation/v1")
        path.write_text(json.dumps(old))
        before=path.read_bytes()
        with self.assertRaises(dg.DelegationError):
            self.rt.load(self.pid)
        with self.assertRaises(dg.DelegationError):
            self.rt.delegate(self.parent,self.children[:1])
        self.assertEqual(path.read_bytes(),before)
        with self.assertRaises(dg.DelegationError):
            self.rt.load("../unsafe")

    def test_prepared_plan_requires_exact_parent(self):
        plan = self.rt.plan(self.parent, self.children)
        with self.assertRaises(dg.DelegationError):
            self.rt.save_plan(plan)
        with self.assertRaises(dg.DelegationError):
            self.rt.save_plan(plan, parent_task=dict(self.parent, instruction="different"))
        path = self.rt.save_plan(plan, parent_task=self.parent)
        self.assertTrue(path.is_file())
        self.assertEqual(self.rt.load(self.pid)["parent_input_digest"], pw.input_digest(pw.validate_task(self.parent)))

    def test_result_persisted_before_interruption_reconciles_without_redispatch(self):
        self.rt.delegate(self.parent, self.children[:1])
        calls=[]
        original=self.rt._mutate
        def fail_finish(state, operation):
            if operation.__name__ == "finish":
                raise OSError("simulated interruption after worker persistence")
            return original(state, operation)
        with patch.object(self.rt, "_mutate", side_effect=fail_finish):
            with self.assertRaises(OSError):
                self.rt.run_child(self.pid,"DEC-1",lambda p,t: calls.append("first") or response("persisted fixture"))
        record=self.rt.load(self.pid)
        self.assertIn("DEC-1",record["claims"])
        durable=wr.load_result(self.store,"DEC-1")
        recovered=dg.DelegationRuntime(self.store).run_child(
            self.pid,"DEC-1",lambda p,t: calls.append("unexpected") or response("unexpected"))
        self.assertEqual(calls,["first"])
        self.assertEqual(recovered["output_digest"],durable["output_digest"])
        self.assertFalse(self.rt.load(self.pid)["claims"])

    def test_uncertain_claim_without_result_is_not_blindly_retried(self):
        self.rt.delegate(self.parent,self.children[:1])
        with patch.object(pw,"execute_worker_task",side_effect=OSError("synthetic persistence failure")):
            with self.assertRaises(OSError):
                self.rt.run_child(self.pid,"DEC-1",lambda p,t: response("fixture"))
        self.assertIn("DEC-1",self.rt.load(self.pid)["claims"])
        with self.assertRaises(dg.DelegationError):
            dg.DelegationRuntime(self.store).run_child(self.pid,"DEC-1",
                lambda p,t: self.fail("unreconciled claim must not redispatch"))

    def test_changed_files_cannot_escape_child_authority(self):
        self.rt.delegate(self.parent,self.children[:1])
        child=self.rt.load(self.pid)["children"][0]
        wr.go_task_save(self.store,worker_id=child["worker_id"],task_id=child["task_id"],
            parent_task_id=child["parent_task_id"],batch_id=child["batch_id"],
            repository=child["repository"],base_commit=child["base_commit"],
            input_digest=pw.input_digest(child),raw_response={"fixture":"proposal"},
            structured_deliverable={"changed_files":["other/file.py"]},
            provider=child["provider"],model=child["model"],started_at="fixture",
            completed_at="fixture",validation_status="validated")
        self.rt.run_child(self.pid,"DEC-1",lambda p,t:self.fail("exact durable result already exists"))
        with self.assertRaises(dg.DelegationError):
            self.rt.integrate(self.parent,self.pid)

    def test_distinct_parents_cannot_dispatch_same_global_child_id(self):
        self.rt.delegate(self.parent,self.children[:1])
        other_parent=dict(self.parent,task_id="OTHER-PARENT")
        self.rt.delegate(other_parent,self.children[:1])
        started=threading.Event()
        release=threading.Event()
        calls=[]
        def transport(p,t):
            calls.append(t["parent_task_id"]);started.set()
            if not release.wait(5):
                raise RuntimeError("fixture timeout")
            return response("first")
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(self.rt.run_child,self.pid,"DEC-1",transport)
            try:
                self.assertTrue(started.wait(3))
                with self.assertRaises(dg.DelegationError):
                    dg.DelegationRuntime(self.store).run_child("OTHER-PARENT","DEC-1",
                        lambda p,t: calls.append("conflict") or response("wrong"))
            finally:
                release.set()
            self.assertTrue(future.result(timeout=5)["published"])
        self.assertEqual(calls,[self.pid])

    def test_cross_process_exact_claim_dispatches_only_once(self):
        self.rt.delegate(self.parent,self.children[:1])
        marker=Path(self.tmp.name)/"calls.txt"
        script = r"""
import json,sys,time
from pathlib import Path
from harness.delegation import DelegationRuntime,DelegationError
from harness.tests.test_stage65_delegation import response
def transport(prompt, task):
    with Path(sys.argv[2]).open('a') as out:
        out.write('call\n')
    time.sleep(.15)
    return response('fixture')
try:
    view=DelegationRuntime(sys.argv[1]).run_child(sys.argv[3],'DEC-1',transport)
    print(json.dumps({'published':view['published']}))
except DelegationError:
    print(json.dumps({'held':True}))
"""
        procs=[subprocess.Popen([sys.executable,"-c",script,str(self.store),str(marker),self.pid],
               stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for _ in range(2)]
        try:
            for proc in procs:
                out,err=proc.communicate(timeout=15)
                self.assertEqual(proc.returncode,0,err)
                self.assertTrue(json.loads(out).get("published") or json.loads(out).get("held"))
        finally:
            for proc in procs:
                if proc.poll() is None:proc.kill();proc.wait()
        self.assertEqual(marker.read_text().splitlines(),["call"])
        self.assertTrue(wr.load_result(self.store,"DEC-1")["published"])

    def test_changed_public_receipt_cannot_rewrite_child_evidence(self):
        self.rt.delegate(self.parent,self.children[:1])
        self.rt.run_child(self.pid,"DEC-1",lambda p,t: response("original child"))
        record_path=self.store/"records"/"DEC-1.json"
        record=json.loads(record_path.read_text())
        record["structured_deliverable"]["deliverable"]="altered metadata"
        record_path.write_text(json.dumps(record))
        # Raw response remains unchanged; the delegation must bind the
        # public receipt as well as the raw output digest.
        self.assertEqual(wr.load_result(self.store,"DEC-1")["output_digest"],record["output_digest"])
        with self.assertRaises(dg.DelegationError):
            self.rt.run_child(self.pid,"DEC-1",lambda p,t:self.fail("must not redispatch"))
        with self.assertRaises(dg.DelegationError):
            self.rt.integrate(self.parent,self.pid)

    def test_changed_integrated_parent_receipt_cannot_be_replayed(self):
        self.rt.delegate(self.parent,self.children[:1])
        self.rt.run_child(self.pid,"DEC-1",lambda p,t: response("child"))
        self.rt.integrate(self.parent,self.pid)
        record_path=self.store/"records"/(self.pid+".json")
        record=json.loads(record_path.read_text())
        record["structured_deliverable"]["child_count"]=999
        record_path.write_text(json.dumps(record))
        with self.assertRaises(dg.DelegationError):
            self.rt.integrate(self.parent,self.pid)
