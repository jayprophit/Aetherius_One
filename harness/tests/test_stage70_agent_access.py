"""Stage 70: autonomous agent access to remote terminal and browser capabilities."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import capability_registry as cr


class AgentAccessRegistryTests(unittest.TestCase):
    def test_remote_terminal_and_browser_available_in_registry(self):
        reg = cr.default_registry()
        inv = reg.inventory()
        names = {t["name"]: t for t in inv["tools"]}
        self.assertIn("remote_terminal_isolated", names)
        self.assertEqual(names["remote_terminal_isolated"]["status"], "available")
        self.assertEqual(names["remote_terminal_isolated"]["security_classification"], "remote_isolated")
        self.assertIn("browser_webkit_control", names)
        self.assertEqual(names["browser_webkit_control"]["environments"], ["pi_app_browser"])
        d = reg.request("remote_terminal_isolated", "github_actions_isolated_container", ["terminal.execute"], untrusted=True)
        self.assertEqual(d["backend"].split()[0], "extensions/remote_terminal.ts")
        with self.assertRaises(cr.CapabilityError):
            reg.request("browser_webkit_control", "pi_app_browser", ["wrong.permission"])

    def test_extension_and_workflow_have_isolation_and_no_credential_leak(self):
        ext = (ROOT / "extensions/remote_terminal.ts").read_text()
        wf = (ROOT / ".github/workflows/remote-terminal.yml").read_text()
        self.assertIn("workflows/remote-terminal.yml/dispatches", ext)
        self.assertIn("remote-terminal-result", ext)
        self.assertIn("--network none", wf)
        self.assertIn("--read-only", wf)
        self.assertIn("python:3.12-slim@sha256:", wf)
        self.assertIn("materialize_repo", wf)
        self.assertNotIn("${{ secrets.", wf)
        self.assertNotIn("OPENCODE_GO_API_KEY", wf)
        self.assertNotIn("print(token", ext)
        self.assertNotIn("console.log(token", ext)


if __name__ == "__main__":
    unittest.main()
