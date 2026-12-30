"""Local verified evidence memory, with actual operator CLI and tamper cases."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from harness import implementation_executor as ie
from harness.memory import MemoryStore
from harness.tests.test_stage64_closed_loop import make_task

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/evidence_memory.py"


def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


class EvidenceMemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)/"work"
        (root/"src").mkdir(parents=True)
        (root/"tests").mkdir()
        (root/"src/app.py").write_text("PRIVATE FIXTURE CONTENT")
        self.store=Path(self.tmp.name)/"evidence"
        self.db=Path(self.tmp.name)/"memory.sqlite"
        self.task="CL-MEMORY"
        ex=ie.ImplementationExecutor(self.store,root,make_task(task_id=self.task))
        ex.execute_tool({"worker_id":"W-1","task_id":self.task,"tool":"read_file","args":{"path":"src/app.py"}})
        self.digest=ex.finish("local finished")["output_digest"]

    def cli(self, verb, digest=None):
        p=subprocess.run([sys.executable,str(CLI),verb,str(self.db),str(self.store),self.task,digest or self.digest],
                         capture_output=True,text=True,timeout=20)
        return p.returncode,json.loads(p.stdout)

    def test_remember_and_recall_exact_evidence_across_processes(self):
        rc,out=self.cli("remember")
        self.assertEqual(rc,0,out)
        memory=out["memory"]
        self.assertEqual(memory["schema"],"aetherius.evidence-bound-execution-memory/v1")
        self.assertEqual(memory["task_id"],self.task)
        self.assertEqual(memory["output_digest"],self.digest)
        self.assertEqual(memory["steps"][0]["tool"],"read_file")
        self.assertFalse(memory["independent_acceptance"])
        self.assertNotIn("PRIVATE FIXTURE CONTENT",json.dumps(memory))
        self.assertNotIn("src/app.py",json.dumps(memory))
        before=self.db.read_bytes()
        rc,again=self.cli("recall")
        self.assertEqual(rc,0,again)
        self.assertEqual(again["memory"],memory)
        self.assertEqual(self.db.read_bytes(),before)

    def test_wrong_trusted_receipt_never_creates_memory(self):
        rc,out=self.cli("remember","sha256:"+"0"*64)
        self.assertNotEqual(rc,0,out);self.assertFalse(out["ok"])
        self.assertFalse(self.db.exists())

    def test_idempotent_write_and_freeform_memory_are_separate(self):
        rc,first=self.cli("remember")
        self.assertEqual(rc,0,first)
        rc,second=self.cli("remember")
        self.assertEqual(rc,0,second); self.assertEqual(first["memory"],second["memory"])
        generic=MemoryStore(str(self.db))
        generic.add(self.task,"invented memory",{"output_digest":self.digest})
        generic.db.close()
        rc,again=self.cli("recall");self.assertEqual(rc,0,again)
        self.assertEqual(again["memory"],first["memory"])
        self.assertNotIn("invented",json.dumps(again))

    def test_rehashed_poisoned_memory_refused_not_overwritten(self):
        rc,out=self.cli("remember");self.assertEqual(rc,0,out)
        with sqlite3.connect(self.db) as db:
            row=json.loads(db.execute("SELECT record_json FROM evidence_execution_memory").fetchone()[0])
            row["steps"][0]["ok"]=False
            row["memory_digest"]="sha256:"+hashlib.sha256(canon({k:v for k,v in row.items() if k!="memory_digest"})).hexdigest()
            db.execute("UPDATE evidence_execution_memory SET record_json=?",(canon(row).decode(),))
        before=self.db.read_bytes()
        for verb in ("recall","remember"):
            rc,result=self.cli(verb);self.assertNotEqual(rc,0,result);self.assertFalse(result["ok"])
            self.assertNotIn("memory",result)
        self.assertEqual(self.db.read_bytes(),before)

    def test_stale_source_evidence_rejects_recall(self):
        self.assertEqual(self.cli("remember")[0],0)
        path=self.store/"checkpoints"/(self.task+".jsonl")
        path.write_text(path.read_text().replace('"tool": "read_file"','"tool": "write_file"',1))
        rc,out=self.cli("recall")
        self.assertNotEqual(rc,0,out);self.assertFalse(out["ok"])
        self.assertNotIn("memory",out)

    def test_missing_memory_recall_does_not_create_database(self):
        rc,out=self.cli("recall")
        self.assertNotEqual(rc,0,out);self.assertFalse(out["ok"])
        self.assertFalse(self.db.exists())

    def test_concurrent_identical_remember_is_one_immutable_row(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: self.cli("remember"), range(2)))
        self.assertTrue(all(code==0 for code,_ in results),results)
        self.assertEqual(results[0][1]["memory"],results[1][1]["memory"])
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM evidence_execution_memory").fetchone()[0],1)

    def test_coherently_rehashed_source_cannot_satisfy_prior_trusted_receipt(self):
        self.assertEqual(self.cli("remember")[0],0)
        journal=self.store/"checkpoints"/(self.task+".jsonl")
        rows=[json.loads(line) for line in journal.read_text().splitlines()]
        next(r for r in rows if r["phase"]=="result")["observation_digest"]="sha256:"+"a"*64
        journal.write_bytes(b"".join(canon(row)+b"\n" for row in rows))
        jhash=hashlib.sha256(journal.read_bytes()).hexdigest()
        rawpath=self.store/"raw"/(self.task+".json")
        raw=json.loads(rawpath.read_text())
        raw["raw_response"]["journal_sha256"]=jhash
        raw["output_digest"]="sha256:"+hashlib.sha256(canon(raw["raw_response"])).hexdigest()
        rawpath.write_bytes(canon(raw))
        recordpath=self.store/"records"/(self.task+".json")
        record=json.loads(recordpath.read_text())
        record["output_digest"]=raw["output_digest"]
        record["raw_response_sha256"]="sha256:"+hashlib.sha256(rawpath.read_bytes()).hexdigest()
        next(r for r in record["evidence_references"] if r["kind"]=="implementation_journal")["sha256"]=jhash
        recordpath.write_bytes(canon(record))
        self.assertEqual(ie.replay_completed_execution(self.store,self.task)["output_digest"],raw["output_digest"])
        rc,out=self.cli("recall")
        self.assertNotEqual(rc,0,out)
        self.assertNotIn("memory",out)

    def test_memory_preserves_parent_observed_process_receipts_without_raw_content(self):
        # Exercise the actual parent/child CLI, not injected test-result JSON.
        from harness.tests import test_authoritative_process_receipt as fixture_module
        fixture=fixture_module.AuthoritativeProcessReceiptTests(methodName="test_actual_success_is_bound_to_raw_result_and_replay")
        try:
            fixture.setUp()
            fixture.patch("VALUE = 1","VALUE = 2")
            rc,observed=fixture.apply("run_tests",{"target":"tests/test_app.py"})
            self.assertEqual(rc,0,observed)
            receipt=observed["observation"]["observation"]["process_receipt"]
            self.assertTrue(receipt["passed"])
            rc,finished=fixture.cli("finish",fixture.state,fixture.payload({"summary":"actual process"}))
            self.assertEqual(rc,0,finished)
            self.store=fixture.store
            self.task=fixture.task_id
            self.digest=finished["summary"]["output_digest"]
            rc,remembered=self.cli("remember")
            self.assertEqual(rc,0,remembered)
            processes=remembered["memory"]["process_receipts"]
            self.assertEqual([p["receipt_digest"] for p in processes],[receipt["receipt_digest"]])
            self.assertTrue(processes[0]["passed"])
            self.assertNotIn("tests/test_app.py",json.dumps(remembered))
            rc,recalled=self.cli("recall")
            self.assertEqual(rc,0,recalled)
            self.assertEqual(recalled["memory"],remembered["memory"])
        finally:
            fixture.doCleanups()

    def test_unexpected_database_trigger_fails_closed(self):
        self.assertEqual(self.cli("remember")[0],0)
        with sqlite3.connect(self.db) as db:
            db.execute("CREATE TRIGGER rogue_after_insert AFTER INSERT ON evidence_execution_memory "
                       "BEGIN DELETE FROM evidence_execution_memory; END")
        for verb in ("recall","remember"):
            rc,out=self.cli(verb)
            self.assertNotEqual(rc,0,out)
            self.assertNotIn("memory",out)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM evidence_execution_memory").fetchone()[0],1)

    def test_renamed_receipt_identity_cannot_be_silently_recreated(self):
        self.assertEqual(self.cli("remember")[0],0)
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE evidence_execution_memory SET memory_id=?",("sha256:"+"0"*64,))
        for verb in ("recall","remember"):
            rc,out=self.cli(verb)
            self.assertNotEqual(rc,0,out)
            self.assertNotIn("memory",out)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM evidence_execution_memory").fetchone()[0],1)
