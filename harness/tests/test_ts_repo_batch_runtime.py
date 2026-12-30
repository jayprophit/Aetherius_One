"""Clean-runner bridge that executes the real TypeScript repo_batch tests."""
import os, shutil, subprocess, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class RepoBatchTSRuntimeTest(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("AETHERIUS_TS_DEPS_READY") == "1" and shutil.which("npx"),
                         "TypeScript runtime evidence is executed in the clean runner with Node/tsx installed")
    def test_typescript_exporter_runtime_gates(self):
        proc = subprocess.run(
            ["npx", "--no-install", "tsx", "--test", "tests-ts/repo_batch.test.ts"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=180,
            env=dict(os.environ, NODE_OPTIONS="--no-warnings"),
        )
        sys.stdout.write(proc.stdout[-3000:])
        sys.stderr.write(proc.stderr[-3000:])
        self.assertEqual(proc.returncode, 0, "TypeScript repo_batch tests failed")

    @unittest.skipUnless(os.environ.get("AETHERIUS_TS_DEPS_READY") == "1" and shutil.which("npx"),
                         "TypeScript runtime negative probe runs in clean runner with Node/tsx installed")
    def test_typescript_runtime_rejects_missing_test_target(self):
        proc = subprocess.run(
            ["npx", "--no-install", "tsx", "--test", "tests-ts/does_not_exist.ts"],
            cwd=str(ROOT), capture_output=True, text=True, timeout=90,
        )
        self.assertNotEqual(proc.returncode, 0, "missing TS test target must fail closed")


if __name__ == "__main__":
    unittest.main()
