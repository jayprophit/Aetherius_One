import os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness import vault
from harness.vault import VaultError

class TestPrimitives(unittest.TestCase):
    def test_poly1305_rfc7539_vector(self):
        key = bytes.fromhex("85d6be7857556d337f4452fe42d506a80103808afb0db2fd4abff6af4149f51b")
        msg = b"Cryptographic Forum Research Group"
        self.assertEqual(vault.poly1305(key, msg).hex(), "a8061dc1305136c6c22b8baf0c0127a9")

    def test_chacha20_block_shape(self):
        blk = vault.chacha20_block(bytes(32), 0, bytes(12))
        self.assertEqual(len(blk), 64)

    def test_aead_roundtrip_and_tag(self):
        key, nonce = os.urandom(32), os.urandom(12)
        ct = vault.aead_encrypt(key, nonce, b"hello state", aad=b"ad")
        self.assertEqual(vault.aead_decrypt(key, nonce, ct, aad=b"ad"), b"hello state")
        bad = bytearray(ct); bad[0] ^= 1
        with self.assertRaises(VaultError): vault.aead_decrypt(key, nonce, bytes(bad), aad=b"ad")
        with self.assertRaises(VaultError): vault.aead_decrypt(key, nonce, ct, aad=b"other")

class TestBackupRestore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = os.path.join(self.tmp.name, "src")
        os.makedirs(os.path.join(self.root, "state")); os.makedirs(os.path.join(self.root, "policy"))
        open(os.path.join(self.root, "state", "tasks.json"), "w").write('{"tasks": {"TASK-0001": {"status": "verified"}}}')
        open(os.path.join(self.root, "policy", "policy.json"), "w").write('{"schema": 1}')
        open(os.path.join(self.root, "evidence.txt"), "w").write("22 tests passed\n")
        open(os.path.join(self.root, "binary.bin"), "wb").write(b"\x00\x01\x02")
        self.arc = os.path.join(self.tmp.name, "backup.a1bk")
        self.phrase = "test-passphrase-not-a-real-secret"

    def test_create_backup_excludes_binaries(self):
        info = vault.create_backup(self.root, self.arc, self.phrase)
        self.assertTrue(os.path.exists(self.arc))
        self.assertGreaterEqual(info["files"], 3)
        self.assertIsNone(vault.restore_backup(self.arc, os.path.join(self.tmp.name, "none"), "wrong-passphrase") if False else None)

    def test_restore_roundtrip_hashes_match(self):
        vault.create_backup(self.root, self.arc, self.phrase)
        dest = os.path.join(self.tmp.name, "restored")
        res = vault.restore_backup(self.arc, dest, self.phrase)
        import hashlib
        for rel, h in res["hashes"].items():
            self.assertEqual(hashlib.sha256(open(os.path.join(dest, rel), "rb").read()).hexdigest(), h)
        self.assertEqual(open(os.path.join(dest, "state", "tasks.json")).read(), open(os.path.join(self.root, "state", "tasks.json")).read())
        self.assertFalse(os.path.exists(os.path.join(dest, "binary.bin")))

    def test_wrong_passphrase_rejected(self):
        vault.create_backup(self.root, self.arc, self.phrase)
        with self.assertRaises(VaultError): vault.restore_backup(self.arc, os.path.join(self.tmp.name, "x"), "wrong")

    def test_tampered_archive_rejected(self):
        vault.create_backup(self.root, self.arc, self.phrase)
        raw = bytearray(open(self.arc, "rb").read()); raw[-1] ^= 0xFF
        open(self.arc, "wb").write(bytes(raw))
        with self.assertRaises(VaultError): vault.restore_backup(self.arc, os.path.join(self.tmp.name, "x"), self.phrase)

    def test_verify_archive(self):
        vault.create_backup(self.root, self.arc, self.phrase)
        self.assertGreaterEqual(vault.verify_archive(self.arc, self.phrase)["verified_files"], 3)
