import os,sys,unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import hive_mind_rea as H
class TestHiveREA(unittest.TestCase):
    def test_provider_fallback_chain_prefers_local_tool_model(self):
        ms=[H.ProviderModel("cloud","x",False,0,True,1),H.ProviderModel("local","ollama",True,4,True,2)]
        r=H.provider_fallback_chain(8,ms); self.assertEqual(r["selected"],"local"); self.assertEqual(r["chain"],["local","cloud"])
    def test_no_eligible_model_fails(self):
        self.assertFalse(H.provider_fallback_chain(2,[H.ProviderModel("big","ollama",True,8,True)])["ok"])
    def test_preflight_fail_closed(self):
        g=H.PreflightGate(["git","harness"],["grafana"])
        self.assertFalse(g.check({"git":True,"harness":False})["ok"])
        self.assertTrue(g.check({"git":True,"harness":True})["degraded"])
    def test_idempotent_activity(self):
        l=H.ActivityLedger(); r,new=l.begin("r1","agent","build"); r2,new2=l.begin("r1","agent","build")
        self.assertTrue(new); self.assertFalse(new2)
        l.finish("r1","completed",{"ok":1}); l.finish("r1","failed",{"ok":0}); self.assertEqual(l.records["r1"]["status"],"completed")
    def test_blackboard_contradiction_and_provenance(self):
        b=H.Blackboard(); b.write(H.Fact("k",1,"s1","a","t1","r1")); out=b.write(H.Fact("k",2,"s2","a","t2","r2"))
        self.assertTrue(out["contradictions"])
        with self.assertRaises(H.HiveREAError): b.write(H.Fact("x",1,"","a","t","r"))
    def test_worktree_lease_conflict(self):
        w=H.WorktreeLeaseRegistry(); w.acquire("p","a","l1")
        with self.assertRaises(H.HiveREAError): w.acquire("p","b","l2")
    def test_team_auto_assembly_requires_critic(self):
        t=H.TeamAssembler(); t.add_role(H.Role("eng",{"code"},"engineer"))
        with self.assertRaises(H.HiveREAError): t.assemble(["code"])
        t.add_role(H.Role("critic",{"review"},"critic")); r=t.assemble(["code"])
        self.assertTrue(r["collaborative"]); self.assertTrue(any(x["kind"]=="critic" for x in r["team"]))
    def test_task_graph_dependencies_and_recovery(self):
        g=H.TaskGraph(); g.add(H.Task("a","research","research")); g.add(H.Task("b","build","code",["a"]))
        with self.assertRaises(H.HiveREAError): g.claim("b","eng")
        g.claim("a","res"); g.complete("a"); g.claim("b","eng")
        g.fail("b","crash",replacement="eng2"); self.assertEqual(g.tasks["b"].assigned_to,"eng2")
    def test_checkpoint_resume(self):
        h=H.UniversalHiveREA(); h.tasks.add(H.Task("t","x","code")); h.tasks.claim("t","a")
        cp=h.checkpoint("p1",{"phase":"build"}); h.tasks.tasks.clear(); r=h.resume(cp["id"])
        self.assertEqual(h.tasks.tasks["t"].status,"running"); self.assertEqual(r["state"]["phase"],"build")
    def test_consensus_preserves_minority_and_disagreement(self):
        h=H.UniversalHiveREA(); r=h.consensus({"a":{"votes":3,"evidence":"e1"},"b":{"votes":1,"evidence":"e2"}})
        self.assertEqual(r["decision"],"a"); self.assertEqual(len(h.minority),1)
        self.assertEqual(h.consensus({"a":{"votes":1},"b":{"votes":1}})["status"],"unresolved_disagreement")
    def test_independent_verify_rejects_self(self):
        h=H.UniversalHiveREA()
        with self.assertRaises(H.HiveREAError): h.independent_verify("a","a","art")
        self.assertTrue(h.independent_verify("a","b","art")["independent"])
if __name__=="__main__": unittest.main()
