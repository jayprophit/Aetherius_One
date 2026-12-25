"""Round 9 operational-readiness negative and recovery tests reproducing Kai findings."""
import json, os, sys, tempfile, unittest
sys.path.insert(0,os.path.abspath(os.path.join(os.path.dirname(__file__),"..","..")))
from harness import assess, budgets, iface, llm, planner, projects, validation, workflow
from harness.demo_project import make_demo_project, FIXES
from harness.project_engine import CompletionEngine
from harness.provider_gate import ProviderGate
from harness.tasks import TaskBoard

class R9(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.ws=self.t.name;self.st=os.path.join(self.ws,".harness-state")
 def test_emergency_stop_and_zero_budget_prevent_execution(self):
  projects.ProjectRegistry(self.st).seed_defaults(); b=budgets.BudgetService(self.st); b.emergency_stop("test")
  with self.assertRaises(RuntimeError):workflow.run(self.ws,self.st)
  self.assertFalse(os.path.exists(os.path.join(self.st,"wf-run-demo-inventory","checkpoint.json")))
  b.clear_emergency_stop(); b.set_limits({"global":0})
  with self.assertRaises(budgets.BudgetError):workflow.run(self.ws,self.st)
  self.assertFalse(os.path.exists(os.path.join(self.st,"wf-run-demo-inventory","checkpoint.json")))
 def test_recovery_reservation_before_execution_and_no_free_completion(self):
  projects.ProjectRegistry(self.st).seed_defaults()
  with self.assertRaises(InterruptedError):workflow.run(self.ws,self.st,stop_after="reserved")
  b=budgets.BudgetService(self.st);self.assertEqual(b.status()["active_reservations"],1)
  r=workflow.run(self.ws,self.st);self.assertEqual(r["phase"],"complete");self.assertEqual(budgets.BudgetService(self.st).status()["usage"]["global"],180)
  r2=workflow.run(self.ws,self.st);self.assertTrue(r2["idempotent_resume"]);self.assertEqual(budgets.BudgetService(self.st).status()["usage"]["global"],180)
 def _gate(self):
  projects.ProjectRegistry(self.st).seed_defaults();tid=TaskBoard(self.st).create("provider")["id"];return ProviderGate(self.st),tid
 def test_python_transport_requires_real_bound_one_use_authorisation(self):
  gate,tid=self._gate();calls=[]
  op=lambda *a:(calls.append(1) or (200,{"choices":[{"message":{"content":"ok"}}],"usage":{"total_tokens":2}}))
  with self.assertRaises(llm.LLMError):llm.chat("opencode-go","deepseek-v4.1-flash","k","s","u",opener=op)
  self.assertEqual(calls,[])
  auth=gate.authorise("PROJ-PI-AGENT",tid,"researcher","opencode-go","deepseek-v4.1-flash","s","u",10)
  bad=dict(auth,token="invented")
  with self.assertRaises(llm.LLMError):llm.chat("opencode-go","deepseek-v4.1-flash","k","s","u",opener=op,gate=gate,authorisation=bad,project="PROJ-PI-AGENT",task=tid,agent="researcher",max_tokens=10)
  self.assertEqual(calls,[])
  llm.chat("opencode-go","deepseek-v4.1-flash","k","s","u",opener=op,gate=gate,authorisation=auth,project="PROJ-PI-AGENT",task=tid,agent="researcher",max_tokens=10)
  self.assertEqual(len(calls),1)
  with self.assertRaises(llm.LLMError):llm.chat("opencode-go","deepseek-v4.1-flash","k","s","u",opener=op,gate=gate,authorisation=auth,project="PROJ-PI-AGENT",task=tid,agent="researcher",max_tokens=10)
  self.assertEqual(len(calls),1)
 def test_unauthorised_zero_reconciliation_refused(self):
  gate,tid=self._gate();rid=gate.budget.reserve("a",tid,"PROJ-PI-AGENT",20)
  with self.assertRaises(budgets.BudgetError):gate.budget.reconcile(rid,0)
 def test_modified_staging_never_executes_on_resume(self):
  src=make_demo_project(os.path.join(self.ws,"o"));w=os.path.join(self.ws,"w");e=CompletionEngine(src,w,fixes=FIXES)
  e.run("demo-inventory",stop_after="applied");open(os.path.join(w,"staging","inventory.py"),"a").write("\n# unexpected")
  st=CompletionEngine(src,w,fixes=FIXES).run("demo-inventory",resume=True);self.assertFalse(st["verdict"]["PASS"]);self.assertIn("approved",st["blocker"])
 def test_handover_and_staging_invalidate_all_interfaces(self):
  r=workflow.run(self.ws,self.st);tid=r["task_id"]
  cp=json.load(open(os.path.join(self.st,"wf-run-demo-inventory","checkpoint.json")))
  open(cp["handover_path"],"a").write("tamper")
  self.assertFalse(iface.dispatch({"op":"handover.generate","args":{"id":tid}},workspace=self.ws)["ok"])
  open(os.path.join(self.st,"wf-run-demo-inventory","staging","inventory.py"),"a").write("#tamper")
  t=iface.dispatch({"op":"task.get","args":{"id":tid}},workspace=self.ws)["result"]["task"]
  self.assertEqual(t["effective_status"],"stale-unverified")
 def test_global_cycles_blocked_descendants_and_cancelled_not_done(self):
  ap={"A":{"tasks":{"x":{"depends_on":["B:y"],"status":"pending"}}},"B":{"tasks":{"y":{"depends_on":["A:x"],"status":"pending"}}}}
  p=planner.plan(ap["A"]["tasks"],ap,"A");self.assertTrue(p["cycles"]);self.assertTrue(p["blocked"])
  p2=planner.plan({"a":{"depends_on":["missing"],"status":"pending"},"b":{"depends_on":["a"],"status":"pending"}});self.assertIn("b",p2["blocked_tasks"])
  p3=planner.plan({"a":{"depends_on":[],"status":"cancelled"},"b":{"depends_on":["a"],"status":"pending"}});self.assertNotIn("b",p3["ready"]);self.assertIn("b",p3["blocked_tasks"])
 def test_report_symlink_and_multiword_secret(self):
  d=os.path.join(self.ws,"src");os.makedirs(d);open(os.path.join(d,"README.md"),"w").write('- password = "multi word secret value"\n')
  od=os.path.join(self.st,"assessments");os.makedirs(od,exist_ok=True);outside=os.path.join(self.ws,"outside");open(outside,"w").write("safe");os.symlink(outside,os.path.join(od,"x.json"))
  with self.assertRaises(ValueError):assess.write_report(d,os.path.join(od,"x"),authorized_root=self.ws)
  os.unlink(os.path.join(od,"x.json"));r=assess.write_report(d,os.path.join(od,"x"),authorized_root=self.ws);self.assertNotIn("multi word secret value",json.dumps(r))

if __name__=='__main__':unittest.main()
