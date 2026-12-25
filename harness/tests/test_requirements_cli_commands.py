import contextlib, io, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import cli
from harness.requirements_engine import RequirementsEngine
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
class TestRequirementCommands(unittest.TestCase):
    def test_req_status_and_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            st=os.path.join(td,"state"); eng=RequirementsEngine(REPO, st); eng.ingest()
            buf=io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc=cli.main(["--root", td, "req-status", "--req-state", st])
            self.assertEqual(rc, 0); self.assertIn("620", buf.getvalue())
            buf=io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc=cli.main(["--root", td, "req-evidence", "INF-064", "--req-state", st])
            self.assertEqual(rc, 0); self.assertIn("INF-064", buf.getvalue())
if __name__ == "__main__": unittest.main()
