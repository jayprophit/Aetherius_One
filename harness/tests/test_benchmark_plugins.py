import os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import benchmark, plugins

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

class TestBenchmark(unittest.TestCase):
    def test_benchmark_runs_and_reports_all_dimensions(self):
        r = benchmark.evaluate(REPO)
        self.assertEqual(r["schema"], "aetherius-benchmark/v1")
        self.assertEqual(len(r["dimensions"]), len(benchmark.DIMENSIONS))
        self.assertGreaterEqual(r["weighted_average"], 0.0)
        self.assertLessEqual(r["weighted_average"], 5.0)
        keys = {d["key"] for d in r["dimensions"]}
        self.assertIn("durable_workflows", keys)
        self.assertIn("worker_isolation", keys)
        md = benchmark.render_markdown(r)
        self.assertIn("Weighted average", md)

class TestPlugins(unittest.TestCase):
    def manifest(self, **over):
        m = {"schema": "plugin-manifest/v1", "name": "demo.plugin", "version": "1.2.0",
             "description": "Bounded demo plugin manifest", "transport": "mcp-stdio",
             "entrypoint": "bin/server.py", "permissions": ["read_file", "run_tests"],
             "sandbox_required": True, "tools": [{"name": "demo_tool", "description": "demo",
                                                  "input_schema": {"type": "object"}}]}
        m.update(over); return m

    def test_manifest_validation_rejects_unsafe_manifests(self):
        self.assertTrue(plugins.validate_manifest(self.manifest())["ok"])
        bads = [
            self.manifest(permissions=["all"]),
            self.manifest(permissions=["*"]),
            self.manifest(permissions=["none", "read_file"]),
            self.manifest(entrypoint="/etc/passwd"),
            self.manifest(entrypoint="../escape"),
            self.manifest(transport="shell"),
            self.manifest(tools=[]),
            self.manifest(tools=[{"name": "x", "description": "x", "input_schema": {}, "extra": 1}]),
            self.manifest(description=""),
            self.manifest(secrets={"token": "x"}),
            self.manifest(description="sk-" + "a" * 24),
        ]
        for m in bads:
            self.assertFalse(plugins.validate_manifest(m)["ok"], m)
        self.assertFalse(plugins.capabilities()["plugin_execution"])

    def test_registry_register_idempotent_list_disable(self):
        with tempfile.TemporaryDirectory() as td:
            reg = plugins.PluginRegistry(td)
            a = reg.register(self.manifest())
            self.assertFalse(a["idempotent"])
            b = reg.register(self.manifest())
            self.assertTrue(b["idempotent"])
            self.assertEqual(len(reg.list()), 1)
            self.assertEqual(reg.get("demo.plugin@1.2.0")["state"], "registered")
            d = reg.disable("demo.plugin@1.2.0", reason="test")
            self.assertEqual(d["state"], "disabled")
            self.assertEqual(reg.list(state="disabled")[0]["key"], "demo.plugin@1.2.0")
            with self.assertRaises(plugins.PluginError):
                reg.register(self.manifest(permissions=["unrestricted"]))

if __name__ == "__main__":
    unittest.main()
