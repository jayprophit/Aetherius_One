"""Self-contained tests for WPK-C capability routing/dispatch and WPK-D publication integrity."""
import hashlib
import os
import stat
import subprocess
import tempfile
import unittest

from harness import platform_capabilities as PC
from harness import publication_integrity as PI


def _write(path, data, mode="w"):
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as fh:
        fh.write(data)


def _manifest(root, rel, names):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        for name in names:
            with open(os.path.join(root, name), "rb") as src:
                digest = hashlib.sha256(src.read()).hexdigest()
            fh.write("%s  %s\n" % (digest, name))


def _git_available():
    try:
        return subprocess.run(["git", "--version"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=5).returncode == 0
    except Exception:
        return False


GIT_AVAILABLE = _git_available()
WORKER_PROOF = {
    "schema": PC.WORKER_PROOF_SCHEMA,
    "worker_id": "github-actions-linux-1",
    "provider": "github-actions",
    "authorization_id": "AUTH-G19-001",
    "authorized": True,
    "available": True,
    "authorization_evidence": "sha256:" + "a" * 64,
}


class TestPlatformCapabilities(unittest.TestCase):
    def test_capabilities_probed_not_hardcoded(self):
        caps = PC.discover_capabilities(
            system="iPadOS", sys_platform="ios", machine="iPad13,10", environ={},
            probes={"filesystem": False, "network_socket": False, "subprocess": False,
                    "native_execution": False})
        self.assertFalse(caps["filesystem_access"])
        self.assertFalse(caps["network_access"])
        self.assertFalse(caps["subprocess"])
        self.assertFalse(caps["native_execution"])
        self.assertEqual(caps["probe_source"], "runtime-probes")
        local = PC.route_execution("in_process", caps)
        self.assertEqual(local["status"], "routed")
        blocked = PC.route_execution("subprocess", caps)
        self.assertEqual(blocked["status"], "blocked")

    def test_ios_subprocess_and_env_worker_without_proof_are_blocked(self):
        caps = PC.discover_capabilities(
            system="iPadOS", sys_platform="ios", machine="iPad13,10",
            environ={"PI_AGENT_LINUX_WORKER": "self-declared-worker"},
            probes={"filesystem": True, "network_socket": True, "subprocess": True,
                    "native_execution": True})
        self.assertFalse(caps["subprocess"])
        self.assertFalse(caps["native_execution"])
        self.assertEqual(caps["configured_workers"], ["self-declared-worker"])
        self.assertEqual(caps["authorized_workers"], [])
        routed = PC.route_execution("subprocess", caps)
        self.assertEqual(routed["status"], "blocked")
        self.assertIn("no validated available remote worker proof", routed["reason"])

    def test_validated_worker_route_requires_real_adapter_and_evidence(self):
        caps = PC.discover_capabilities(
            system="iPadOS", sys_platform="ios", machine="iPad13,10",
            environ={"PI_AGENT_LINUX_WORKER": "github-actions-linux-1"},
            probes={"filesystem": True, "network_socket": True, "subprocess": False,
                    "native_execution": False},
            worker_proofs=[WORKER_PROOF])
        self.assertEqual(len(caps["authorized_workers"]), 1)
        route = PC.route_execution("subprocess", caps)
        self.assertEqual(route["status"], "routed")
        self.assertEqual(route["route"], "remote-linux-worker")
        blocked = PC.dispatch_route(route, adapter=None)
        self.assertEqual(blocked["status"], "blocked")
        self.assertIn("no dispatch adapter", blocked["reason"])

        def adapter(route_arg, context):
            self.assertEqual(route_arg["worker"], "github-actions-linux-1")
            return {"ok": False, "error": "worker unavailable"}
        failed = PC.dispatch_route(route, adapter)
        self.assertEqual(failed["status"], "failed")

        def cancel(route_arg, context):
            return {"cancelled": True, "evidence": {"log_sha256": "b" * 64}}
        cancelled = PC.dispatch_route(route, cancel)
        self.assertEqual(cancelled["status"], "cancelled")

        def good(route_arg, context):
            return {"ok": True, "execution_revision": "c" * 40,
                    "evidence": {"log_sha256": "d" * 64, "exit_code": 0}}
        done = PC.dispatch_route(route, good, {"test": "subprocess"})
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["execution_revision"], "c" * 40)
        self.assertEqual(done["evidence"]["log_sha256"], "d" * 64)

        def no_revision(route_arg, context):
            return {"ok": True, "evidence": {"log_sha256": "d" * 64}}
        self.assertEqual(PC.dispatch_route(route, no_revision)["status"], "failed")


class TestPublicationIntegrity(unittest.TestCase):
    def _fixture(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = td.name
        os.makedirs(os.path.join(root, "logs"))
        _write(os.path.join(root, "logs", "a.txt"), "a\n")
        _write(os.path.join(root, "logs", "b.log"), "b\n")
        return root

    def test_complete_manifest_passes_and_empty_manifest_rejected(self):
        root = self._fixture()
        _manifest(root, "logs/MANIFEST.txt", ["logs/a.txt", "logs/b.log"])
        res = PI.verify_local_manifest(root, "logs/MANIFEST.txt", ["logs/a.txt", "logs/b.log"])
        self.assertTrue(res["ok"], res["errors"])
        self.assertEqual(res["verified"], 2)
        _write(os.path.join(root, "logs", "EMPTY.txt"), "")
        res = PI.verify_local_manifest(root, "logs/EMPTY.txt", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("manifest contains no artifacts" in e for e in res["errors"]), res["errors"])

    def test_omitted_ignored_log_and_tamper_rejected(self):
        root = self._fixture()
        _manifest(root, "logs/MANIFEST.txt", ["logs/a.txt"])
        res = PI.verify_local_manifest(root, "logs/MANIFEST.txt", ["logs/a.txt", "logs/b.log"])
        self.assertFalse(res["ok"])
        self.assertTrue(any("omits required artifact: logs/b.log" in e for e in res["errors"]), res["errors"])
        _write(os.path.join(root, "logs", "a.txt"), "tampered\n")
        res = PI.verify_local_manifest(root, "logs/MANIFEST.txt", [])
        self.assertTrue(any("digest mismatch" in e for e in res["errors"]), res["errors"])

    def test_real_symlink_final_and_parent_components_rejected(self):
        root = self._fixture()
        target = os.path.join(root, "logs", "a.txt")
        link = os.path.join(root, "logs", "link.txt")
        parent_link = os.path.join(root, "linkdir")
        try:
            os.symlink(target, link)
            os.symlink(os.path.join(root, "logs"), parent_link)
        except (OSError, NotImplementedError):
            self.skipTest("symlink creation unsupported in this environment")
        with open(os.path.join(root, "logs", "MANIFEST.txt"), "w", encoding="utf-8") as fh:
            for rel in ("logs/link.txt", "linkdir/a.txt"):
                with open(os.path.join(root, "logs", "a.txt"), "rb") as src:
                    fh.write("%s  %s\n" % (hashlib.sha256(src.read()).hexdigest(), rel))
        res = PI.verify_local_manifest(root, "logs/MANIFEST.txt", [])
        self.assertFalse(res["ok"])
        self.assertTrue(any("symlink" in e for e in res["errors"]), res["errors"])
        self.assertFalse(PI.verify_local_manifest(root, "../escape", [])["ok"])

    def test_runtime_directory_must_be_outside_source_tree(self):
        root = self._fixture()
        inside = os.path.join(root, "runtime")
        self.assertFalse(PI.verify_runtime_outside_source(root, inside)["ok"])
        outside = os.path.join(os.path.dirname(root), "runtime-outside")
        self.assertTrue(PI.verify_runtime_outside_source(root, outside)["ok"])

    @unittest.skipUnless(GIT_AVAILABLE, "git subprocess unavailable on this platform; run on Linux qualification worker")
    def test_actual_temporary_git_repository_reproduces_pub_039_001(self):
        root = self._fixture()
        _write(os.path.join(root, ".gitignore"), "logs/*.log\n")
        _manifest(root, "logs/MANIFEST.txt", ["logs/a.txt", "logs/b.log"])

        def git(*args):
            r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.strip()

        git("init")
        git("config", "user.email", "fixture@example.invalid")
        git("config", "user.name", "Fixture")
        git("add", ".gitignore", "logs/a.txt", "logs/MANIFEST.txt")
        git("commit", "-m", "omit ignored log")
        bad = PI.verify_staged_and_committed(root, "HEAD", "logs/MANIFEST.txt",
                                             ["logs/a.txt", "logs/b.log"])
        self.assertFalse(bad["ok"])
        self.assertTrue(any("not staged in git index: logs/b.log" in e for e in bad["errors"]), bad["errors"])
        self.assertTrue(any("absent from committed tree: logs/b.log" in e for e in bad["errors"]), bad["errors"])
        git("add", "-f", "logs/b.log")
        git("commit", "-m", "force-add authorised ignored log")
        good = PI.verify_staged_and_committed(root, "HEAD", "logs/MANIFEST.txt",
                                              ["logs/a.txt", "logs/b.log"])
        self.assertTrue(good["ok"], good["errors"])


if __name__ == "__main__":
    unittest.main()
