import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import mcp_client, sandbox
from web import app

class TestMCPClient(unittest.TestCase):
    def test_endpoint_policy_and_mock_transport(self):
        with self.assertRaises(mcp_client.MCPClientError):
            mcp_client.MCPHttpClient("http://example.com/mcp")
        with self.assertRaises(mcp_client.MCPClientError):
            mcp_client.MCPHttpClient("https://127.0.0.1/mcp")
        calls = []
        def transport(url, headers, body, timeout):
            msg = json.loads(body.decode()); calls.append(msg)
            if msg["method"] == "initialize": return 200, json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {"protocolVersion": "2025-03-26"}})
            if msg["method"] == "tools/list": return 200, json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {"tools": [{"name": "read", "description": "read", "inputSchema": {"type": "object"}}]}})
            return 200, json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {"ok": True}})
        c = mcp_client.MCPHttpClient("https://example.com/mcp", transport=transport)
        self.assertEqual(c.initialize()["protocolVersion"], "2025-03-26")
        tools = c.tools_list(); self.assertEqual(tools[0]["name"], "read")
        with self.assertRaises(mcp_client.MCPClientError):
            c.call_tool("read", {})
        sb = sandbox.ToolSandbox(allowed_permissions=["read_file"])
        sb.register("read", lambda a: {"data": a.get("x", "")}, ["read_file"])
        c2 = mcp_client.MCPHttpClient("https://example.com/mcp", transport=transport, sandbox=sb)
        self.assertEqual(c2.call_tool("read", {"x": "hi"}), {"data": "hi"})

class TestWebControlPlane(unittest.TestCase):
    def test_interactive_app_and_state_endpoints(self):
        with tempfile.TemporaryDirectory() as td:
            json.dump({"tasks": {"TASK-0001": {"id": "TASK-0001", "status": "verified"}}}, open(os.path.join(td, "tasks.json"), "w"))
            st, ct, body = app.route("GET", "/app", td)
            self.assertEqual(st, 200); self.assertIn("Aetherius ONE", body); self.assertIn("fetch", body)
            st, ct, body = app.route("GET", "/api/tasks", td)
            self.assertEqual(st, 200); self.assertIn("TASK-0001", body)
            st, ct, body = app.route("GET", "/api/projects", td)
            self.assertEqual(st, 200); self.assertIn("items", body)

if __name__ == "__main__":
    unittest.main()
