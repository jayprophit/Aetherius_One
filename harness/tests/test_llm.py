import os, sys, unittest, tempfile
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import llm, projects
from harness.tasks import TaskBoard
from harness.provider_gate import ProviderGate

OK = lambda url, headers, body, timeout: (200, {"model": "m", "choices": [{"message": {"content": "hello"}}], "usage": {"total_tokens": 3}})

class TestLLM(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=self.tmp.name
        projects.ProjectRegistry(self.root).seed_defaults(); self.task=TaskBoard(self.root).create("llm test")["id"]
        self.gate=ProviderGate(self.root)
    def route(self,*args,**kw):
        return llm.route_and_call(*args,gate=self.gate,project="PROJ-PI-AGENT",task=self.task,agent="researcher",**kw)
    def test_primary_route_uses_go_and_sends_session_header(self):
        seen = {}
        def op(url, headers, body, timeout):
            seen["url"] = url; seen["h"] = headers
            return OK(url, headers, body, timeout)
        r = self.route("primary", "s", "u", {"opencode-go": "k"}, opener=op)
        self.assertEqual(r["provider"], "opencode-go"); self.assertEqual(r["text"], "hello")
        self.assertIn("/inference/go/openai/v1/chat/completions", seen["url"]); self.assertIn("x-opencode-session", seen["h"])
        self.assertEqual(seen["h"]["Authorization"], "Bearer k")

    def test_advanced_uses_pro_model(self):
        import json
        bodies = []
        def op(url, headers, body, timeout):
            bodies.append(json.loads(body.decode())); return OK(url, headers, body, timeout)
        self.route("advanced", "s", "u", {"opencode-go": "k"}, opener=op)
        self.assertEqual(bodies[0]["model"], "deepseek-v4-pro")

    def test_quota_falls_back_to_free_only(self):
        calls = []
        def op(url, headers, body, timeout):
            calls.append(url)
            if "opencode.ai" in url:
                raise llm.LLMError("go HTTP 429", status=429, quota=True)
            return OK(url, headers, body, timeout)
        r = self.route("primary", "s", "u", {"opencode-go": "k", "openrouter-free": "k2"}, opener=op)
        self.assertEqual(r["provider"], "openrouter-free"); self.assertEqual(len(calls), 2)

    def test_no_keys_reports_errors_never_invents(self):
        with self.assertRaises(llm.LLMError): self.route("primary", "s", "u", {})

    def test_unknown_cost_openrouter_model_rejected(self):
        from harness.providers import is_zero_cost, ProviderRegistry
        self.assertTrue(is_zero_cost("openrouter/free")); self.assertTrue(is_zero_cost("x/y:free"))
        self.assertFalse(is_zero_cost("openrouter/auto")); self.assertFalse(is_zero_cost("anthropic/claude-paid")); self.assertFalse(is_zero_cost(""))
        def op(*a): raise AssertionError("must not call network for unknown-cost model")
        with self.assertRaises(llm.LLMError) as cm:
            llm.chat("openrouter-free", "anthropic/claude-paid", "k", "s", "u", opener=op, gate=self.gate, authorisation={})
        self.assertIn("unknown-cost", str(cm.exception))
        reg = ProviderRegistry(providers=[{"id": "openrouter-free", "tier": "free", "paid": False, "in_subscription": False, "models": {"primary": "vendor/unknown-model"}, "caps": ["text"]}])
        self.assertEqual(reg.candidates(tier="free"), [])
