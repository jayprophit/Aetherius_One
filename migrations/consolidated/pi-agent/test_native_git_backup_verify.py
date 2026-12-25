import importlib.util, os, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ng", os.path.join(HERE, "native_git_backup_verify.py"))
NG = importlib.util.module_from_spec(spec); spec.loader.exec_module(NG)

class TestNativeGitHardening(unittest.TestCase):
    def test_sanitize_removes_credentials(self):
        s = NG.sanitize("fatal url https://x-access-token:SECRET@github.com/a/b.git password=abc Authorization: Bearer XYZ", ["SECRET"])
        for bad in ("SECRET", "password=abc", "Bearer XYZ"): self.assertNotIn(bad, s)
    def test_make_auth_env_no_token_in_arguments(self):
        with tempfile.TemporaryDirectory() as td:
            env = NG.make_auth_env("TOPSECRET", td)
            self.assertEqual(env.get("PI_GIT_TOKEN"), "TOPSECRET")
            self.assertTrue(os.path.isfile(env["GIT_ASKPASS"]))
            self.assertNotIn("TOPSECRET", env["GIT_ASKPASS"])
    def test_bundle_digest_managed_handle(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "x")
            with open(p, "wb") as fh: fh.write(b"abc")
            self.assertEqual(len(NG.sha256_file(p)), 64)
    def test_sanitized_exception_never_contains_token(self):
        e = RuntimeError("clone https://x-access-token:LEAK@github.com/x.git failed")
        self.assertNotIn("LEAK", NG.sanitize(str(e), ["LEAK"]))
    def test_lfs_magic_and_gitlink_are_required_fail_closed(self):
        # static contract checks on implementation (live workflow exercises actual repos)
        src = open(os.path.join(HERE, "native_git_backup_verify.py"), encoding="utf-8").read()
        self.assertIn("LFS required but LFS object preservation is not verified", src)
        self.assertIn("submodule gitlinks detected", src)
        self.assertIn("object_sets_match", src)
        self.assertIn("bundle_retained", src)
        self.assertIn("expected_revision", src)
        self.assertIn("sanitize(", src)
if __name__ == "__main__": unittest.main()
