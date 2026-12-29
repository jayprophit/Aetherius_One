"""Operator read-only replay interface bound to an expected prior receipt."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from harness import implementation_executor as ie
from harness.tests.test_stage64_closed_loop import make_task

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/live_implementation_cli.py"

def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

class ExecutionReplayInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name) / "workspace"
        (root / "src").mkdir(parents=True)
        (root / "tests").mkdir()
        (root / "src/app.py").write_text("fixture private content")
        self.store = Path(self.tmp.name) / "store"
        self.task_id = "CL-INTERFACE"
        ex = ie.ImplementationExecutor(self.store, root, make_task(task_id=self.task_id))
        ex.execute_tool({"worker_id":"W-1","task_id":self.task_id,"tool":"read_file","args":{"path":"src/app.py"}})
        self.output_digest = ex.finish("fixture completed")["output_digest"]

    def run_cli(self, task=None, digest=None):
        p = subprocess.run([sys.executable, str(CLI), "replay", str(self.store),
                            task or self.task_id, digest or self.output_digest],
                           capture_output=True, text=True, timeout=20)
        return p.returncode, json.loads(p.stdout)

    def test_operator_replay_requires_expected_receipt_and_writes_nothing(self):
        before = {str(p):p.read_bytes() for p in self.store.rglob("*") if p.is_file()}
        code, result = self.run_cli()
        self.assertEqual(code, 0, result)
        self.assertTrue(result["ok"])
        self.assertEqual(result["replay"]["output_digest"], self.output_digest)
        self.assertTrue(result["replay"]["read_only"])
        self.assertFalse(result["replay"]["independent_acceptance"])
        self.assertNotIn("fixture private content", json.dumps(result))
        self.assertEqual(before, {str(p):p.read_bytes() for p in self.store.rglob("*") if p.is_file()})

    def test_wrong_or_malformed_receipts_and_missing_tasks_fail_closed(self):
        for task,digest in ((self.task_id,"sha256:"+"0"*64),(self.task_id,"not-a-digest"),("no-such",self.output_digest)):
            with self.subTest(task=task,digest=digest):
                code,result=self.run_cli(task,digest)
                self.assertNotEqual(code,0)
                self.assertFalse(result["ok"])
                self.assertNotIn("replay",result)

    def test_rehashed_coherent_local_record_cannot_match_trusted_receipt(self):
        journal=self.store/"checkpoints"/(self.task_id+".jsonl")
        rows=[json.loads(x) for x in journal.read_text().splitlines()]
        next(x for x in rows if x["phase"]=="result")["observation_digest"]="sha256:"+"a"*64
        journal.write_bytes(b"".join(canon(row)+b"\n" for row in rows))
        jhash=hashlib.sha256(journal.read_bytes()).hexdigest()
        rawpath=self.store/"raw"/(self.task_id+".json")
        raw=json.loads(rawpath.read_text())
        raw["raw_response"]["journal_sha256"]=jhash
        new_digest="sha256:"+hashlib.sha256(canon(raw["raw_response"])).hexdigest()
        raw["output_digest"]=new_digest
        rawpath.write_bytes(canon(raw))
        recpath=self.store/"records"/(self.task_id+".json")
        record=json.loads(recpath.read_text())
        record["output_digest"]=new_digest
        record["raw_response_sha256"]="sha256:"+hashlib.sha256(rawpath.read_bytes()).hexdigest()
        next(x for x in record["evidence_references"] if x["kind"]=="implementation_journal")["sha256"]=jhash
        recpath.write_bytes(canon(record))
        self.assertEqual(ie.replay_completed_execution(self.store,self.task_id)["output_digest"],new_digest)
        code,result=self.run_cli()
        self.assertNotEqual(code,0)
        self.assertFalse(result["ok"])
        self.assertNotIn("replay",result)
