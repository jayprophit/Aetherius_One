"""Unit contracts for native virtual-display computer-use adapter."""
import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from tools.computer_use_adapter import VirtualDisplayAdapter, ComputerUseError, CLASSIFICATION

class FakeResult:
    def __init__(self): self.returncode = 0; self.stdout = ""; self.stderr = ""
class FakeRunner:
    def __init__(self): self.calls = []
    def __call__(self, argv, timeout=20):
        self.calls.append(argv); return FakeResult()

class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory(); self.runner = FakeRunner()
        self.ad = VirtualDisplayAdapter(":99", os.path.join(self.td.name, "audit.jsonl"), runner=self.runner)
    def tearDown(self): self.td.cleanup()
    def test_actions_are_argv_only_and_audited(self):
        r = self.ad.execute({"action": "click", "x": 200, "y": 200})
        self.assertTrue(r["ok"])
        self.assertIn(["xdotool", "mousemove", "--sync", "200", "200"], self.runner.calls)
        self.assertIn(["xdotool", "click", "1"], self.runner.calls)
        self.assertTrue(self.ad.execute({"action": "type", "text": "qualification"})["ok"])
        self.assertTrue(self.ad.execute({"action": "key", "key": "Return"})["ok"])
        self.assertTrue(Path(self.ad.audit_path).exists())
        self.assertIn(CLASSIFICATION, Path(self.ad.audit_path).read_text())
    def test_invalid_and_unsafe_inputs_rejected(self):
        # shell metacharacters are data, passed as one argv element (never shell-evaluated)
        self.assertTrue(self.ad.execute({"action": "type", "text": "a; rm -rf /"})["ok"])
        self.assertIn("a; rm -rf /", self.runner.calls[-1])
        self.assertFalse(self.ad.execute({"action": "type", "text": "bad\nline"})["ok"])
        self.assertFalse(self.ad.execute({"action": "key", "key": "a;b"})["ok"])
        self.assertFalse(self.ad.execute({"action": "click", "x": 1, "y": 2, "button": 9})["ok"])
        self.assertFalse(self.ad.execute({"action": "scroll", "steps": 50})["ok"])
        self.assertFalse(self.ad.execute({"action": "unknown"})["ok"])
    def test_missing_display_is_refused(self):
        with self.assertRaises(ComputerUseError):
            VirtualDisplayAdapter("", os.path.join(self.td.name, "a.jsonl"), runner=self.runner)

if __name__ == "__main__":
    unittest.main()
