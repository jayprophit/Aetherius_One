"""Exact preserved-source verification and negative controls through real CLI."""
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
REL = Path("migrations/consolidated/pi-agent")
CLI = ROOT / REL / "verify_migration.py"
spec = importlib.util.spec_from_file_location("pi_migration_verifier_test", CLI)
mv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mv)


class MigrationVerificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.base = self.root / REL
        self.base.mkdir(parents=True)
        self.manifest = json.loads((ROOT / REL / "SOURCE_MANIFEST.json").read_bytes())
        for filename in ("SOURCE_MANIFEST.json", "DESTINATION_EVOLUTION.json", self.manifest["archive_file"]):
            shutil.copyfile(ROOT / REL / filename, self.base / filename)
        for rel in self.manifest["files"]:
            if rel.startswith(mv.PREFIXES) or rel in mv.FIXED:
                p = self.root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, p)
        self.ledger = self.base / "DESTINATION_EVOLUTION.json"

    def cli(self):
        p = subprocess.run([sys.executable, str(CLI), str(self.root)], capture_output=True, timeout=30)
        return p.returncode, json.loads(p.stdout)

    def refuse(self):
        rc, out = self.cli()
        self.assertNotEqual(rc, 0, out)
        self.assertFalse(out["ok"])
        self.assertTrue(out["errors"])
        return out

    def test_real_pinned_source_and_destination_exact_parity(self):
        rc, out = self.cli()
        self.assertEqual(rc, 0, out)
        self.assertEqual(out["verified_archive_files"], 568)
        self.assertEqual(out["verified_integrated_files"] + out["verified_evolved_files"], 231)
        self.assertEqual(out["source_manifest_sha256"], mv.SOURCE_MANIFEST_SHA256)
        self.assertEqual(out["missing_integrated"], 0)
        self.assertEqual(out["mismatch_integrated"], 0)

    def test_coherently_substituted_manifest_archive_cannot_reanchor_cli(self):
        archive = self.base / self.manifest["archive_file"]
        archive.write_bytes(b"synthetic substituted archive")
        self.manifest["archive_sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()
        self.manifest["archive_bytes"] = archive.stat().st_size
        (self.base / "SOURCE_MANIFEST.json").write_text(json.dumps(self.manifest))
        out = self.refuse()
        self.assertIn("immutable source manifest sha256 mismatch", out["errors"][0])

    def test_untouched_manifest_with_modified_archive_refused(self):
        path = self.base / self.manifest["archive_file"]
        with path.open("ab") as f:
            f.write(b"synthetic extra")
        self.assertIn("archive size or sha256 mismatch", self.refuse()["errors"][0])

    def test_malformed_snapshot_and_nested_history_refused(self):
        original = json.loads(self.ledger.read_bytes())
        target = "registry/REQUIREMENT_CROSSWALK.json"
        for which in ("snapshot", "nested"):
            doc = json.loads(json.dumps(original))
            if which == "snapshot":
                doc["entries"][target]["destination_snapshot"] = ""
            else:
                doc["entries"][target]["previous_destination"]["destination_sha256"] = "not-a-digest"
            self.ledger.write_text(json.dumps(doc))
            out = self.refuse()
            self.assertGreater(out["mismatch_integrated"], 0)

    def test_duplicate_evolution_json_key_rejected(self):
        data = self.ledger.read_text()
        self.ledger.write_text(data.replace('{', '{"entries":{},', 1))
        self.assertIn("duplicate JSON key", self.refuse()["errors"][0])

    @unittest.skipUnless(hasattr(os, "symlink") and os.name != "nt", "POSIX link fixture")
    def test_symlinked_integrated_file_refused_even_if_exact_hash(self):
        target = self.root / "AGENTS.md"
        other = self.root / "external-copy"
        target.rename(other)
        target.symlink_to(other)
        self.assertGreater(self.refuse()["mismatch_integrated"], 0)


class ArchiveInventoryTests(unittest.TestCase):
    def verify_fixture(self, names, *, missing=False):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            base = root / REL
            base.mkdir(parents=True)
            archive = base / "synthetic.tar.gz"
            with tarfile.open(archive, "w:gz") as z:
                for name, kind in names:
                    item = tarfile.TarInfo(name)
                    if kind == "file":
                        item.size = 3
                        z.addfile(item, io.BytesIO(b"old"))
                    else:
                        item.type = tarfile.SYMTYPE
                        item.linkname = "other"
                        z.addfile(item)
            raw = archive.read_bytes()
            manifest = {"schema": "repository-consolidation-source-manifest/v1", "archive_file": archive.name,
                        "archive_bytes": len(raw), "archive_sha256": mv.sha(raw), "file_count": 1,
                        "files": {"harness/example.py": {"bytes": 3, "sha256": mv.sha(b"old")}}}
            m = json.dumps(manifest).encode()
            (base / "SOURCE_MANIFEST.json").write_bytes(m)
            (base / "DESTINATION_EVOLUTION.json").write_text(json.dumps(
                {"schema": "aetherius.pi-agent-destination-evolution/v1", "entries": {}}))
            (root / "harness").mkdir()
            (root / "harness" / "example.py").write_bytes(b"old")
            return mv.verify_snapshot(root, expected_manifest_digest=mv.sha(m), archive_root="source")

    def test_exact_archive_inventory_and_extra_duplicate_link_or_missing_refused(self):
        exact = [("source/harness/example.py", "file")]
        self.assertTrue(self.verify_fixture(exact)["ok"])
        for members in (exact + [("source/extra.txt", "file")],
                        exact + exact, exact + [("source/link", "link")], []):
            with self.subTest(members=members):
                self.assertFalse(self.verify_fixture(members)["ok"])
