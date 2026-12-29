"""Actual selective, receipt-bound, portable completed engineering evidence."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from harness import vault
from harness import implementation_executor as ie
from harness.local_json_state import canonical
from harness.portable_evidence import import_execution_evidence, PortabilityError
from harness.tests.test_stage64_closed_loop import make_task

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/portable_evidence.py"
REPLAY = ROOT / "tools/live_implementation_cli.py"


class PortableEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.source = self.root / "program"
        self.store = self.source / "evidence"
        (self.source / "state").mkdir(parents=True)
        (self.source / "state" / "unrelated.json").write_text("UNRELATED PRIVATE STATE")
        self.workspace = self.root / "workspace"
        (self.workspace / "src").mkdir(parents=True)
        (self.workspace / "tests").mkdir()
        (self.workspace / "src/app.py").write_text("PRIVATE PORTABILITY FIXTURE")
        self.task = "CL-PORTABLE-ONE"
        self.other = "CL-PORTABLE-TWO"
        self.output = self.complete(self.task)
        self.complete(self.other)
        self.archive = self.root / "backup.a1bk"
        self.phrase = "synthetic portable evidence phrase"
        self.digest = "sha256:" + vault.create_backup(
            self.source, self.archive, self.phrase)["sha256_of_archive"]
        self.destination = self.root / "fresh"
        (self.root / "scratch").mkdir()

    def complete(self, task):
        ex = ie.ImplementationExecutor(self.store, self.workspace, make_task(task_id=task))
        ex.execute_tool({"worker_id": "W-1", "task_id": task, "tool": "read_file",
                         "args": {"path": "src/app.py"}})
        return ex.finish("fixture complete")["output_digest"]

    def cli(self, *, destination=None, archive=None, digest=None, output=None, task=None, phrase=None):
        env = dict(os.environ, TMPDIR=str(self.root / "scratch"), TEMP=str(self.root / "scratch"),
                   TMP=str(self.root / "scratch"))
        result = subprocess.run([sys.executable, str(CLI), str(archive or self.archive),
                                 str(destination or self.destination), task or self.task,
                                 digest or self.digest, output or self.output],
                                input=(self.phrase if phrase is None else phrase) + "\n",
                                capture_output=True, text=True, env=env, timeout=30)
        for private in (self.phrase, "PRIVATE PORTABILITY FIXTURE", "UNRELATED PRIVATE STATE", "src/app.py"):
            self.assertNotIn(private, result.stdout + result.stderr)
        return result.returncode, json.loads(result.stdout)

    def refused(self, **kwargs):
        rc, result = self.cli(**kwargs)
        self.assertNotEqual(rc, 0, result)
        self.assertFalse(result["ok"])
        self.assertNotIn("import", result)
        self.assertFalse(self.destination.exists())
        self.assertEqual(list((self.root / "scratch").iterdir()), [])

    def test_selective_portable_recovery_exact_bytes_and_operator_replay(self):
        paths = {"journal": "checkpoints/" + self.task + ".jsonl",
                 "raw_response": "raw/" + self.task + ".json",
                 "record": "records/" + self.task + ".json"}
        expected = {name: (self.store / rel).read_bytes() for name, rel in paths.items()}
        old = ie.replay_completed_execution(self.store, self.task)
        archive_bytes = self.archive.read_bytes()
        shutil.rmtree(self.source)
        rc, result = self.cli()
        self.assertEqual(rc, 0, result)
        report = result["import"]
        self.assertTrue(report["fresh_destination_verified"])
        self.assertFalse(report["live_state_imported"])
        self.assertFalse(report["independent_acceptance"])
        self.assertFalse(report["tools_reexecuted"])
        self.assertEqual(report["artifact_count"], 3)
        self.assertEqual(set(p.relative_to(self.destination).as_posix()
                             for p in self.destination.rglob("*") if p.is_file()), set(paths.values()))
        self.assertEqual(report["artifact_sha256"], {
            name: "sha256:" + hashlib.sha256(data).hexdigest() for name, data in expected.items()})
        for name, path in paths.items():
            self.assertEqual((self.destination / path).read_bytes(), expected[name])
        self.assertEqual(report["import_digest"], "sha256:" + hashlib.sha256(canonical(
            {k: v for k, v in report.items() if k != "import_digest"})).hexdigest())
        proc = subprocess.run([sys.executable, str(REPLAY), "replay", str(self.destination), self.task, self.output],
                              text=True, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(json.loads(proc.stdout)["replay"], old)
        self.assertFalse(self.source.exists())
        self.assertEqual(self.archive.read_bytes(), archive_bytes)
        self.assertEqual(list((self.root / "scratch").iterdir()), [])

    def test_wrong_prior_archive_output_and_passphrase_leave_no_destination(self):
        self.refused(digest="sha256:" + "0"*64)
        self.refused(output="sha256:" + "1"*64)
        self.refused(phrase="wrong phrase")
        self.refused(task=self.other)

    def test_authentic_incomplete_or_corrupt_task_not_imported(self):
        journal = self.store / "checkpoints" / (self.task + ".jsonl")
        journal.unlink()
        arc = self.root / "incomplete.a1bk"
        d = "sha256:" + vault.create_backup(self.source, arc, self.phrase)["sha256_of_archive"]
        self.assertGreater(vault.verify_archive(arc, self.phrase)["verified_files"], 0)
        self.refused(archive=arc, digest=d)

    def test_existing_destination_never_modified_or_replaced(self):
        self.destination.mkdir()
        marker = self.destination / "keep.txt"
        marker.write_bytes(b"unrelated state")
        rc, out = self.cli()
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(marker.read_bytes(), b"unrelated state")
        self.assertEqual(list(self.destination.iterdir()), [marker])
        self.assertEqual(list((self.root / "scratch").iterdir()), [])

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "POSIX symlink fixture")
    def test_linked_destination_parent_and_archive_refused(self):
        target = self.root / "target"
        target.mkdir()
        alias = self.root / "alias"
        alias.symlink_to(target, target_is_directory=True)
        self.refused(destination=alias / "new")
        self.assertEqual(list(target.iterdir()), [])
        linked_archive = self.root / "alias.a1bk"
        linked_archive.symlink_to(self.archive)
        self.refused(archive=linked_archive)

    def test_competing_imports_never_overwrite_existing_store(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.cli(), range(2)))
        self.assertEqual(sorted(rc for rc, _ in results), [0, 2], results)
        self.assertEqual(ie.replay_completed_execution(self.destination, self.task)["output_digest"], self.output)
        self.assertEqual(list((self.root / "scratch").iterdir()), [])
        self.assertEqual(sum(p.is_file() for p in self.destination.rglob("*")), 3)

    def test_interrupted_publication_removes_only_fresh_output(self):
        from harness import portable_evidence as pe
        with patch.object(pe.os, "replace", side_effect=OSError("synthetic interrupted publication")):
            with self.assertRaises(PortabilityError):
                import_execution_evidence(self.archive, self.destination, self.task, self.digest, self.output, self.phrase)
        self.assertFalse(self.destination.exists())
        self.assertTrue(self.archive.exists())

    def test_imported_process_receipt_still_verified(self):
        from harness.tests.test_authoritative_process_receipt import AuthoritativeProcessReceiptTests
        fixture = AuthoritativeProcessReceiptTests(methodName="test_actual_success_is_bound_to_raw_result_and_replay")
        try:
            fixture.setUp()
            fixture.patch("VALUE = 1", "VALUE = 2")
            rc, observed = fixture.apply("run_tests", {"target": "tests/test_app.py"})
            self.assertEqual(rc, 0, observed)
            receipt = observed["observation"]["observation"]["process_receipt"]["receipt_digest"]
            rc, finished = fixture.cli("finish", fixture.state, fixture.payload({"summary": "actual process"}))
            self.assertEqual(rc, 0, finished)
            replacement = self.root / "process-programme"
            replacement.mkdir()
            shutil.copytree(fixture.store, replacement / "evidence")
            arc = self.root / "process.a1bk"
            digest = "sha256:" + vault.create_backup(replacement, arc, self.phrase)["sha256_of_archive"]
            shutil.rmtree(replacement)
            rc, out = self.cli(archive=arc, digest=digest, task=fixture.task_id,
                               output=finished["summary"]["output_digest"])
            self.assertEqual(rc, 0, out)
            self.assertEqual(out["import"]["process_receipt_digests"], [receipt])
            self.assertEqual(ie.replay_completed_execution(self.destination, fixture.task_id)["process_receipts"][0]["receipt_digest"], receipt)
        finally:
            fixture.doCleanups()


    def test_native_crlf_passphrase_pipe_preserves_exact_text(self):
        # Reproduce Windows subprocess text-mode line endings even on Linux.
        proc = subprocess.run([sys.executable, str(CLI), str(self.archive),
                               str(self.destination), self.task, self.digest, self.output],
                              input=(self.phrase + "\r\n").encode("utf-8"),
                              capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertTrue(json.loads(proc.stdout)["ok"])
        self.assertEqual(ie.replay_completed_execution(self.destination, self.task)["output_digest"], self.output)
