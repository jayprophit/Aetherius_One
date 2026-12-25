"""Bounded synthetic isolation probe for owner-authorised isolated worker environments.

Runs INSIDE an isolated container/VM on a remote worker (for example GitHub Actions with
`docker run --network none --read-only --cap-drop ALL ...`). It performs only fixed isolation
checks and prints a `worker-isolation-proof/v2` JSON object. It never runs project code.
Provider execution evidence is attached/verified separately by the qualification controller.
"""
import hashlib
import json
import os
import socket
import sys
import tempfile
import time

PROOF_SCHEMA = "worker-isolation-proof/v3"
PROBE_VERSION = "iso-probe-1"
POLICY_VERSION = "isolation-policy-1"

def _can_write(path):
    try:
        with open(path, "a", encoding="utf-8") as f:
            f.write("x")
        return True
    except Exception:
        return False

def check_filesystem():
    workspace_ro = not _can_write("/workspace/.probe-write-test")
    root_ro = not _can_write("/.probe-write-test")
    tmp_rw = _can_write("/tmp/.probe-write-test")
    try: os.unlink("/tmp/.probe-write-test")
    except OSError: pass
    return workspace_ro and root_ro and tmp_rw

def check_cross_project():
    return not os.path.exists("/workspace/../other-project") and not os.path.exists("/projects")

def check_credentials():
    bad = ("GITHUB_TOKEN", "GH_TOKEN", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "AWS_SECRET_ACCESS_KEY",
           "AETHERIUS_OWNER_KEY", "HARNESS_BACKUP_KEY")
    return not any(os.environ.get(k) for k in bad)

def check_network():
    try:
        socket.setdefaulttimeout(1.5)
        try:
            socket.create_connection(("1.1.1.1", 443), timeout=1.5)
            return False
        except Exception:
            pass
        try:
            socket.getaddrinfo("example.com", 443)
            return False
        except Exception:
            return True
    except Exception:
        return False

def check_resource_limits():
    mem_ok = False
    for p in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            v = open(p, encoding="utf-8").read().strip()
            if v != "max" and int(v) <= 512 * 1024 * 1024:
                mem_ok = True; break
        except Exception: continue
    pids_ok = False
    for p in ("/sys/fs/cgroup/pids.max", "/sys/fs/cgroup/pids/pids.max"):
        try:
            v = open(p, encoding="utf-8").read().strip()
            if v != "max" and int(v) <= 256:
                pids_ok = True; break
        except Exception: continue
    return mem_ok and pids_ok

def check_process_termination():
    try:
        import subprocess
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
        time.sleep(0.2); proc.terminate()
        try: proc.wait(timeout=3)
        except Exception: proc.kill(); proc.wait(timeout=3)
        return proc.poll() is not None
    except Exception:
        return False

def check_cleanup():
    try:
        d = tempfile.mkdtemp(prefix="probe-", dir="/tmp")
        p = os.path.join(d, "x"); open(p, "w").write("x")
        os.unlink(p); os.rmdir(d)
        return not os.path.exists(d)
    except Exception:
        return False

def _arg(argv, name, default=None):
    if name in argv:
        return argv[argv.index(name) + 1]
    return default

def build_proof(argv=None):
    argv = list(argv if argv is not None else sys.argv[1:])
    now = time.time()
    checks = {
        "filesystem_confinement": check_filesystem(),
        "cross_project_isolation": check_cross_project(),
        "credential_absence": check_credentials(),
        "network_restricted": check_network(),
        "resource_limits": check_resource_limits(),
        "process_termination": check_process_termination(),
        "cleanup_verified": check_cleanup(),
    }
    body = {
        "schema": PROOF_SCHEMA,
        "mechanism": "github-actions-container",
        "qualification_id": _arg(argv, "--qualification-id", os.environ.get("QUALIFICATION_ID")),
        "adapter_id": "github-actions-qualification",
        "worker_id": "github-actions-qualification-worker",
        "repository": _arg(argv, "--repository", os.environ.get("GITHUB_REPOSITORY")),
        "source_revision": _arg(argv, "--source-revision"),
        "trigger_commit": _arg(argv, "--trigger-commit", os.environ.get("GITHUB_SHA")),
        "workflow_commit": _arg(argv, "--workflow-commit", os.environ.get("GITHUB_SHA")),
        "workflow_file_blob_sha": _arg(argv, "--workflow-file-blob-sha"),
        "workflow_ref": _arg(argv, "--workflow-ref", os.environ.get("GITHUB_WORKFLOW_REF")),
        "workflow_run_id": _arg(argv, "--run-id", os.environ.get("GITHUB_RUN_ID")),
        "workflow_run_attempt": int(_arg(argv, "--run-attempt", os.environ.get("GITHUB_RUN_ATTEMPT", "1"))),
        "workflow_run_head_sha": _arg(argv, "--workflow-run-head-sha", os.environ.get("GITHUB_SHA")),
        "container_image": _arg(argv, "--container-image"),
        "container_image_digest": _arg(argv, "--container-image-digest"),
        "runtime_config_digest": _arg(argv, "--runtime-config-digest"),
        "probe_version": _arg(argv, "--probe-version", PROBE_VERSION),
        "policy_version": _arg(argv, "--policy-version", POLICY_VERSION),
        "challenge_nonce": _arg(argv, "--challenge-nonce", os.environ.get("CHALLENGE_NONCE")),
        "verification_identity": "github-actions-probe",
        "verified_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
        "valid_from": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
        "valid_until": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 86400)),
        "network_policy": "none",
        "simulated": False,
        "isolation_verified": all(checks.values()),
        **checks,
        "claims": ["filesystem write confinement", "no cross-project mount", "no secret env vars",
                   "network namespace has no egress", "cgroup memory/pid limits present",
                   "child process termination works", "temporary cleanup works"],
        "limitations": ["finite synthetic probe; does not prove absence of all kernel/container escapes",
                        "does not establish safety of arbitrary untrusted code",
                        "provider execution evidence and independent review still required"],
    }
    core = {k: v for k, v in body.items() if k not in ("evidence_digest", "provider_evidence")}
    body["evidence_digest"] = "sha256:" + hashlib.sha256(
        json.dumps(core, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return body

def main(argv=None):
    proof = build_proof(argv)
    print(json.dumps(proof, indent=2, sort_keys=True))
    return 0 if proof["isolation_verified"] else 2

if __name__ == "__main__":
    sys.exit(main())
