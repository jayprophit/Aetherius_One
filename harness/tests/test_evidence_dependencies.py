"""Evidence dependency graph tests: unrelated vs relevant changes, missing report, renewal."""
import hashlib, json, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools import evidence_dependencies as ed

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

class EvidenceDependencyTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(); self.root = Path(self.td.name)
        for d in ("programme/verification/decisions","programme/verification","harness","harness/tests"):
            (self.root/d).mkdir(parents=True, exist_ok=True)
        self.impl=self.root/"harness/impl.py"; self.test=self.root/"harness/tests/test_impl.py"; self.report=self.root/"programme/verification/ACCEPTANCE_CHECKS_1.json"
        self.impl.write_text("v1"); self.test.write_text("t1"); self.report.write_text('{"ok": true}')
        dec={"schema":"aetherius.acceptance-decision/v1","requirement_id":"INF-999","decision":"accepted","decided_at":"x",
             "criteria_evaluation":{"X":{"verdict":"pass","basis":"b"}},"outstanding_conditions":[],
             "reviewer":{"identity":"r","kind":"automated-agent-reviewer","independence_statement":"s","human":False},
             "evidence":{"assurance_level":"L3","commit":"a"*40,"test_run_id":1,
                         "clean_runner_report":"programme/verification/ACCEPTANCE_CHECKS_1.json",
                         "clean_runner_report_sha256":sha(self.report),
                         "criteria_binding":{"document":"x","sha256":"b"*64,"criteria_digest":"sha256:"+"c"*64},
                         "implementation_files":{"harness/impl.py":sha(self.impl),"harness/tests/test_impl.py":sha(self.test)}}}
        (self.root/"programme/verification/decisions/INF-999.json").write_text(json.dumps(dec))
    def tearDown(self): self.td.cleanup()
    def test_unrelated_change_preserves_evidence(self):
        (self.root/"README.md").write_text("unrelated")
        r=ed.analyze(self.root); self.assertEqual(r["current"],["INF-999"]); self.assertEqual(r["affected"],{})
    def test_relevant_impl_and_test_changes_trigger_affected(self):
        self.impl.write_text("v2"); r=ed.analyze(self.root)
        self.assertIn("INF-999", r["affected"]); self.assertEqual(r["affected"]["INF-999"]["changed_files"][0]["role"],"implementation")
        self.impl.write_text("v1"); self.test.write_text("t2"); r2=ed.analyze(self.root)
        self.assertEqual(r2["affected"]["INF-999"]["changed_files"][0]["role"],"test")
        self.assertFalse(r2["affected"]["INF-999"]["auto_accepted"])
    def test_deleted_evidence_prevents_valid_state(self):
        self.report.unlink(); r=ed.analyze(self.root)
        self.assertEqual(r["affected"]["INF-999"]["report_status"],"missing")
        self.assertIn("INF-999", ed.impact_of_changes(self.root, ["programme/verification/ACCEPTANCE_CHECKS_1.json"]))
    def test_renewal_requires_matching_fresh_report_and_updates_digests(self):
        self.impl.write_text("v2"); newrep=self.root/"programme/verification/ACCEPTANCE_CHECKS_2.json"; newrep.write_text('{"ok":true,"n":2}')
        with self.assertRaises(ValueError):
            ed.renew_binding(self.root/"programme/verification/decisions/INF-999.json", newrep, "0"*64, "d"*40, 2, self.root)
        upd=ed.renew_binding(self.root/"programme/verification/decisions/INF-999.json", newrep, sha(newrep), "d"*40, 2, self.root)
        self.assertEqual(upd["evidence"]["test_run_id"],2); self.assertEqual(upd["evidence"]["implementation_files"]["harness/impl.py"],sha(self.impl))
        self.assertIn("INF-999", r["affected"] if False else ed.analyze(self.root)["affected"])  # old persisted decision still stale until reviewed save
    def test_concurrent_changes_deterministic_and_deduplicated(self):
        self.impl.write_text("v2"); self.test.write_text("t2")
        a=ed.analyze(self.root); b=ed.analyze(self.root)
        self.assertEqual(a["affected"], b["affected"]); self.assertEqual(len(a["affected"]["INF-999"]["changed_files"]),2)
if __name__=="__main__": unittest.main()
