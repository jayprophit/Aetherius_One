#!/usr/bin/env python3
"""Stage 109B.2/109C clean-runner qualification: Aetherius ONE ProgrammeControlStore
-> Hive Mind node -> Ergynth engineering capability service -> bounded execution.

Env:
  STAGE109_ERGINTH_DIR  checkout of Ergynth at 747dc78c (native isolation enabled) (tools/ergynth_capability_server.py)
  STAGE109_HIVE_DIR     checkout of hive-mind-rea-template at 082d6d8c

Scope of this qualification: Aetherius ONE -> Hive node -> Ergynth capability service.
Agent-Bridge is NOT in this path (its engineering.file_read path is qualified separately
by Stage 108); no claim of Agent-Bridge involvement is made for these capabilities.
"""
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from harness.federation_orchestration import FEDERATION_PROTOCOL, FederationOrchestrator, OrchestrationError  # noqa: E402
from harness.programme_control import ProgrammeControlStore  # noqa: E402

ERG_DIR = os.environ.get("STAGE109_ERGINTH_DIR", "")
HIVE_DIR = os.environ.get("STAGE109_HIVE_DIR", "")
ENVELOPE_VERIFY = {"expected_source_runtime": "Ergynth",
                   "expected_protocol_version": "ergynth.engineering-capability/v1"}

APP_SOURCE = "LIMIT = 10\n\n\ndef clamp(value):\n    return min(value, LIMIT)\n"
TEST_SOURCE = ("import unittest\nfrom src.app import clamp\n\n\n"
               "class ClampTests(unittest.TestCase):\n"
               "    def test_clamp_positive(self):\n        self.assertEqual(clamp(3), 3)\n\n\n"
               "if __name__ == '__main__':\n    unittest.main()\n")


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def http_json(url, token=None, method="GET", body=None, timeout=15):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def start_process(argv, env, ready_prefix="READY "):
    proc = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    line = proc.stdout.readline().strip()
    if not line.startswith(ready_prefix):
        err = (proc.stderr.read() or "")[:800]
        proc.kill()
        raise RuntimeError("process failed to start: %r %s" % (line, err))
    return proc, line


def task_body(task_id, title, capability, payload, verify=None):
    return {"task_id": task_id, "title": title, "project": "Aetherius-OS", "priority": "P1",
            "acceptance_criteria": ["capability result passes evidence verification"],
            "evidence_required": ["federation evidence record"],
            "execution_environment": "qualification", "source_refs": ["STAGE109B"],
            "federation_capability": capability,
            "federation_payload": payload,
            "federation_verify": verify if verify is not None else dict(ENVELOPE_VERIFY)}


def main():
    if not ERG_DIR or not Path(ERG_DIR, "tools", "ergynth_capability_server.py").is_file():
        raise SystemExit("STAGE109_ERGINTH_DIR checkout required")
    if not HIVE_DIR or not Path(HIVE_DIR, "federation", "node.py").is_file():
        raise SystemExit("STAGE109_HIVE_DIR checkout required")
    checks = {}
    details = {}
    procs = []
    try:
        with tempfile.TemporaryDirectory(prefix="stage109b-") as td:
            td = Path(td)
            ws = td / "workspace"
            (ws / "src").mkdir(parents=True)
            (ws / "tests").mkdir()
            (ws / "src" / "app.py").write_text(APP_SOURCE, encoding="utf-8")
            (ws / "src" / "unused.py").write_text("VALUE = 0\n", encoding="utf-8")
            (ws / "tests" / "test_app.py").write_text(TEST_SOURCE, encoding="utf-8")
            (ws / "README.md").write_text("# fixture repository\n", encoding="utf-8")
            cap_token = secrets.token_hex(16)
            node_token = secrets.token_hex(16)

            # 1. Ergynth capability service (loopback, token from env, fixed root)
            cap_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", ERG_CAP_TOKEN=cap_token, ERG_CAP_ROOT=str(ws))
            cap_proc, _line = start_process(
                [sys.executable, str(Path(ERG_DIR, "tools", "ergynth_capability_server.py")),
                 "--root", str(ws), "--port", "0"], cap_env)
            procs.append(cap_proc)
            cap_port = int(_line.split()[1])
            cap_url = "http://127.0.0.1:%d" % cap_port
            health = http_json(cap_url + "/health")
            checks["ergynth_capability_service_health"] = bool(health.get("ok")) and len(health.get("capabilities", [])) == 9

            # 2. Independent Hive Mind node forwarding the engineering capabilities
            node_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
                            STAGE109_HIVE_DIR=HIVE_DIR, STAGE109_NODE_ID="node-ergynth-eng",
                            STAGE109_NODE_PROJECT="Ergynth", STAGE109_NODE_STATE=str(td / "node-state.json"),
                            STAGE109_NODE_TOKEN=node_token, STAGE109_NODE_PORT="0",
                            ERG_CAP_URL=cap_url, ERG_CAP_TOKEN=cap_token, STAGE109_AGENT_ID="hive-eng-1")
            node_proc, _line = start_process([sys.executable, str(HERE / "stage109_hive_node.py")], node_env)
            procs.append(node_proc)
            node_endpoint = _line.split()[2]
            descriptor = http_json(node_endpoint + "/discover")
            checks["hive_node_registers_nine_engineering_capabilities"] = (
                descriptor.get("project_id") == "Ergynth"
                and len([c for c in descriptor.get("capabilities", []) if c.startswith("engineering.")]) == 9)

            # 3. Aetherius ONE authoritative programme control + federation orchestration
            state_dir = str(td / "programme-state")
            store = ProgrammeControlStore(state_dir)
            orch = FederationOrchestrator(store, "aetherius-one-stage109b")
            orch.register_peer(node_endpoint, node_token, expect_project="Ergynth")
            checks["capability_discovered_by_programme_orchestrator"] = (
                "engineering.work_package" in orch.capability_map()
                and "engineering.implement" in orch.capability_map())

            def run(task_id, title, capability, payload, verify=None):
                store.register_task(task_body(task_id, title, capability, payload, verify), session="aetherius-one-stage109b")
                outcome = orch.dispatch_task(task_id, capability=capability, payload=payload,
                                             verify=verify if verify is not None else dict(ENVELOPE_VERIFY))
                evidence = None
                if outcome.get("ok"):
                    evidence = orch.evidence_for(task_id)["evidence"]["result"]
                return outcome, evidence

            # 4. discover
            out, env = run("TASK-109B-001", "Discover fixture repository", "engineering.discover", {"max_files": 50})
            details["discover"] = {"ok": out.get("ok"), "evidence_digest": out.get("evidence_digest")}
            files = [f["path"] for f in env["result"]["files"]] if env else []
            checks["discover_completed_through_programme_control"] = (
                bool(out.get("ok")) and "src/app.py" in files and "tests/test_app.py" in files)

            # 5. source_read
            out, env = run("TASK-109B-002", "Read source file", "engineering.source_read", {"path": "src/app.py"})
            checks["source_read_returns_file_with_digest"] = (
                bool(out.get("ok")) and "def clamp" in env["result"]["content"]
                and env["result"]["sha256"] == hashlib.sha256(APP_SOURCE.encode()).hexdigest())

            # 6. test_discover
            out, env = run("TASK-109B-003", "Discover tests", "engineering.test_discover", {})
            checks["test_discover_finds_fixture_tests"] = bool(out.get("ok")) and env["result"]["tests"] == ["tests/test_app.py"]

            # 7. work_package validation
            wp = {"task_id": "TASK-109B-001", "requirement_id": "REQ-109B-1",
                  "goal": "Raise clamp limit in fixture repository and confirm tests",
                  "repository": "fixture/repo", "base_commit": "747dc78c1af70001",
                  "allowed_paths": ["src", "tests"], "acceptance_criteria": ["tests pass after edit"],
                  "capabilities": ["engineering.discover", "engineering.source_read", "engineering.implement",
                                   "engineering.test_execute", "engineering.verify", "engineering.checkpoint"],
                  "budget": {"max_steps": 8}, "deadline_seconds": 300}
            out, env = run("TASK-109B-004", "Validate work package", "engineering.work_package", wp)
            checks["work_package_validated_with_digest"] = (
                bool(out.get("ok")) and env["result"]["work_package_id"].startswith("wp_")
                and env["result"]["work_package_digest"].startswith("sha256:"))

            # 8. bounded implement (fixture edit inside allowed_paths)
            out, env = run("TASK-109B-005", "Apply bounded edit", "engineering.implement",
                           {"edits": [{"path": "src/app.py", "find": "LIMIT = 10", "replace": "LIMIT = 25"}],
                            "allowed_paths": ["src"]})
            changed = env["result"]["changed"] if env else []
            checks["implement_applied_within_allowed_paths"] = (
                bool(out.get("ok")) and len(changed) == 1 and changed[0]["path"] == "src/app.py"
                and "LIMIT = 25" in (ws / "src" / "app.py").read_text(encoding="utf-8"))
            details["implement_diff_digest"] = env["result"]["diff_digest"] if env else None

            # 9. restricted test execution (real subprocess on the clean runner)
            out, env = run("TASK-109B-006", "Execute restricted unittest run", "engineering.test_execute",
                           {"argv": ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"],
                            "timeout_seconds": 60, "include_paths": ["src", "tests"]})
            details["test_execute"] = {"status": env["result"]["status"] if env else None,
                                       "exit_code": env["result"]["exit_code"] if env else None}
            checks["test_execute_ran_and_passed"] = (
                bool(out.get("ok")) and env["result"]["status"] == "passed" and env["result"]["exit_code"] == 0)

            sandbox = (env or {}).get("result", {}).get("sandbox", {})
            details["sandbox"] = sandbox
            checks["test_execute_isolated_explicit_selection"] = (
                sandbox.get("mode") == "bwrap" and sandbox.get("network") == "isolated"
                and sandbox.get("explicit_selection") is True and sandbox.get("files_copied") == 3)

            # 10. checkpoint + verify
            out, env = run("TASK-109B-007", "Write checkpoint", "engineering.checkpoint",
                           {"task_id": "TASK-109B-001", "note": ("after implement and passed tests" if checks["test_execute_ran_and_passed"] else "diagnostic snapshot; test not passed"), "files": ["src/app.py"]})
            checkpoint_id = env["result"]["checkpoint"]["checkpoint_id"] if env else None
            checks["checkpoint_written_with_digest"] = bool(out.get("ok")) and bool(checkpoint_id)
            out, env = run("TASK-109B-008", "Verify checkpoint", "engineering.verify", {"checkpoint_id": checkpoint_id, "expected_task_id": "TASK-109B-001"})
            checks["checkpoint_digest_verified"] = bool(out.get("ok")) and env["result"]["digest_valid"] is True

            # 11. structured refusals propagate through the federation as capability errors
            def raw_task(task_id, capability, payload):
                req = {"protocol_version": FEDERATION_PROTOCOL, "task_id": task_id,
                       "source_node": "aetherius-one", "source_project": "Aetherius_One",
                       "target_node": "node-ergynth-eng", "target_project": "Ergynth",
                       "capability": capability, "payload": payload, "trust_token": node_token}
                return http_json(node_endpoint + "/task", method="POST", body=req)

            r = raw_task("neg-escape", "engineering.source_read", {"path": "../../etc/passwd"})
            checks["path_traversal_refused_structurally"] = (
                r.get("output", {}).get("ok") is False and r["output"]["error"]["code"] in ("path_escape", "invalid_path"))
            r = raw_task("neg-outside", "engineering.implement",
                         {"edits": [{"path": "README.md", "content": "x"}], "allowed_paths": ["src"]})
            checks["write_outside_allowed_paths_refused"] = (
                r.get("output", {}).get("ok") is False and r["output"]["error"]["code"] == "permission_denied")
            checks["refused_write_left_repository_unchanged"] = (ws / "README.md").read_text() == "# fixture repository\n"
            r = raw_task("neg-argv", "engineering.test_execute", {"argv": ["bash", "-c", "id"]})
            checks["invalid_test_argv_refused"] = (
                r.get("output", {}).get("ok") is False and r["output"]["error"]["code"] == "permission_denied")
            # wrong capability-service token via a second node
            bad_env = dict(node_env, STAGE109_NODE_STATE=str(td / "node-bad.json"), STAGE109_NODE_PORT="0",
                           STAGE109_NODE_ID="node-bad-token", ERG_CAP_TOKEN="wrong-token")
            bad_proc, _line = start_process([sys.executable, str(HERE / "stage109_hive_node.py")], bad_env)
            procs.append(bad_proc)
            bad_endpoint = _line.split()[2]
            r = http_json(bad_endpoint + "/task", method="POST", body={
                "protocol_version": FEDERATION_PROTOCOL, "task_id": "neg-token",
                "source_node": "aetherius-one", "source_project": "Aetherius_One",
                "target_node": "node-bad-token", "target_project": "Ergynth",
                "capability": "engineering.discover", "payload": {}, "trust_token": node_token})
            checks["wrong_capability_token_refused"] = (
                r.get("output", {}).get("ok") is False
                and r["output"].get("error", {}).get("code") in ("invalid_authentication", "permission_denied"))

            # 12. duplicate suppression (orchestrator + node wire)
            dup = orch.dispatch_task("TASK-109B-002", capability="engineering.source_read",
                                     payload={"path": "src/app.py"}, verify=dict(ENVELOPE_VERIFY))
            checks["duplicate_dispatch_suppressed_by_orchestrator"] = bool(dup.get("duplicate_suppressed"))
            fed_id = "raw-dup-task"
            wire = {"protocol_version": FEDERATION_PROTOCOL, "task_id": fed_id, "source_node": "x",
                    "source_project": "Aetherius_One", "target_node": "node-ergynth-eng",
                    "target_project": "Ergynth", "capability": "engineering.source_read",
                    "payload": {"path": "README.md"}, "trust_token": node_token}
            first = http_json(node_endpoint + "/task", method="POST", body=wire)
            second = http_json(node_endpoint + "/task", method="POST", body=wire)
            checks["duplicate_wire_task_suppressed"] = bool(second.get("duplicate_suppressed")) and first.get("status") == "completed"

            # 13. restart recovery: fresh store/orchestrator over the same state store
            store2 = ProgrammeControlStore(state_dir)
            orch2 = FederationOrchestrator(store2, "restarted-stage109b")
            recovered = store2.get_task("TASK-109B-005")
            ev = orch2.evidence_for("TASK-109B-005")
            checks["programme_state_survives_restart"] = (
                recovered["status"] == "completed" and ev["digest_valid"])

            # 14. no credentials in evidence records
            evidence_dir = Path(orch.evidence_dir)
            leaked = False
            for path in evidence_dir.glob("*.json"):
                text = path.read_text(encoding="utf-8")
                if cap_token in text or node_token in text:
                    leaked = True
            checks["no_credentials_in_evidence"] = not leaked
            details["programme_tasks"] = sorted(t["task_id"] for t in store.list_tasks()["tasks"])
    finally:
        for proc in procs:
            try:
                if proc.poll() is None:
                    proc.terminate(); proc.wait(timeout=5)
            except Exception:
                try: proc.kill()
                except Exception: pass
    report = {"schema": "aetherius.stage109b-engineering-federation-qualification/v1",
              "classification": "SAME_HOST_INDEPENDENT_PROCESSES_AETHERIUS_ONE_TO_HIVE_TO_ERGYNTH_CAPABILITY_SERVICE",
              "note": "Agent-Bridge is not part of this path; Stage 108 qualified filesystem read separately.",
              "protocol_versions": {"hive": FEDERATION_PROTOCOL, "ergynth_capability": "ergynth.engineering-capability/v1"},
              "checks": checks, "details": details, "ok": all(checks.values()),
              "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    Path("stage109-engineering-report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    print(json.dumps({"ok": report["ok"], "checks_total": len(checks),
                      "failed_checks": sorted(k for k, v in checks.items() if not v)}, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
