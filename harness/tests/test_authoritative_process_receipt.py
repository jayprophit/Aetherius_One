"""Local approved test execution must be observed, not supplied by a caller."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from harness.tests.test_stage64_closed_loop import make_task
from harness.implementation_executor import replay_completed_execution

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/live_implementation_cli.py"


class AuthoritativeProcessReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ws = Path(self.tmp.name)
        self.repo = self.ws / "repo"
        (self.repo / "src").mkdir(parents=True)
        (self.repo / "tests").mkdir()
        (self.repo / "src/__init__.py").write_text("")
        (self.repo / "tests/__init__.py").write_text("")
        (self.repo / "src/app.py").write_text("VALUE = 1\n")
        (self.repo / "tests/test_app.py").write_text(
            "import unittest, os\nfrom src.app import VALUE\n"
            "class TestApp(unittest.TestCase):\n"
            "    def test_value(self):\n"
            "        self.assertEqual(VALUE, 2)\n"
            "        self.assertNotIn('FAKE_API_SECRET_TOKEN', os.environ)\n")
        (self.repo / "tests/test_skipped.py").write_text(
            "import unittest\nclass Tests(unittest.TestCase):\n"
            "    @unittest.skip('fixture')\n    def test_noop(self): pass\n")
        (self.repo / "tests/test_empty.py").write_text("# no tests\n")
        self.store = self.ws / "store"
        self.work = self.ws / "work"
        self.state = self.store / "executor_state" / "TASK-AUTH-PROC.json"
        self.task_id = "TASK-AUTH-PROC"
        self.task = make_task(task_id=self.task_id)
        self.env = dict(os.environ, FAKE_API_SECRET_TOKEN="local-fixture-only")
        rc, out = self.cli("prepare", self.payload({"workspace_root":str(self.ws),
            "repo_dir":str(self.repo), "work_root":str(self.work), "store_dir":str(self.store),
            "state_path":str(self.state), "task":self.task, "max_tool_calls":10}))
        self.assertEqual(rc, 0, out)

    def payload(self, data):
        p=self.ws / "action.json"
        p.write_text(json.dumps(data))
        return str(p)

    def cli(self, *args):
        p=subprocess.run([sys.executable,str(CLI),*map(str,args)],capture_output=True,text=True,
                         timeout=40,env=self.env)
        return p.returncode,json.loads(p.stdout)

    def apply(self,tool,args,**other):
        return self.cli("apply-tool",self.state,self.payload({"action":"tool","worker_id":"W-1",
            "task_id":self.task_id,"tool":tool,"args":args,**other}))

    def patch(self,old,new):
        rc,out=self.apply("apply_patch",{"path":"src/app.py","find":old,"replace":new})
        self.assertEqual(rc,0,out)
        self.assertTrue(out["observation"]["ok"])

    def test_fabricated_test_result_cannot_finish_changed_task(self):
        self.patch("VALUE = 1","VALUE = 3")
        rc,out=self.apply("run_tests",{"target":"tests/test_app.py"},test_result={"ok":True,"total":1})
        self.assertNotEqual(rc,0,out)
        self.assertFalse(out["ok"])
        rc,out=self.cli("finish",self.state,self.payload({"summary":"false pass"}))
        self.assertNotEqual(rc,0,out)

    def test_actual_success_is_bound_to_raw_result_and_replay(self):
        self.patch("VALUE = 1","VALUE = 2")
        rc,out=self.apply("run_tests",{"target":"tests/test_app.py"})
        self.assertEqual(rc,0,out)
        receipt=out["observation"]["observation"]["process_receipt"]
        self.assertTrue(receipt["passed"])
        self.assertEqual(receipt["process_returncode"],0)
        self.assertEqual(receipt["metrics"]["total"],1)
        self.assertEqual(receipt["metrics"]["successful"],1)
        self.assertEqual(receipt["scope_before_sha256"],receipt["scope_after_sha256"])
        self.assertEqual(receipt["receipt_digest"],"sha256:"+hashlib.sha256(json.dumps(
            {k:v for k,v in receipt.items() if k!="receipt_digest"},sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest())
        rc,out=self.cli("finish",self.state,self.payload({"summary":"actual local test"}))
        self.assertEqual(rc,0,out)
        replay=replay_completed_execution(self.store,self.task_id)
        rc, exported = self.cli("replay", self.store, self.task_id, out["summary"]["output_digest"])
        self.assertEqual(rc,0,exported)
        self.assertEqual(exported["replay"]["process_receipts"],replay["process_receipts"])
        self.assertIn(receipt["receipt_digest"],[x["receipt_digest"] for x in replay["process_receipts"]])
        self.assertNotIn("tests/test_app.py",json.dumps(replay))
        self.assertFalse(replay["independent_acceptance"])

    def test_skipped_only_and_zero_test_process_are_not_success(self):
        for name in ("tests/test_skipped.py","tests/test_empty.py"):
            rc,out=self.apply("run_tests",{"target":name})
            self.assertEqual(rc,0,out)
            receipt=out["observation"]["observation"]["process_receipt"]
            self.assertFalse(receipt["passed"])
            self.assertNotEqual(receipt["process_returncode"],0)

    def test_post_test_change_invalidates_successful_receipt(self):
        self.patch("VALUE = 1","VALUE = 2")
        rc,out=self.apply("run_tests",{"target":"tests/test_app.py"})
        self.assertEqual(rc,0,out)
        self.patch("VALUE = 2","VALUE = 3")
        rc,out=self.cli("finish",self.state,self.payload({"summary":"stale test"}))
        self.assertNotEqual(rc,0,out)
        self.assertFalse(out["ok"])
        rc,out=self.apply("run_tests",{"target":"tests/test_app.py"})
        self.assertEqual(rc,0,out)
        self.assertFalse(out["observation"]["observation"]["process_receipt"]["passed"])
        rc,out=self.cli("finish",self.state,self.payload({"summary":"failed test"}))
        self.assertNotEqual(rc,0,out)

    def test_process_success_cannot_hide_scope_mutation_or_extra_output(self):
        self.patch("VALUE = 1","VALUE = 2")
        for name, content in (
            ("tests/test_mutation.py", "import unittest\nfrom pathlib import Path\nclass T(unittest.TestCase):\n"
             "    def test_change(self): Path('src/app.py').write_text('VALUE = 3\\n')\n"),
            ("tests/test_output.py", "import unittest,os\nclass T(unittest.TestCase):\n"
             "    def test_output(self): os.write(1,b'{fake success}\\n')\n"),
        ):
            rc,out=self.apply("write_file",{"path":name,"content":content})
            self.assertEqual(rc,0,out)
            rc,out=self.apply("run_tests",{"target":name})
            self.assertEqual(rc,0,out)
            receipt=out["observation"]["observation"]["process_receipt"]
            self.assertFalse(receipt["passed"])
            self.assertEqual(receipt["process_returncode"],0)
            if "mutation" in name:
                self.assertNotEqual(receipt["scope_before_sha256"],receipt["scope_after_sha256"])
            else:
                self.assertEqual(receipt["process_error"],"malformed_child")

    def test_replay_refuses_forged_receipt_with_rehashed_raw_record(self):
        self.patch("VALUE = 1","VALUE = 2")
        rc,out=self.apply("run_tests",{"target":"tests/test_app.py"})
        self.assertEqual(rc,0,out)
        rc,out=self.cli("finish",self.state,self.payload({"summary":"actual local test"}))
        self.assertEqual(rc,0,out)
        rawpath=self.store/"raw"/(self.task_id+".json")
        recordpath=self.store/"records"/(self.task_id+".json")
        raw=json.loads(rawpath.read_text())
        receipt=raw["raw_response"]["test_runs"][-1]["summary"]["process_receipt"]
        # A coherent local rehash of the raw record cannot change the
        # independently retained process digest in the execution journal.
        receipt["scope_before_sha256"]=receipt["scope_after_sha256"]="a"*64
        def canon(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
        receipt["receipt_digest"]="sha256:"+hashlib.sha256(canon({k:v for k,v in receipt.items() if k!="receipt_digest"})).hexdigest()
        raw["output_digest"]="sha256:"+hashlib.sha256(canon(raw["raw_response"])).hexdigest()
        rawpath.write_bytes(canon(raw))
        record=json.loads(recordpath.read_text())
        record["output_digest"]=raw["output_digest"]
        record["raw_response_sha256"]="sha256:"+hashlib.sha256(rawpath.read_bytes()).hexdigest()
        recordpath.write_bytes(canon(record))
        from harness.implementation_executor import ExecutorError
        with self.assertRaises(ExecutorError):
            replay_completed_execution(self.store,self.task_id)

    def test_stale_workspace_bytecode_cannot_mask_current_source_failure(self):
        import py_compile
        self.patch("VALUE = 1","VALUE = 2")
        path=self.work/"src/app.py"
        old_stat=path.stat()
        py_compile.compile(str(path),doraise=True)
        self.patch("VALUE = 2","VALUE = 3")
        # Same timestamp and file size would allow a stale workspace pyc to
        # satisfy an ordinary import despite the changed source bytes.
        os.utime(path,ns=(old_stat.st_atime_ns,old_stat.st_mtime_ns))
        rc,out=self.apply("run_tests",{"target":"tests/test_app.py"})
        self.assertEqual(rc,0,out)
        receipt=out["observation"]["observation"]["process_receipt"]
        self.assertFalse(receipt["passed"])
        self.assertNotEqual(receipt["process_returncode"],0)
