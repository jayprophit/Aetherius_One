"""Local injected transport only; no provider account or external calls."""
import copy
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from harness.projects import ProjectRegistry
from harness.tasks import TaskBoard
from harness.provider_gate import ProviderGate, ProviderGateError
from harness.standing_policy import StandingPolicy, DEFAULT_LIMITS
from harness.provider_policy_bridge import ProviderPolicyBridge, BridgeError


class ProviderPolicyBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=str(Path(self.tmp.name)/"state")
        self.project="PROJ-PPB"
        ProjectRegistry(self.root).register({"id":self.project,"name":"fixture","access_mode":"local-synthetic","pending_verification":False})
        self.task=TaskBoard(self.root).create("fixture")["id"]
        self.gate=ProviderGate(self.root,owner_key="fixture")
        self.configure()

    def configure(self,**limits):
        self.pol={"schema":"standing-programme-policy/v1","policy_id":"POL-RCE-0001","status":"approved",
                  "tools":["read_file"],"paid_fallback":False,"limits":dict(DEFAULT_LIMITS,**limits)}
        self.policy=StandingPolicy(self.root,self.pol)
        self.bridge=ProviderPolicyBridge(self.policy,self.gate)
        self.sid=self.policy.start_session()

    def auth(self):
        return self.gate.authorise(self.project,self.task,"agent","openrouter-free","openrouter/free","s","u",max_output=32,ttl=60)

    def run_request(self,auth,transport,sid=None,**kwargs):
        args=dict(project=self.project,task=self.task,agent="agent",provider="openrouter-free",model="openrouter/free",
                  system="s",user="u",max_output=32,transport=transport)
        args.update(kwargs)
        return self.bridge.dispatch(sid or self.sid,auth,**args)

    def totals(self):
        return self.policy.store.read()["standing_policy"]["aggregate"]

    def test_malformed_auth_and_replay_do_not_account_or_touch_transport(self):
        a=self.auth(); calls=[]
        bad=dict(a,token="invalid")
        with self.assertRaises(BridgeError): self.run_request(bad,lambda req:calls.append(req))
        self.assertEqual(self.totals()["requests"],0)
        self.assertEqual(self.bridge.intents()["intents"],{})
        self.run_request(a,lambda req:{"usage":{"total_tokens":5}})
        with self.assertRaises(BridgeError): self.run_request(a,lambda req:calls.append(req))
        self.assertEqual(calls,[])
        self.assertEqual(self.totals()["requests"],1)
        self.assertEqual(self.totals()["tokens"],5)

    def test_invalid_usage_is_uncertain_and_charged_in_both_ledgers(self):
        for bad in (None,{},{"usage":{}},{"usage":{"total_tokens":"8"}},{"usage":{"total_tokens":True}},
                    {"usage":{"total_tokens":1.25}},{"usage":{"total_tokens":-1}}):
            # fresh isolated state per malformed result; no dependency on global retry allowance
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as td:
                root=td
                ProjectRegistry(root).register({"id":self.project,"name":"fixture","access_mode":"local-synthetic","pending_verification":False})
                task=TaskBoard(root).create("fixture")["id"]
                gate=ProviderGate(root,owner_key="fixture")
                policy=StandingPolicy(root,self.pol); sid=policy.start_session()
                bridge=ProviderPolicyBridge(policy,gate)
                a=gate.authorise(self.project,task,"agent","openrouter-free","openrouter/free","s","u",max_output=32,ttl=60)
                with self.assertRaises(BridgeError):
                    bridge.dispatch(sid,a,self.project,task,"agent","openrouter-free","openrouter/free","s","u",32,lambda _:bad)
                self.assertEqual(gate.budget.status()["usage"]["global"],a["estimate_input"])
                self.assertEqual(policy.store.read()["standing_policy"]["aggregate"]["tokens"],a["estimate_input"])
                intent=next(iter(bridge.intents()["intents"].values()))
                self.assertEqual(intent["state"],"uncertain_or_failed")
                self.assertEqual(gate._load()["requests"][a["request_id"]]["status"],"uncertain")

    def test_transport_exception_is_conservative_without_private_error(self):
        a=self.auth()
        def transport(_): raise RuntimeError("PRIVATE_TEST_MARKER")
        with self.assertRaises(BridgeError) as err: self.run_request(a,transport)
        self.assertNotIn("PRIVATE_TEST_MARKER",str(err.exception))
        self.assertNotIn("PRIVATE_TEST_MARKER",repr(self.bridge.intents()))
        self.assertEqual(self.totals()["tokens"],a["estimate_input"])
        self.assertEqual(self.gate.budget.status()["usage"]["global"],a["estimate_input"])

    def test_closed_session_during_injected_transport_does_not_lose_usage(self):
        a=self.auth()
        def transport(_):
            self.policy.close_session(self.sid)
            return {"usage":{"total_tokens":7}}
        out=self.run_request(a,transport)
        self.assertEqual(out["tokens"],7)
        self.assertEqual(self.totals()["tokens"],7)
        self.assertEqual(self.gate.budget.status()["usage"]["global"],7)

    def test_gate_direct_settlement_cannot_bypass_bridge_accounting(self):
        a=self.auth()
        def transport(req):
            with self.assertRaises(ProviderGateError):
                self.gate.settle(req,{"total_tokens":1})
            return {"usage":{"total_tokens":9}}
        self.run_request(a,transport)
        self.assertEqual(self.totals()["tokens"],9)
        self.assertEqual(self.gate.budget.status()["usage"]["global"],9)

    def test_gate_and_policy_must_share_canonical_root(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(BridgeError):
                ProviderPolicyBridge(StandingPolicy(td,self.pol),self.gate)

    def test_input_output_bound_and_pending_aggregate_refuse_before_transport(self):
        with tempfile.TemporaryDirectory() as td:
            root=td
            ProjectRegistry(root).register({"id":self.project,"name":"fixture","access_mode":"local-synthetic","pending_verification":False})
            task=TaskBoard(root).create("fixture")["id"]
            gate=ProviderGate(root,owner_key="fixture")
            def auth():
                return gate.authorise(self.project,task,"agent","openrouter-free","openrouter/free","s","u",max_output=32,ttl=60)
            first, second=auth(),auth()
            cap=first["estimate_input"]
            pol=copy.deepcopy(self.pol); pol["limits"]["max_aggregate_tokens"]=cap
            policy=StandingPolicy(root,pol); sid=policy.start_session(); bridge=ProviderPolicyBridge(policy,gate)
            def dispatch(a,transport):
                return bridge.dispatch(sid,a,self.project,task,"agent","openrouter-free","openrouter/free","s","u",32,transport)
            calls=[]
            def outer(_):
                with self.assertRaises(BridgeError): dispatch(second,lambda req:calls.append(req))
                return {"usage":{"total_tokens":3}}
            dispatch(first,outer)
            self.assertEqual(calls,[])
            self.assertEqual(policy.store.read()["standing_policy"]["aggregate"]["requests"],1)
            self.assertEqual(policy.store.read()["standing_policy"]["aggregate"]["tokens"],3)

    def test_recovery_explicitly_confirmed_stopped_charges_once(self):
        class SimulatedCrash(BaseException): pass
        a=self.auth()
        def crash(_): raise SimulatedCrash()
        with self.assertRaises(SimulatedCrash): self.run_request(a,crash)
        with self.assertRaises(BridgeError): self.bridge.recover()
        recovered=self.bridge.recover(confirmed_stopped=True)
        self.assertEqual(len(recovered),1)
        self.assertEqual(self.bridge.recover(confirmed_stopped=True),[])
        self.assertEqual(self.totals()["tokens"],a["estimate_input"])
        self.assertEqual(self.gate.budget.status()["usage"]["global"],a["estimate_input"])

    def test_exact_output_allowance_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root=td; ProjectRegistry(root).register({"id":self.project,"name":"fixture","access_mode":"local-synthetic","pending_verification":False})
            task=TaskBoard(root).create("fixture")["id"]; gate=ProviderGate(root,owner_key="fixture")
            pol=copy.deepcopy(self.pol); pol["limits"]["max_output_tokens_per_request"]=2
            policy=StandingPolicy(root,pol); sid=policy.start_session(); bridge=ProviderPolicyBridge(policy,gate)
            a=gate.authorise(self.project,task,"agent","openrouter-free","openrouter/free","s","u",max_output=32,ttl=60)
            calls=[]
            with self.assertRaises(BridgeError):
                bridge.dispatch(sid,a,self.project,task,"agent","openrouter-free","openrouter/free","s","u",32,lambda req:calls.append(req))
            self.assertEqual(calls,[])
            self.assertEqual(policy.store.read()["standing_policy"]["aggregate"]["requests"],0)

    def test_settlement_failure_rolls_back_both_ledgers_and_recovery_is_exact(self):
        a=self.auth()
        with patch.object(self.bridge,"_settle_in",side_effect=RuntimeError("fixture interruption")):
            with self.assertRaises(BridgeError):
                self.run_request(a,lambda _:{"usage":{"total_tokens":5}})
        self.assertEqual(self.totals()["tokens"],0)
        self.assertEqual(self.gate.budget.status()["usage"]["global"],0)
        self.assertEqual(self.gate._load()["requests"][a["request_id"]]["status"],"dispatched")
        self.assertEqual(len(self.bridge.recover(confirmed_stopped=True)),1)
        self.assertEqual(self.totals()["tokens"],a["estimate_input"])
        self.assertEqual(self.gate.budget.status()["usage"]["global"],a["estimate_input"])

    def test_late_result_after_explicit_recovery_is_not_reported_completed(self):
        a=self.auth()
        calls=[]
        def transport(req):
            calls.append(req)
            self.bridge.recover(confirmed_stopped=True)
            return {"usage":{"total_tokens":7}}
        with self.assertRaises(BridgeError): self.run_request(a,transport)
        self.assertEqual(len(calls),1)
        self.assertEqual(self.totals()["tokens"],a["estimate_input"])
        self.assertEqual(self.gate.budget.status()["usage"]["global"],a["estimate_input"])
        self.assertEqual(self.bridge.recover(confirmed_stopped=True),[])

    def test_provider_scope_and_input_bound_refuse_pre_dispatch(self):
        for changes in ({"providers":{"allowed":["different"],"models":["openrouter/free"],"paid_fallback":False}},
                        {"limits":dict(DEFAULT_LIMITS,max_input_tokens_per_request=1)}):
            with self.subTest(changes=changes), tempfile.TemporaryDirectory() as td:
                ProjectRegistry(td).register({"id":self.project,"name":"fixture","access_mode":"local-synthetic","pending_verification":False})
                task=TaskBoard(td).create("fixture")["id"]; gate=ProviderGate(td,owner_key="fixture")
                policy=StandingPolicy(td,dict(self.pol,**changes)); sid=policy.start_session(); bridge=ProviderPolicyBridge(policy,gate)
                a=gate.authorise(self.project,task,"agent","openrouter-free","openrouter/free","s","u",max_output=32,ttl=60)
                calls=[]
                with self.assertRaises(BridgeError):
                    bridge.dispatch(sid,a,self.project,task,"agent","openrouter-free","openrouter/free","s","u",32,lambda req:calls.append(req))
                self.assertEqual(calls,[])
                self.assertEqual(policy.store.read()["standing_policy"]["aggregate"]["requests"],0)
                self.assertEqual(gate._load()["requests"][a["request_id"]]["status"],"authorised")

    def test_session_and_intent_survive_reopen_with_identical_bound_policy(self):
        a=self.auth()
        first=self.run_request(a,lambda _:{"usage":{"total_tokens":6}})
        reopened_policy=StandingPolicy(self.root,copy.deepcopy(self.pol))
        reopened_gate=ProviderGate(self.root,owner_key="fixture")
        reopened_bridge=ProviderPolicyBridge(reopened_policy,reopened_gate)
        self.assertEqual(reopened_bridge.intents()["intents"][first["intent_id"]]["tokens"],6)
        second=self.auth()
        out=reopened_bridge.dispatch(self.sid,second,self.project,self.task,"agent","openrouter-free","openrouter/free","s","u",32,
                                      lambda _:{"usage":{"total_tokens":8}})
        self.assertEqual(out["tokens"],8)
        self.assertEqual(self.totals()["tokens"],14)
        reopened_policy.close_session(self.sid)
        new_policy=StandingPolicy(self.root,copy.deepcopy(self.pol))
        self.assertFalse(new_policy.store.read()["standing_policy"]["sessions"][self.sid]["active"])
        self.assertEqual(reopened_gate.budget.status()["usage"]["global"],14)
