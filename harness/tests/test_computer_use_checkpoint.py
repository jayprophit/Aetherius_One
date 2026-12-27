"""Checkpoint/resume contract for persistent computer-use sessions."""
import os, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.computer_use_session import load_checkpoint, save_checkpoint

class CheckpointTests(unittest.TestCase):
    def test_save_and_resume_skips_completed_prefix(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "checkpoint.json"; actions = [{"action":"click","x":1,"y":2},{"action":"type","text":"x"}]
            self.assertEqual(load_checkpoint(p, actions), 0)
            save_checkpoint(p, actions, 1, [{"ok": True}])
            self.assertEqual(load_checkpoint(p, actions), 1)
            self.assertEqual(oct(os.stat(p).st_mode & 0o777), "0o600")
            save_checkpoint(p, actions, 2, [{"ok": True}, {"ok": True}])
            self.assertEqual(load_checkpoint(p, actions), 2)
    def test_mismatched_plan_refuses_resume(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "checkpoint.json"; save_checkpoint(p, [{"action":"click"}], 1, [1])
            with self.assertRaises(ValueError):
                load_checkpoint(p, [{"action":"type","text":"changed"}])
    def test_corrupt_checkpoint_falls_back_to_start(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "checkpoint.json"; p.write_text("not json")
            self.assertEqual(load_checkpoint(p, [{"action":"wait"}]), 0)

if __name__ == "__main__": unittest.main()
