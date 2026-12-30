"""Pinned IDE-Workspace archive chunks and exact retained-source parity."""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
REL = Path("migrations/consolidated/ide-workspace")
CLI = ROOT / REL / "verify_migration.py"
spec = importlib.util.spec_from_file_location("ide_migration_verifier_test", CLI)
mv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mv)


class IDEMigrationVerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.base = self.root / REL
        (self.base / "archive").mkdir(parents=True)
        self.manifest = json.loads((ROOT / REL / "SOURCE_MANIFEST.json").read_bytes())
        shutil.copyfile(ROOT / REL / "SOURCE_MANIFEST.json", self.base / "SOURCE_MANIFEST.json")
        for row in self.manifest["archive_chunks"]:
            shutil.copyfile(ROOT / REL / row["path"], self.base / row["path"])
        ledger = ROOT / REL / "DESTINATION_EVOLUTION.json"
        if ledger.exists():
            shutil.copyfile(ledger, self.base / "DESTINATION_EVOLUTION.json")
        for rel in self.manifest["files"]:
            if not rel.startswith(mv.ARCHIVE_ONLY):
                p = self.root / "ide" / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / "ide" / rel, p)

    def cli(self):
        p = subprocess.run([sys.executable, str(CLI), str(self.root)], capture_output=True, timeout=30)
        return p.returncode, json.loads(p.stdout)

    def refuse(self):
        rc, out = self.cli()
        self.assertNotEqual(rc, 0, out)
        self.assertFalse(out["ok"])
        self.assertTrue(out["errors"])
        return out

    def test_real_pinned_chunks_and_integrated_parity_archive_only_visuals(self):
        rc, out = self.cli()
        self.assertEqual(rc, 0, out)
        self.assertEqual(out["verified_archive_files"], 289)
        self.assertEqual(out["verified_integrated_files"], 271)
        self.assertEqual(out["verified_unchanged_files"], 269)
        self.assertEqual(out["verified_evolved_files"], 2)
        self.assertEqual(out["archive_only_reference_files"], 18)
        self.assertTrue(out["archive_digest_ok"])
        self.assertEqual(out["source_manifest_sha256"], mv.SOURCE_MANIFEST_SHA256)
        self.assertEqual(out["missing_integrated"], 0)
        self.assertEqual(out["mismatch_integrated"], 0)
        for rel in self.manifest["files"]:
            if rel.startswith(mv.ARCHIVE_ONLY):
                self.assertFalse((self.root / "ide" / rel).exists())

    def test_authorized_destination_evolution_accepts_modified_file(self):
        rel = "workspace/app/package.json"
        target = self.root / "ide" / rel
        changed = b'{"name": "evolved"}\n'
        target.write_bytes(changed)
        records = []
        for index, path in enumerate(("workspace/app/package.json", "workspace/app/package-lock.json"), 1):
            data = (self.root / "ide" / path).read_bytes()
            records.append({
                "sequence": index,
                "evolution_id": "EVO-IDE-%06d" % index,
                "operation": "modify",
                "category": "dependency_update",
                "source_paths": [path],
                "destination_path": path,
                "previous_sha256": self.manifest["files"][path]["sha256"],
                "resulting_sha256": hashlib.sha256(data).hexdigest(),
                "parent_evolution": None,
                "candidate_commit": "a" * 64,
                "justification": "Qualified dependency evolution regression fixture.",
                "requirement_ids": ["INF-616"],
                "authorization": "standing-owner-authority:WP-AONE-MIG-005",
                "qualification_evidence": ["harness/tests/test_ide_migration_verification.py"],
                "review_status": "owner_reviewed",
            })
        ledger = {
            "schema": "aetherius.migration-destination-evolution/v2",
            "migration_id": "ide-workspace",
            "baseline_manifest_sha256": mv.SOURCE_MANIFEST_SHA256,
            "records": records,
        }
        (self.base / "DESTINATION_EVOLUTION.json").write_text(json.dumps(ledger), encoding="utf-8")
        out = mv.verify_snapshot(self.root, expected_manifest_digest=mv.SOURCE_MANIFEST_SHA256,
                                 archive_root=mv.ARCHIVE_ROOT)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["verified_integrated_files"], 271)
        self.assertEqual(out["verified_evolved_files"], 2)
        self.assertEqual(out["verified_unchanged_files"], 269)
        self.assertEqual(out["verified_archive_files"], 289)

    def test_coherent_substituted_chunk_manifest_refused_by_cli(self):
        row = self.manifest["archive_chunks"][0]
        chunk = self.base / row["path"]
        chunk.write_bytes(b"synthetic replacement")
        row["sha256"] = mv.sha(chunk.read_bytes())
        row["bytes"] = chunk.stat().st_size
        joined = b"".join((self.base / item["path"]).read_bytes() for item in self.manifest["archive_chunks"])
        self.manifest["archive_sha256"] = mv.sha(joined)
        self.manifest["archive_bytes"] = len(joined)
        (self.base / "SOURCE_MANIFEST.json").write_text(json.dumps(self.manifest))
        self.assertIn("immutable source manifest sha256 mismatch", self.refuse()["errors"][0])

    def test_unchanged_manifest_tampered_or_missing_chunk_refused(self):
        first = self.base / self.manifest["archive_chunks"][0]["path"]
        data = first.read_bytes()
        first.write_bytes(bytes([data[0]^1]) + data[1:])
        out = self.refuse()
        self.assertFalse(out["archive_digest_ok"])
        self.assertEqual(out["verified_archive_files"], 0)
        first.unlink()
        self.assertFalse(self.refuse()["archive_digest_ok"])

    def test_missing_or_changed_integrated_file_refused(self):
        target = self.root / "ide" / "ONBOARDING_AND_NETWORK_ID.md"
        target.write_bytes(b"changed")
        self.assertGreater(self.refuse()["mismatch_integrated"], 0)
        target.unlink()
        self.assertGreater(self.refuse()["missing_integrated"], 0)

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "POSIX link fixture")
    def test_symlinked_chunk_and_integrated_bytes_refused_even_if_exact(self):
        chunk = self.base / self.manifest["archive_chunks"][0]["path"]
        save = self.root / "fixture-chunk"
        chunk.rename(save)
        chunk.symlink_to(save)
        self.assertFalse(self.refuse()["archive_digest_ok"])
        chunk.unlink()
        save.rename(chunk)
        target = self.root / "ide" / "ONBOARDING_AND_NETWORK_ID.md"
        other = self.root / "fixture-source"
        target.rename(other)
        target.symlink_to(other)
        self.assertGreater(self.refuse()["mismatch_integrated"], 0)


class IDEChunkInventoryTests(unittest.TestCase):
    def fixture(self, *, extra=False, duplicate=False, reverse=False):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            base = root / REL
            (base / "archive").mkdir(parents=True)
            out = io.BytesIO()
            with tarfile.open(fileobj=out,mode="w:gz") as z:
                for name in ["source/example.py"] + (["source/unlisted.txt"] if extra else []):
                    item = tarfile.TarInfo(name)
                    item.size = 3
                    z.addfile(item,io.BytesIO(b"old"))
            raw = out.getvalue()
            split = len(raw)//2
            rows = []
            for i,chunk in enumerate((raw[:split],raw[split:])):
                rel = "archive/source.part-" + str(i)
                (base / rel).write_bytes(chunk)
                rows.append({"path":rel,"bytes":len(chunk),"sha256":mv.sha(chunk)})
            if duplicate:
                rows[1] = rows[0]
            if reverse:
                rows.reverse()
            m = {"schema":"repository-consolidation-source-manifest/v1","archive_chunks":rows,
                 "archive_bytes":len(raw),"archive_sha256":mv.sha(raw),"file_count":1,
                 "files":{"example.py":{"sha256":mv.sha(b"old"),"bytes":3}}}
            data = json.dumps(m).encode()
            (base/"SOURCE_MANIFEST.json").write_bytes(data)
            (root/"ide").mkdir()
            (root/"ide/example.py").write_bytes(b"old")
            return mv.verify_snapshot(root,expected_manifest_digest=mv.sha(data),archive_root="source")

    def test_exact_chunk_order_and_inventory_and_unlisted_member_refused(self):
        self.assertTrue(self.fixture()["ok"])
        for kwargs in ({"extra":True},{"duplicate":True},{"reverse":True}):
            with self.subTest(kwargs=kwargs):
                self.assertFalse(self.fixture(**kwargs)["ok"])
