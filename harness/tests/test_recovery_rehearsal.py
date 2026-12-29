"""Actual archive creation, destruction, recovery and replay through operator CLI."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from harness import vault
from harness import implementation_executor as ie
from harness.local_json_state import canonical
from harness.tests.test_stage64_closed_loop import make_task

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/recovery_rehearsal.py"


class ExecutionRecoveryRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.source = self.root / "programme"
        self.store = self.source / "evidence"
        workspace = self.root / "workspace"
        (workspace / "src").mkdir(parents=True)
        (workspace / "tests").mkdir()
        (workspace / "src/app.py").write_text("PRIVATE REHEARSAL FIXTURE")
        self.task = "CL-RECOVERY"
        ex = ie.ImplementationExecutor(self.store, workspace, make_task(task_id=self.task))
        ex.execute_tool({"worker_id": "W-1", "task_id": self.task, "tool": "read_file",
                         "args": {"path": "src/app.py"}})
        self.output_digest = ex.finish("local finished")["output_digest"]
        self.archive = self.root / "backup.a1bk"
        self.phrase = "synthetic rehearsal fixture"
        self.archive_digest = "sha256:" + vault.create_backup(
            self.source, self.archive, self.phrase)["sha256_of_archive"]
        (self.root / "scratch").mkdir()

    def cli(self, *, archive=None, archive_digest=None, output_digest=None, task=None, phrase=None):
        env = dict(os.environ, TMPDIR=str(self.root / "scratch"), TEMP=str(self.root / "scratch"),
                   TMP=str(self.root / "scratch"))
        proc = subprocess.run(
            [sys.executable, str(CLI), str(archive or self.archive), task or self.task,
             archive_digest or self.archive_digest, output_digest or self.output_digest],
            input=(self.phrase if phrase is None else phrase) + "\n",
            capture_output=True, text=True, env=env, timeout=30)
        # Both success and failure must remove temporary plaintext restoration.
        self.assertEqual(list((self.root / "scratch").iterdir()), [])
        self.assertNotIn(self.phrase, proc.stdout + proc.stderr)
        self.assertNotIn("PRIVATE REHEARSAL FIXTURE", proc.stdout + proc.stderr)
        return proc.returncode, json.loads(proc.stdout)

    def assert_refused(self, **kwargs):
        rc, out = self.cli(**kwargs)
        self.assertNotEqual(rc, 0, out)
        self.assertFalse(out["ok"])
        self.assertNotIn("rehearsal", out)

    def test_actual_recovery_after_original_evidence_destroyed(self):
        expected = ie.replay_completed_execution(self.store, self.task)
        original_archive = self.archive.read_bytes()
        shutil.rmtree(self.source)
        rc, out = self.cli()
        self.assertEqual(rc, 0, out)
        report = out["rehearsal"]
        self.assertTrue(report["restore_verified"])
        self.assertFalse(report["tools_reexecuted"])
        self.assertFalse(report["independent_acceptance"])
        self.assertEqual(report["archive_digest"], self.archive_digest)
        self.assertEqual(report["output_digest"], self.output_digest)
        self.assertEqual(report["journal_sha256"], expected["journal_sha256"])
        self.assertEqual(report["replayed_tool_steps"], 1)
        self.assertEqual(report["rehearsal_digest"], "sha256:" + hashlib.sha256(canonical(
            {k: v for k, v in report.items() if k != "rehearsal_digest"})).hexdigest())
        self.assertFalse(self.source.exists())
        self.assertEqual(self.archive.read_bytes(), original_archive)
        self.assertNotIn("src/app.py", json.dumps(out))
        self.assertEqual(self.cli()[1], out)

    def test_authentic_incomplete_archive_is_not_task_recovery(self):
        other = self.root / "other"
        (other / "state").mkdir(parents=True)
        (other / "state" / "other.json").write_text("{}")
        archive = self.root / "incomplete.a1bk"
        result = vault.create_backup(other, archive, self.phrase)
        self.assertEqual(vault.verify_archive(archive, self.phrase)["verified_files"], 1)
        self.assert_refused(archive=archive, archive_digest="sha256:" + result["sha256_of_archive"])

    def test_wrong_prior_archive_or_output_receipt_refused(self):
        self.assert_refused(archive_digest="sha256:" + "0" * 64)
        self.assert_refused(output_digest="sha256:" + "1" * 64)
        self.assert_refused(archive_digest="not-a-digest")
        self.assert_refused(task="CL-OTHER")

    def test_tampered_archive_even_with_rehashed_receipt_refused(self):
        raw = self.archive.read_bytes()
        self.archive.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        self.assert_refused()
        self.assert_refused(archive_digest="sha256:" + hashlib.sha256(self.archive.read_bytes()).hexdigest())

    def test_wrong_passphrase_refused(self):
        self.assert_refused(phrase="wrong fixture passphrase")

    def test_authentic_backup_with_corrupt_journal_refused(self):
        journal = self.store / "checkpoints" / (self.task + ".jsonl")
        journal.write_bytes(journal.read_bytes()[:-1])
        archive = self.root / "corrupt.a1bk"
        other = vault.create_backup(self.source, archive, self.phrase)
        self.assertGreater(vault.verify_archive(archive, self.phrase)["verified_files"], 0)
        self.assert_refused(archive=archive, archive_digest="sha256:" + other["sha256_of_archive"])

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "POSIX symlink fixture")
    def test_symlink_archive_path_refused(self):
        alias = self.root / "alias.a1bk"
        alias.symlink_to(self.archive)
        self.assert_refused(archive=alias)
        self.assertTrue(self.archive.exists())

    def test_recovered_real_process_receipt(self):
        from harness.tests.test_authoritative_process_receipt import AuthoritativeProcessReceiptTests
        fixture = AuthoritativeProcessReceiptTests(methodName="test_actual_success_is_bound_to_raw_result_and_replay")
        try:
            fixture.setUp()
            fixture.patch("VALUE = 1", "VALUE = 2")
            rc, observed = fixture.apply("run_tests", {"target": "tests/test_app.py"})
            self.assertEqual(rc, 0, observed)
            prior = observed["observation"]["observation"]["process_receipt"]["receipt_digest"]
            rc, finished = fixture.cli("finish", fixture.state, fixture.payload({"summary": "actual process"}))
            self.assertEqual(rc, 0, finished)
            replacement = self.root / "process-programme"
            replacement.mkdir()
            shutil.copytree(fixture.store, replacement / "evidence")
            archive = self.root / "process.a1bk"
            other = vault.create_backup(replacement, archive, self.phrase)
            shutil.rmtree(replacement)
            rc, out = self.cli(archive=archive, archive_digest="sha256:" + other["sha256_of_archive"],
                               task=fixture.task_id, output_digest=finished["summary"]["output_digest"])
            self.assertEqual(rc, 0, out)
            self.assertEqual(out["rehearsal"]["process_receipt_digests"], [prior])
        finally:
            fixture.doCleanups()


    def test_native_crlf_passphrase_pipe_preserves_exact_text(self):
        proc = subprocess.run([sys.executable, str(CLI), str(self.archive), self.task,
                               self.archive_digest, self.output_digest],
                              input=(self.phrase + "\r\n").encode("utf-8"),
                              capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertTrue(json.loads(proc.stdout)["rehearsal"]["restore_verified"])
        self.assertTrue(self.source.exists())
