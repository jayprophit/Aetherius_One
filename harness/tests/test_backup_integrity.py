"""Adversarial backup/restore fixtures; no production data or real credentials."""
import base64
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness import vault


class BackupIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src = self.root / "src"
        (self.src / "state").mkdir(parents=True)
        (self.src / "state" / "task.json").write_text('{"id":"fixture"}')
        self.arc = self.root / "backup.a1bk"
        self.dest = self.root / "restore"
        self.phrase = "synthetic fixture passphrase"

    def _record(self, data=b"data"):
        return {"size":len(data),"sha256":hashlib.sha256(data).hexdigest(),
                "content_b64":base64.b64encode(data).decode("ascii")}

    def _archive(self, files, raw_json=None):
        salt, nonce = bytes(range(16)), bytes(range(12))
        body = raw_json if raw_json is not None else json.dumps({"created_at":"fixture","files":files}).encode()
        enc = vault.aead_encrypt(vault.derive_key(self.phrase, salt),nonce,gzip.compress(body),aad=vault.MAGIC)
        self.arc.write_bytes(vault.MAGIC+salt+nonce+enc)

    def test_collection_excludes_unselected_and_secret_named_files(self):
        (self.src / "unrelated.txt").write_text("not selected")
        (self.src / "state" / ".env").write_text("synthetic")
        (self.src / "state" / "credentials.json").write_text("synthetic")
        self.assertEqual(set(vault.collect(self.src)), {"state/task.json"})

    def test_collection_refuses_symlink_and_hardlink_content(self):
        exterior = self.root / "outside.txt"
        exterior.write_text("unselected fixture")
        os.symlink(exterior, self.src / "state" / "alias.txt")
        os.link(exterior, self.src / "state" / "hard.txt")
        self.assertEqual(set(vault.collect(self.src)), {"state/task.json"})

    def test_archive_destination_cannot_overwrite_existing_file_or_link(self):
        self.arc.write_text("original")
        with self.assertRaises(vault.VaultError):
            vault.create_backup(self.src,self.arc,self.phrase)
        self.assertEqual(self.arc.read_text(),"original")
        link = self.root / "link.a1bk"
        link.symlink_to(self.arc)
        with self.assertRaises(vault.VaultError):
            vault.create_backup(self.src,link,self.phrase)
        self.assertEqual(self.arc.read_text(),"original")

    def test_all_records_validate_before_any_write(self):
        bad = self._record()
        bad["sha256"] = "0"*64
        self._archive({"state/good.txt":self._record(), "state/bad.txt":bad})
        with self.assertRaises(vault.VaultError): vault.restore_backup(self.arc,self.dest,self.phrase)
        self.assertFalse(self.dest.exists())
        with self.assertRaises(vault.VaultError): vault.verify_archive(self.arc,self.phrase)

    def test_reject_size_mismatch_and_noncanonical_encoding(self):
        for rec in (dict(self._record(),size=1),dict(self._record(),content_b64="ZGF0YQ==!"),
                    dict(self._record(),size=True)):
            with self.subTest(rec=rec):
                self._archive({"state/task.txt":rec})
                with self.assertRaises(vault.VaultError): vault.verify_archive(self.arc,self.phrase)
                with self.assertRaises(vault.VaultError): vault.restore_backup(self.arc,self.dest,self.phrase)
                self.assertFalse(self.dest.exists())

    def test_reject_unsafe_paths_and_case_collisions(self):
        cases = [{"state/../escape.txt":self._record()}, {"C:/escape.txt":self._record()},
                 {"state\\escape.txt":self._record()}, {"state//task.txt":self._record()},
                 {"state/CON.txt":self._record()}, {"state/a.txt":self._record(),"state/A.txt":self._record()},
                 {"state/file.txt":self._record(),"state/file.txt/a.txt":self._record()}]
        for files in cases:
            with self.subTest(paths=list(files)):
                self._archive(files)
                with self.assertRaises(vault.VaultError): vault.verify_archive(self.arc,self.phrase)
                with self.assertRaises(vault.VaultError): vault.restore_backup(self.arc,self.dest,self.phrase)
                self.assertFalse(self.dest.exists())

    def test_existing_destination_or_symlink_ancestor_refused(self):
        vault.create_backup(self.src,self.arc,self.phrase)
        self.dest.mkdir()
        (self.dest / "keep.txt").write_text("unchanged")
        with self.assertRaises(vault.VaultError): vault.restore_backup(self.arc,self.dest,self.phrase)
        self.assertEqual((self.dest / "keep.txt").read_text(),"unchanged")
        self.assertFalse((self.dest / "state").exists())
        alias=self.root/"alias"
        alias.symlink_to(self.dest,target_is_directory=True)
        with self.assertRaises(vault.VaultError): vault.restore_backup(self.arc,alias/"new",self.phrase)
        self.assertFalse((self.dest/"new").exists())

    def test_duplicate_json_keys_fail_closed(self):
        r=json.dumps(self._record())
        raw=('{"files":{"state/a.txt":'+r+',"state/a.txt":'+r+'}}').encode()
        self._archive({},raw_json=raw)
        with self.assertRaises(vault.VaultError): vault.verify_archive(self.arc,self.phrase)
        with self.assertRaises(vault.VaultError): vault.restore_backup(self.arc,self.dest,self.phrase)
        self.assertFalse(self.dest.exists())

    def test_custom_aad_and_restore_receipt(self):
        vault.create_backup(self.src,self.arc,self.phrase,aad=b"fixture")
        with self.assertRaises(vault.VaultError): vault.verify_archive(self.arc,self.phrase)
        self.assertEqual(vault.verify_archive(self.arc,self.phrase,aad=b"fixture")["verified_files"],1)
        result=vault.restore_backup(self.arc,self.dest,self.phrase,aad=b"fixture")
        self.assertEqual(result["restored_files"],1)
        self.assertEqual((self.dest/"state/task.json").read_bytes(),(self.src/"state/task.json").read_bytes())

    def test_bounded_decompression_and_malformed_gzip(self):
        salt, nonce = bytes(range(16)), bytes(range(12))
        key = vault.derive_key(self.phrase, salt)
        for body in (gzip.compress(b" " * 4096), b"not gzip"):
            self.arc.write_bytes(vault.MAGIC+salt+nonce+vault.aead_encrypt(key,nonce,body,aad=vault.MAGIC))
            with patch.object(vault,"MAX_CONTAINER",256):
                with self.assertRaises(vault.VaultError): vault.verify_archive(self.arc,self.phrase)
                with self.assertRaises(vault.VaultError): vault.restore_backup(self.arc,self.dest,self.phrase)
            self.assertFalse(self.dest.exists())

    def test_rfc8439_full_chacha20_vector(self):
        key=bytes(range(32)); nonce=bytes.fromhex("000000090000004a00000000")
        self.assertEqual(vault.chacha20_block(key,1,nonce).hex(),
            "10f1e7e4d13b5915500fdd1fa32071c4c7d1f4c733c068030422aa9ac3d46c4e"
            "d2826446079faa0914c2d705d98b02a2b5129cd1de164eb9cbd083e8a2503c4e")


    def test_authenticated_unselected_members_rejected_before_restore(self):
        for member in ("state/credentials.json", "state/.env", "unrelated.txt",
                       "evidence/blob.bin", ".hidden/state.json", "state/private-key.txt"):
            with self.subTest(member=member):
                self._archive({"state/good.txt": self._record(), member: self._record()})
                with self.assertRaises(vault.VaultError):
                    vault.verify_archive(self.arc, self.phrase)
                with self.assertRaises(vault.VaultError):
                    vault.restore_backup(self.arc, self.dest, self.phrase)
                self.assertFalse(self.dest.exists())

    def test_authenticated_binary_under_selected_text_name_refused(self):
        for data in (b"abc\x00def", b"\xffbad utf8"):
            with self.subTest(data=data):
                self._archive({"evidence/report.txt": self._record(data)})
                with self.assertRaises(vault.VaultError):
                    vault.verify_archive(self.arc, self.phrase)
                with self.assertRaises(vault.VaultError):
                    vault.restore_backup(self.arc, self.dest, self.phrase)
                self.assertFalse(self.dest.exists())

    def test_selected_utf8_archive_roundtrip_keeps_exact_bytes(self):
        expected = "test: café — evidence\n".encode("utf-8")
        (self.src / "state" / "notes.txt").write_bytes(expected)
        vault.create_backup(self.src, self.arc, self.phrase)
        self.assertEqual(vault.verify_archive(self.arc, self.phrase)["verified_files"], 2)
        self.assertEqual(vault.restore_backup(self.arc, self.dest, self.phrase)["restored_files"], 2)
        self.assertEqual((self.dest / "state" / "notes.txt").read_bytes(), expected)

    def test_operator_cli_refuses_authenticated_out_of_scope_archive(self):
        import subprocess
        import sys
        self._archive({"state/good.txt": self._record(), "state/tokens.json": self._record()})
        root = Path(__file__).resolve().parents[2]
        env = dict(os.environ, HARNESS_BACKUP_KEY=self.phrase)
        for args in (["verify-backup", str(self.arc)], ["restore", str(self.arc), str(self.dest)]):
            proc = subprocess.run([sys.executable, "-m", "harness.cli", "--root", str(self.src), *args],
                                  cwd=root, env=env, capture_output=True, text=True, timeout=20)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn('"restored_files"', proc.stdout)
            self.assertNotIn('"verified_files"', proc.stdout)
            self.assertNotIn(self.phrase, proc.stdout + proc.stderr)
            self.assertFalse(self.dest.exists())
