"""Stage 69: remote terminal contract, browser evidence and delivery verification."""
import base64
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import remote_terminal as rt
from harness import browser_automation as ba


class RemoteTerminalTests(unittest.TestCase):
    def test_encode_bounds_and_workflow_isolation(self):
        p = rt.dispatch_payload("main", "python3 -c 'print(1)'", 15)
        self.assertEqual(p["ref"], "main")
        self.assertEqual(p["inputs"]["timeout_seconds"], "15")
        decoded = base64.b64decode(p["inputs"]["command_b64"]).decode()
        self.assertEqual(decoded, "python3 -c 'print(1)'")
        with self.assertRaises(rt.RemoteTerminalError):
            rt.encode_command("")
        with self.assertRaises(rt.RemoteTerminalError):
            rt.encode_command("x" * 10001)
        with self.assertRaises(rt.RemoteTerminalError):
            rt.encode_command("echo hi", 0)
        with self.assertRaises(rt.RemoteTerminalError):
            rt.encode_command("echo hi", 121)
        wf = (ROOT / ".github/workflows/remote-terminal.yml").read_text()
        self.assertIn("workflow_dispatch", wf)
        for marker in ("--network none", "--read-only", "--memory 512m", "--cpus 1", "--pids-limit",
                       "timeout \"$TIMEOUT_SECONDS\"", "credentials_passed"):
            self.assertIn(marker, wf)
        self.assertNotIn("${{ secrets.", wf)
        self.assertNotIn("OPENCODE_GO_API_KEY", wf)
        # decoded command input is not interpolated directly into a shell run line
        for line in wf.splitlines():
            if "COMMAND_B64" in line:
                self.assertTrue(line.strip().startswith("COMMAND_B64:") or "os.environ" in line or "b64decode" in line)

    def test_result_parsing_requires_isolation_evidence(self):
        good = {"schema": "aetherius.remote-terminal-result/v1", "exit_code": 0, "timed_out": False,
                "stdout_tail": "ok", "stderr_tail": "", "stdout_sha256": "sha256:" + "0" * 64,
                "stderr_sha256": "sha256:" + "0" * 64,
                "isolation": {"container": True, "network": "none", "read_only_root": True, "credentials_passed": False}}
        self.assertEqual(rt.parse_result(good)["exit_code"], 0)
        for bad in [
            {**good, "schema": "wrong"},
            {**good, "isolation": {**good["isolation"], "network": "open"}},
            {**good, "isolation": {**good["isolation"], "container": False}},
            {**good, "isolation": {**good["isolation"], "credentials_passed": True}},
        ]:
            with self.assertRaises(rt.RemoteTerminalError):
                rt.parse_result(bad)


class BrowserEvidenceTests(unittest.TestCase):
    def test_recorder_replay_and_exactly_once_verification(self):
        rec = ba.BrowserEvidenceRecorder("stage69-browser-001")
        rec.record("navigate", url="https://example.test/page1", result_digest="sha256:" + "a" * 64)
        rec.record("snapshot", url="https://example.test/page1", result_digest="sha256:" + "b" * 64)
        rec.record("click", url="https://example.test/page1", target="next", detail={"ref": "e12"})
        rec.record("type", url="https://example.test/page2", target="input#name")
        rec.record("select", url="https://example.test/page2", target="select#choice")
        rec.record("screenshot", url="https://example.test/page2")
        rec.add_screenshot("page2", sha256="sha256:" + "c" * 64, url="https://example.test/page2")
        ev = rec.export()
        self.assertEqual(ev["action_count"], 6)
        self.assertEqual(len(ba.replay_log(ev)), 6)
        self.assertTrue(ev["evidence_digest"].startswith("sha256:"))
        pages = [
            {"url": "https://example.test/page1", "records": [{"id": "R1"}, {"id": "R2"}]},
            {"url": "https://example.test/page2", "records": [{"id": "R3"}, {"id": "R4"}]},
            {"url": "https://example.test/page3", "records": [{"id": "R5"}, {"id": "R6"}]},
        ]
        v = ba.verify_exactly_once(["R1", "R2", "R3", "R4", "R5", "R6"], pages)
        self.assertTrue(v["complete"])
        self.assertEqual(v["observed_unique"], 6)
        bad = ba.verify_exactly_once(["R1", "R2", "R3"], [{"records": [{"id": "R1"}, {"id": "R1"}]}, {"records": [{"id": "R2"}]}])
        self.assertFalse(bad["complete"])
        self.assertTrue(bad["duplicates"])
        self.assertEqual(bad["missing"], ["R3"])


if __name__ == "__main__":
    unittest.main()
