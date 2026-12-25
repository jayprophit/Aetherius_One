import os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import projects, provider_gate, provider_stream
from harness.tasks import TaskBoard

class TestProviderStream(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.st = os.path.join(self.tmp.name, "state"); os.makedirs(self.st)
        projects.ProjectRegistry(self.st).register({"id": "PROJ-STREAM", "name": "stream", "access_mode": "local-synthetic", "pending_verification": False})
        self.task = TaskBoard(self.st).create("stream task")
        self.gate = provider_gate.ProviderGate(self.st, owner_key="owner-key")

    def auth(self, user="hello"):
        return self.gate.authorise("PROJ-STREAM", self.task["id"], "agent", "opencode-go", "deepseek-v4.1-flash",
                                   "system", user, max_output=50, ttl=60)

    def test_gated_stream_success_and_settlement(self):
        a = self.auth()
        def transport(reqid):
            yield {"text": "hel"}
            yield {"text": "lo", "done": True, "usage": {"total_tokens": 4}}
        out = provider_stream.run_gated_stream(self.gate, a, project="PROJ-STREAM", task=self.task["id"], agent="agent",
                                               provider="opencode-go", model="deepseek-v4.1-flash", system="system",
                                               user="hello", max_output=50, transport=transport,
                                               max_output_chars=100, max_tokens=10)
        self.assertTrue(out["settled"]); self.assertEqual(out["usage"]["total_tokens"], 4)
        self.assertEqual(self.gate.budget.status()["usage"]["global"], 4)
        # one-use authorisation cannot be replayed
        with self.assertRaises(provider_stream.ProviderStreamError):
            provider_stream.run_gated_stream(self.gate, a, project="PROJ-STREAM", task=self.task["id"], agent="agent",
                                             provider="opencode-go", model="deepseek-v4.1-flash", system="system",
                                             user="hello", max_output=50, transport=transport)

    def test_stream_failure_settles_conservatively(self):
        a = self.auth("fail")
        def bad(reqid):
            yield {"text": "x"}
            raise RuntimeError("network broke")
        with self.assertRaises(provider_stream.ProviderStreamError):
            provider_stream.run_gated_stream(self.gate, a, project="PROJ-STREAM", task=self.task["id"], agent="agent",
                                             provider="opencode-go", model="deepseek-v4.1-flash", system="system",
                                             user="fail", max_output=50, transport=bad)
        st = self.gate.budget.status()
        self.assertGreater(st["usage"]["global"], 0)

if __name__ == "__main__":
    unittest.main()
