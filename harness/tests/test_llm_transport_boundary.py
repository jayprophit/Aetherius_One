"""Injected callback transport; no real keys or network requests."""
import tempfile
import unittest
from harness import llm, projects
from harness.tasks import TaskBoard
from harness.provider_gate import ProviderGate


class LLMTransportBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=self.tmp.name
        projects.ProjectRegistry(self.root).seed_defaults()
        self.task=TaskBoard(self.root).create("fixture")["id"]
        self.gate=ProviderGate(self.root)

    def route(self,callback=None):
        return llm.route_and_call("primary","fixture","fixture",{"opencode-go":"test","openrouter-free":"test"},
                                  opener=callback,gate=self.gate,project="PROJ-PI-AGENT",task=self.task,agent="fixture")

    def test_no_injected_transport_never_reserves(self):
        with self.assertRaises(llm.LLMError): self.route()
        self.assertEqual(self.gate._load()["requests"],{})

    def test_ambiguous_callback_failure_never_retries_other_provider(self):
        calls=[]
        def call(*args):
            calls.append(args[0])
            raise RuntimeError("PRIVATE_CALLBACK_MARKER")
        with self.assertRaises(llm.LLMError) as err: self.route(call)
        self.assertEqual(len(calls),1)
        self.assertNotIn("PRIVATE_CALLBACK_MARKER",str(err.exception))
        r=next(iter(self.gate._load()["requests"].values()))
        self.assertEqual(r["status"],"uncertain")
        self.assertGreater(self.gate.budget.status()["usage"]["global"],0)

    def test_missing_or_invalid_usage_never_succeeds_or_falls_back(self):
        for bad in ({},{"total_tokens":"2"},{"total_tokens":True},{"total_tokens":-1}):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as root:
                projects.ProjectRegistry(root).seed_defaults()
                task=TaskBoard(root).create("fixture")["id"]; gate=ProviderGate(root)
                calls=[]
                def call(*args):
                    calls.append(args[0]);return 200,{"choices":[{"message":{"content":"fixture"}}],"usage":bad}
                with self.assertRaises(llm.LLMError):
                    llm.route_and_call("primary","s","u",{"opencode-go":"test","openrouter-free":"test"},opener=call,
                                       gate=gate,project="PROJ-PI-AGENT",task=task,agent="fixture")
                self.assertEqual(len(calls),1)
                self.assertEqual(next(iter(gate._load()["requests"].values()))["status"],"uncertain")
                self.assertGreater(gate.budget.status()["usage"]["global"],0)

    def test_malformed_result_and_non_success_status_refuse(self):
        for status,result in [(200,{"usage":{"total_tokens":1}}),(200,{"choices":[{"message":{"content":[1]}}],"usage":{"total_tokens":1}}),
                              (500,{"choices":[{"message":{"content":"fake"}}],"usage":{"total_tokens":1}})]:
            with self.subTest(status=status,result=result):
                calls=[]
                def call(*args): calls.append(args[0]);return status,result
                with self.assertRaises(llm.LLMError): self.route(call)
                self.assertEqual(len(calls),1)
        self.assertTrue(all(r["status"]=="uncertain" for r in self.gate._load()["requests"].values()))

    def test_explicit_quota_fallback_and_model_labels(self):
        calls=[]
        def call(url,*args):
            calls.append(url)
            if len(calls)==1:return 429,{"error":"PRIVATE_QUOTA_BODY"}
            return 200,{"model":"reported-unverified","choices":[{"message":{"content":"fixture"}}],"usage":{"total_tokens":3}}
        result=self.route(call)
        self.assertEqual(len(calls),2)
        self.assertEqual(result["provider"],"openrouter-free")
        self.assertEqual(result["model"],"openrouter/free")
        self.assertEqual(result["reported_model"],"reported-unverified")
        self.assertNotIn("PRIVATE_QUOTA_BODY",repr(result))

    def test_prior_contradictory_settlement_cannot_return_success(self):
        calls=[]
        def call(url,*args):
            calls.append(url)
            req=next(iter(self.gate._load()["requests"]))
            self.gate.settle(req,usage={"total_tokens":1})
            return 200,{"choices":[{"message":{"content":"fixture"}}],"usage":{"total_tokens":9}}
        with self.assertRaises(llm.LLMError): self.route(call)
        self.assertEqual(len(calls),1)
        self.assertEqual(self.gate.budget.status()["usage"]["global"],1)

    def test_reported_overrun_is_charged_without_returning_success(self):
        calls=[]
        def call(url,*args):
            calls.append(url)
            return 200,{"choices":[{"message":{"content":"fixture"}}],"usage":{"total_tokens":5000}}
        with self.assertRaises(llm.LLMError): self.route(call)
        self.assertEqual(len(calls),1)
        self.assertEqual(self.gate.budget.status()["usage"]["global"],5000)
        self.assertTrue(self.gate.budget.status()["emergency_stop"])
