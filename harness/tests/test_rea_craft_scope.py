"""Source confinement and specification-bound planning regressions."""
import tempfile
import unittest
from pathlib import Path

from harness import rea, craft
from harness.tasks import TaskBoard


class REAScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "authorized"
        self.root.mkdir()
        (self.root / "module.py").write_text("def safe(): return 1\n")
        (self.root / "README.md").write_text("# Demo\nA safe description\n")

    def test_symlink_and_protected_file_not_read(self):
        outsider = self.base / "outside.py"
        outsider.write_text('def outside_private_marker(): pass\n')
        try:
            (self.root / "linked.py").symlink_to(outsider)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        (self.root / "credentials.py").write_text("def hidden_credential_marker(): pass\n")
        secret = self.root / "secrets"
        secret.mkdir()
        (secret / "module.py").write_text("def hidden_folder_marker(): pass\n")
        state = rea.inspect(self.root)
        self.assertEqual([m["path"] for m in state["python"]], ["module.py"])
        self.assertNotIn("outside_private_marker", str(state))
        self.assertNotIn("hidden_credential_marker", str(state))
        self.assertNotIn("hidden_folder_marker", str(state))

    def test_readme_symlink_refused(self):
        (self.root / "README.md").unlink()
        outside = self.base / "README.md"
        outside.write_text("private_readme_marker\n")
        try:
            (self.root / "README.md").symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        state = rea.inspect(self.root)
        self.assertFalse(state["documentation"]["readme_present"])
        self.assertNotIn("private_readme_marker", str(state))

    def test_size_bound_and_secret_redaction(self):
        (self.root / "huge.py").write_text("x = 1\n" + "a" * 500_000)
        (self.root / "README.md").write_text("token = sk-" + "a" * 24 + "\n")
        state = rea.inspect(self.root)
        self.assertNotIn("huge.py", [m["path"] for m in state["python"]])
        self.assertIn("REDACTED", state["documentation"]["summary"]["value"])
        self.assertNotIn("sk-" + "a" * 24, str(state))
        self.assertGreaterEqual(state["inventory"]["excluded_files"], 1)

    def test_same_size_source_changes_change_inventory_digest(self):
        first = rea.inspect(self.root)
        (self.root / "module.py").write_text("def safe(): return 2\n")
        second = rea.inspect(self.root)
        self.assertNotEqual(first["inventory"]["source_digest"], second["inventory"]["source_digest"])

    def test_output_symlink_not_overwritten(self):
        target = self.base / "outside.md"
        target.write_text("untouched")
        out = self.root / "spec.md"
        try:
            out.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            rea.write_spec(self.root, out)
        self.assertEqual(target.read_text(), "untouched")


class CraftScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.board = TaskBoard(self.tmp.name)
        self.spec = {"schema": "rea.spec/v1", "target": "demo",
                     "inspected_at": "time-one", "languages": {"Python": 2}, "source_digest": "fixture-one"}

    def test_timestamp_only_reinspection_reuses_exact_plan(self):
        first = craft.plan_from_spec(self.board, self.spec)
        second = craft.plan_from_spec(self.board, dict(self.spec, inspected_at="time-two"))
        self.assertEqual(first["spec_digest"], second["spec_digest"])
        self.assertEqual(first["parent"], second["parent"])
        self.assertEqual(first["steps"], second["steps"])
        self.assertEqual(len(self.board.list()), 6)

    def test_changed_source_spec_is_conflict_not_false_reuse(self):
        first = craft.plan_from_spec(self.board, self.spec)
        with self.assertRaises(craft.CraftError):
            craft.plan_from_spec(self.board, dict(self.spec, source_digest="fixture-two"))
        self.assertEqual(len(self.board.list()), 6)
        self.assertEqual(self.board.get(first["parent"])["status"], "queued")

    def test_legacy_unbound_plan_needs_reconciliation(self):
        self.board.create("legacy", client_key="craft:demo:parent")
        with self.assertRaises(craft.CraftError):
            craft.plan_from_spec(self.board, self.spec)
        self.assertEqual(len(self.board.list()), 1)

    def test_changed_agent_refused(self):
        craft.plan_from_spec(self.board, self.spec)
        with self.assertRaises(craft.CraftError):
            craft.plan_from_spec(self.board, self.spec, parent_agent="different")
        self.assertEqual(len(self.board.list()), 6)
