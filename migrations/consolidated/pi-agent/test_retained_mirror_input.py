"""Retained mirror and destination evolution fail-closed tests."""
import hashlib, io, json, subprocess, sys, tarfile, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from retained_mirror_input import materialize

ROOT=Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


class TestRetainedInput(unittest.TestCase):
    def test_tampered_archive_and_path_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"backups").mkdir()
            archive=root/"backups"/"Example-git-mirror.tar.gz"
            with tarfile.open(archive,"w:gz") as tar:
                info=tarfile.TarInfo("Example.git/../escape")
                info.size=1
                tar.addfile(info,io.BytesIO(b"x"))
            digest=sha(archive.read_bytes())
            manifest={"Example":{"file":archive.name,"bytes":archive.stat().st_size,"sha256":digest}}
            (root/"native-git-mirror-digests.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError,"unsafe"):
                materialize(root,"Example",root/"out1")
            with archive.open("ab") as f: f.write(b"x")
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                materialize(root,"Example",root/"out2")
            self.assertFalse((root/"escape").exists())

    def test_destination_evolution_requires_exact_both_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); base=root/"migrations"/"consolidated"/"pi-agent";base.mkdir(parents=True)
            dest=root/"harness"/"example.py";dest.parent.mkdir();dest.write_bytes(b"new")
            archive=base/"source.tar.gz"
            with tarfile.open(archive,"w:gz") as tar:
                item=tarfile.TarInfo("source/harness/example.py");item.size=3;tar.addfile(item,io.BytesIO(b"old"))
            (base/"SOURCE_MANIFEST.json").write_text(json.dumps({"archive_file":archive.name,
                 "archive_sha256":sha(archive.read_bytes()),"file_count":1,
                 "files":{"harness/example.py":{"sha256":sha(b"old")}}}))
            ledger={"schema":"aetherius.pi-agent-destination-evolution/v1","entries":{"harness/example.py":{
             "source_sha256":sha(b"old"),"destination_sha256":sha(b"new"),"destination_snapshot":"test",
             "disposition":"test evolution"}}}
            path=base/"DESTINATION_EVOLUTION.json";path.write_text(json.dumps(ledger))
            def verify():
                p=subprocess.run([sys.executable,str(ROOT/"verify_migration.py"),str(root)],capture_output=True,text=True)
                return p.returncode,json.loads(p.stdout)
            rc,data=verify();self.assertEqual(rc,0);self.assertEqual(data["verified_archive_files"],1)
            self.assertEqual(data["verified_integrated_files"],0);self.assertEqual(data["verified_evolved_files"],1)
            dest.write_bytes(b"tamper");self.assertEqual(verify()[0],1)
            dest.write_bytes(b"new");ledger["entries"]["harness/example.py"]["source_sha256"]="0"*64
            path.write_text(json.dumps(ledger));self.assertEqual(verify()[0],1)
