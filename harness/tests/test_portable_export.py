"""Actual selected encrypted export and selective import round trip."""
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
from harness.portable_export import export_execution_evidence, ExportError
from harness.tests.test_stage64_closed_loop import make_task

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "tools/export_portable_evidence.py"
IMPORT = ROOT / "tools/portable_evidence.py"


class PortableExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.programme = self.root / "programme"
        self.store = self.programme / "evidence"
        (self.programme / "state").mkdir(parents=True)
        (self.programme / "state" / "unrelated.json").write_text("SYNTHETIC UNRELATED STATE")
        self.workspace = self.root / "work"
        (self.workspace / "src").mkdir(parents=True)
        (self.workspace / "tests").mkdir()
        (self.workspace / "src/app.py").write_text("SYNTHETIC SELECTED CONTENT")
        self.task = "CL-EXPORT-ONE"
        self.other = "CL-EXPORT-TWO"
        self.digest = self.complete(self.task)
        (self.workspace / "src/app.py").write_text("SYNTHETIC OTHER TASK CONTENT")
        self.complete(self.other)
        self.archive = self.root / "selected.a1bk"
        self.phrase = "  synthetic export fixture  "
        (self.root / "scratch").mkdir()

    def complete(self, task):
        ex = ie.ImplementationExecutor(self.store, self.workspace, make_task(task_id=task))
        ex.execute_tool({"worker_id": "W-1", "task_id": task, "tool": "read_file",
                         "args": {"path": "src/app.py"}})
        return ex.finish("synthetic task complete")["output_digest"]

    def cli(self, *, source=None, target=None, digest=None, task=None, crlf=False):
        env = dict(os.environ, TMPDIR=str(self.root / "scratch"), TEMP=str(self.root / "scratch"),
                   TMP=str(self.root / "scratch"))
        proc = subprocess.run([sys.executable, str(CLI), str(source or self.store),
                               str(target or self.archive), task or self.task, digest or self.digest],
                              input=(self.phrase + ("\r\n" if crlf else "\n")).encode(),
                              capture_output=True, env=env, timeout=30)
        for private in (self.phrase.encode(), b"SYNTHETIC SELECTED CONTENT", b"SYNTHETIC OTHER TASK CONTENT",
                        b"SYNTHETIC UNRELATED STATE", b"src/app.py"):
            self.assertNotIn(private, proc.stdout + proc.stderr)
        return proc.returncode, json.loads(proc.stdout)

    def refused(self, **kwargs):
        rc, out = self.cli(**kwargs)
        self.assertNotEqual(rc, 0, out)
        self.assertFalse(out["ok"])
        self.assertFalse(self.archive.exists())
        self.assertEqual(list((self.root / "scratch").iterdir()), [])

    def test_exact_selected_archive_excludes_other_task_and_programme_state(self):
        before = {p.relative_to(self.programme).as_posix(): p.read_bytes()
                  for p in self.programme.rglob("*") if p.is_file()}
        rc, out = self.cli()
        self.assertEqual(rc, 0, out)
        report = out["export"]
        expected = {"journal": "checkpoints/" + self.task + ".jsonl",
                    "raw_response": "raw/" + self.task + ".json",
                    "record": "records/" + self.task + ".json"}
        _, members = vault._unpack(self.archive, self.phrase, None)
        self.assertEqual(set(members), {"evidence/" + v for v in expected.values()})
        for role, rel in expected.items():
            self.assertEqual(members["evidence/" + rel], before["evidence/" + rel])
            self.assertEqual(report["artifact_sha256"][role], "sha256:" + hashlib.sha256(members["evidence/" + rel]).hexdigest())
        self.assertEqual(report["archive_digest"], "sha256:" + hashlib.sha256(self.archive.read_bytes()).hexdigest())
        self.assertTrue(report["roundtrip_verified"])
        self.assertFalse(report["other_state_exported"])
        self.assertFalse(report["independent_acceptance"])
        self.assertFalse(report["tools_reexecuted"])
        self.assertEqual(report["export_digest"], "sha256:" + hashlib.sha256(canonical(
            {k:v for k,v in report.items() if k!="export_digest"})).hexdigest())
        self.assertEqual(before, {p.relative_to(self.programme).as_posix(): p.read_bytes()
                                  for p in self.programme.rglob("*") if p.is_file()})
        self.assertEqual(list((self.root / "scratch").iterdir()), [])

    def test_roundtrip_import_after_original_programme_removed(self):
        old = ie.replay_completed_execution(self.store, self.task)
        rc, out = self.cli(crlf=True)
        self.assertEqual(rc, 0, out)
        shutil.rmtree(self.programme)
        dest = self.root / "fresh"
        proc = subprocess.run([sys.executable, str(IMPORT), str(self.archive), str(dest), self.task,
                               out["export"]["archive_digest"], self.digest],
                              input=(self.phrase + "\r\n").encode(), capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(ie.replay_completed_execution(dest, self.task), old)
        self.assertEqual(json.loads(proc.stdout)["import"]["artifact_sha256"], out["export"]["artifact_sha256"])
        self.assertFalse(self.programme.exists())

    def test_wrong_prior_receipt_missing_task_or_corrupt_evidence_refused(self):
        self.refused(digest="sha256:" + "0"*64)
        self.refused(task=self.other)
        self.refused(task="CL-MISSING")
        journal = self.store / "checkpoints" / (self.task + ".jsonl")
        journal.write_bytes(journal.read_bytes()[:-1])
        self.refused()

    def test_existing_target_and_source_internal_target_refused(self):
        self.archive.write_bytes(b"unrelated existing archive")
        rc, out = self.cli()
        self.assertNotEqual(rc, 0, out)
        self.assertEqual(self.archive.read_bytes(), b"unrelated existing archive")
        internal = self.store / "new.a1bk"
        rc, out = self.cli(target=internal)
        self.assertNotEqual(rc, 0, out)
        self.assertFalse(internal.exists())

    @unittest.skipUnless(hasattr(os,"symlink") and os.name!="nt", "POSIX link fixture")
    def test_linked_source_and_archive_destination_refused(self):
        alias = self.root / "store-alias"
        alias.symlink_to(self.store, target_is_directory=True)
        self.refused(source=alias)
        outside = self.root / "outside"
        outside.mkdir()
        alias = self.root / "dest-alias"
        alias.symlink_to(outside, target_is_directory=True)
        self.refused(target=alias / "new.a1bk")
        self.assertEqual(list(outside.iterdir()), [])

    def test_concurrent_export_never_overwrites_selected_archive(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.cli(), range(2)))
        self.assertEqual(sorted(rc for rc,_ in results), [0,2], results)
        success = next(out["export"] for rc,out in results if rc==0)
        self.assertEqual(success["archive_digest"], "sha256:" + hashlib.sha256(self.archive.read_bytes()).hexdigest())
        self.assertEqual(vault.verify_archive(self.archive,self.phrase)["verified_files"],3)
        self.assertEqual(list((self.root / "scratch").iterdir()), [])

    def test_incomplete_archive_selection_never_publishes(self):
        from harness import portable_export as pe
        original = vault.create_backup
        def incomplete(source, staged, phrase):
            # Simulate an authentic archive from which a required file was omitted.
            (Path(source)/"evidence"/"records"/(self.task+".json")).unlink()
            return original(source, staged, phrase)
        with patch.object(pe.vault,"create_backup",side_effect=incomplete):
            with self.assertRaises(ExportError):
                export_execution_evidence(self.store,self.archive,self.task,self.digest,self.phrase)
        self.assertFalse(self.archive.exists())

    def test_actual_process_receipt_export_and_import(self):
        from harness.tests.test_authoritative_process_receipt import AuthoritativeProcessReceiptTests
        fixture=AuthoritativeProcessReceiptTests(methodName="test_actual_success_is_bound_to_raw_result_and_replay")
        try:
            fixture.setUp()
            fixture.patch("VALUE = 1","VALUE = 2")
            rc,observed=fixture.apply("run_tests",{"target":"tests/test_app.py"})
            self.assertEqual(rc,0,observed)
            receipt=observed["observation"]["observation"]["process_receipt"]["receipt_digest"]
            rc,finished=fixture.cli("finish",fixture.state,fixture.payload({"summary":"actual process"}))
            self.assertEqual(rc,0,finished)
            digest=finished["summary"]["output_digest"]
            rc,out=self.cli(source=fixture.store,digest=digest,task=fixture.task_id)
            self.assertEqual(rc,0,out)
            self.assertEqual(out["export"]["process_receipt_digests"],[receipt])
            dest=self.root/"process-fresh"
            p=subprocess.run([sys.executable,str(IMPORT),str(self.archive),str(dest),fixture.task_id,
                              out["export"]["archive_digest"],digest],input=(self.phrase+"\n").encode(),
                             capture_output=True,timeout=30)
            self.assertEqual(p.returncode,0,p.stdout)
            self.assertEqual(ie.replay_completed_execution(dest,fixture.task_id)["process_receipts"][0]["receipt_digest"],receipt)
        finally:fixture.doCleanups()
