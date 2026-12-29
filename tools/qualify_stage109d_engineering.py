#!/usr/bin/env python3
"""Stage 109D qualification: the four-component Agent-Bridge engineering federation route.

Aetherius ONE ProgrammeControlStore -> Hive node -> Agent-Bridge capability proxy ->
Ergynth capability service -> isolated sandbox -> evidence -> programme control.

The Hive node never receives the Ergynth upstream credential; it authenticates only to
the Agent-Bridge proxy with a scoped client token. If the proxy is unavailable the node
returns a structured transport error and does NOT fall back to direct Ergynth access.
The Stage 109B direct-route qualification (run 52214847858) remains separate evidence.
"""
import hashlib, json, os, secrets, socket, subprocess, sys, tempfile, time, urllib.error, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from harness.federation_orchestration import FEDERATION_PROTOCOL, FederationOrchestrator, OrchestrationError  # noqa: E402
from harness.programme_control import ProgrammeControlStore  # noqa: E402

ERG_DIR = os.environ.get("STAGE109_ERGINTH_DIR", "")
HIVE_DIR = os.environ.get("STAGE109_HIVE_DIR", "")
AB_DIR = os.environ.get("STAGE109_AGENT_BRIDGE_DIR", "")
CAPS = ["engineering.discover", "engineering.source_read", "engineering.test_discover", "engineering.plan",
        "engineering.work_package", "engineering.implement", "engineering.test_execute",
        "engineering.verify", "engineering.checkpoint"]
VERIFY = {"expected_source_runtime": "Ergynth", "expected_protocol_version": "ergynth.engineering-capability/v1"}
APP_SOURCE = "LIMIT = 10\n\n\ndef clamp(value):\n    return min(value, LIMIT)\n"
TEST_SOURCE = ("import unittest\nfrom pathlib import Path\nfrom src.app import clamp\n\n\nclass ClampTests(unittest.TestCase):\n"
               "    def test_clamp(self):\n        self.assertEqual(clamp(3), 3)\n"
               "    def test_unselected_inputs(self):\n        self.assertFalse(Path('unselected').exists())\n")


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def http_json(url, token=None, method="GET", body=None, timeout=20):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def start(argv, env, prefix="READY "):
    proc = subprocess.Popen(argv, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    line = proc.stdout.readline().strip()
    if not line.startswith(prefix):
        err = (proc.stderr.read() or "")[:800]; proc.kill()
        raise RuntimeError("process start failed: %r %s" % (line, err))
    return proc, line


def task_body(task_id, capability, payload, verify=None):
    return {"task_id": task_id, "title": "Stage 109D " + capability, "project": "Aetherius-OS",
            "priority": "P1", "acceptance_criteria": ["verified capability result through proxy route"],
            "evidence_required": ["federation evidence"], "execution_environment": "qualification",
            "source_refs": ["STAGE109D"], "federation_capability": capability,
            "federation_payload": payload, "federation_verify": verify or dict(VERIFY)}


def start_proxy(port, state_path, cap_url, upstream_token, tokens_json, env_base):
    env = dict(env_base, PYTHONDONTWRITEBYTECODE="1", AB_CAP_UPSTREAM=cap_url,
               AB_CAP_UPSTREAM_TOKEN=upstream_token, AB_CAP_TOKENS=tokens_json,
               AB_CAP_STATE=str(state_path), AB_CAP_TIMEOUT="30")
    return start([sys.executable, str(Path(AB_DIR, "capability_proxy.py")), "--host", "127.0.0.1",
                  "--port", str(port), "--state", str(state_path)], env)


def main():
    for name, d, marker in (("STAGE109_ERGINTH_DIR", ERG_DIR, "tools/ergynth_capability_server.py"),
                            ("STAGE109_HIVE_DIR", HIVE_DIR, "federation/node.py"),
                            ("STAGE109_AGENT_BRIDGE_DIR", AB_DIR, "capability_proxy.py")):
        if not d or not Path(d, marker).is_file():
            raise SystemExit(name + " checkout required")
    checks, details, procs = {}, {}, []
    try:
        with tempfile.TemporaryDirectory(prefix="stage109d-") as td:
            td = Path(td)
            ws = td / "workspace"; (ws / "src").mkdir(parents=True); (ws / "tests").mkdir()
            (ws / "src" / "app.py").write_text(APP_SOURCE, encoding="utf-8")
            (ws / "tests" / "test_app.py").write_text(TEST_SOURCE, encoding="utf-8")
            (ws / "README.md").write_text("# fixture\n", encoding="utf-8")
            (ws / "unselected").mkdir()
            (ws / "unselected" / "fixture.txt").write_text("not an authorised test input", encoding="utf-8")
            upstream_token = secrets.token_hex(16)
            client_token = secrets.token_hex(16)
            scoped_token = secrets.token_hex(16)
            expired_token = secrets.token_hex(16)
            node_token = secrets.token_hex(16)
            # 1. Ergynth capability service
            cenv = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", ERG_CAP_TOKEN=upstream_token, ERG_CAP_ROOT=str(ws))
            cap_proc, cline = start([sys.executable, str(Path(ERG_DIR, "tools", "ergynth_capability_server.py")),
                                     "--root", str(ws), "--port", "0"], cenv)
            procs.append(cap_proc)
            cap_url = "http://127.0.0.1:%d" % int(cline.split()[1])
            checks["ergynth_service_healthy"] = bool(http_json(cap_url + "/health").get("ok"))
            # 2. Agent-Bridge capability proxy (loopback, scoped tokens)
            proxy_port = free_port()
            state_path = td / "proxy-state.json"
            tokens = {client_token: {"capabilities": CAPS},
                      scoped_token: {"capabilities": ["engineering.discover"]},
                      expired_token: {"capabilities": ["engineering.discover"], "expires_at": time.time() - 60}}
            proxy_proc, _ = start_proxy(proxy_port, state_path, cap_url, upstream_token, json.dumps(tokens), os.environ)
            procs.append(proxy_proc)
            proxy_url = "http://127.0.0.1:%d" % proxy_port
            phe = http_json(proxy_url + "/health")
            checks["agent_bridge_proxy_healthy"] = bool(phe.get("ok")) and phe.get("loopback_only") is True
            # 3. Hive node pointing ONLY at the proxy (no upstream credential in its environment)
            nenv = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", STAGE109_HIVE_DIR=HIVE_DIR,
                        STAGE109_NODE_ID="node-ergynth-eng", STAGE109_NODE_PROJECT="Ergynth",
                        STAGE109_NODE_STATE=str(td / "node-state.json"), STAGE109_NODE_TOKEN=node_token,
                        STAGE109_NODE_PORT="0", STAGE109_PROXY_URL=proxy_url,
                        STAGE109_PROXY_TOKEN=client_token, STAGE109_AGENT_ID="hive-eng-1")
            nenv.pop("ERG_CAP_TOKEN", None); nenv.pop("ERG_CAP_URL", None)
            node_proc, nline = start([sys.executable, str(HERE / "stage109_hive_node.py")], nenv)
            procs.append(node_proc)
            node_endpoint = nline.split()[2]
            checks["hive_node_has_no_upstream_credential"] = ("ERG_CAP_TOKEN" not in nenv)
            # 4. Aetherius ONE orchestration
            store = ProgrammeControlStore(str(td / "programme-state"))
            orch = FederationOrchestrator(store, "aetherius-one-stage109d")
            orch.register_peer(node_endpoint, node_token, expect_project="Ergynth")
            checks["nine_capabilities_discovered_via_proxy_route"] = all(c in orch.capability_map() for c in CAPS)

            def run(task_id, capability, payload, verify=None):
                store.register_task(task_body(task_id, capability, payload, verify), session="aetherius-one-stage109d")
                out = orch.dispatch_task(task_id, capability=capability, payload=payload, verify=verify or dict(VERIFY))
                env = orch.evidence_for(task_id)["evidence"]["result"] if out.get("ok") else None
                return out, env

            out, env = run("TASK-109D-001", "engineering.discover", {"max_files": 50})
            checks["discover_completed_through_proxy"] = bool(out.get("ok")) and "src/app.py" in [f["path"] for f in env["result"]["files"]]
            # NOTE: proxy injects its own "proxy" block into the envelope returned to the node handler.
            details["discover_transport"] = env.get("transport") if env else None
            checks["transport_route_recorded"] = (env or {}).get("transport", {}).get("route") == "agent_bridge_proxy"
            checks["proxy_correlation_present"] = bool((env or {}).get("proxy", {}).get("correlation_id"))
            out, env = run("TASK-109D-002", "engineering.source_read", {"path": "src/app.py"})
            checks["source_read_sha_matches"] = bool(out.get("ok")) and env["result"]["sha256"] == hashlib.sha256(APP_SOURCE.encode()).hexdigest()
            out, env = run("TASK-109D-003", "engineering.test_discover", {})
            checks["test_discover_lists_fixture_tests"] = bool(out.get("ok")) and env["result"]["tests"] == ["tests/test_app.py"]
            wp = {"task_id": "TASK-109D-001", "requirement_id": "REQ-109D-1", "goal": "Raise clamp limit in fixture repo",
                  "repository": "fixture/repo", "base_commit": "9f059169606e1ab2", "allowed_paths": ["src", "tests"],
                  "acceptance_criteria": ["tests pass after edit"],
                  "capabilities": ["engineering.discover", "engineering.source_read", "engineering.implement",
                                   "engineering.test_execute", "engineering.verify", "engineering.checkpoint"],
                  "budget": {"max_steps": 8}, "deadline_seconds": 300}
            out, env = run("TASK-109D-004", "engineering.work_package", wp)
            checks["work_package_digest_returned"] = bool(out.get("ok")) and env["result"]["work_package_id"].startswith("wp_")
            edit_payload={"edits": [{"path": "src/app.py", "find": "LIMIT = 10", "replace": "LIMIT = 25"}],
                          "allowed_paths": ["src"]}
            out, env = run("TASK-109D-005", "engineering.implement", edit_payload)
            checks["bounded_implement_through_proxy"] = bool(out.get("ok")) and "LIMIT = 25" in (ws / "src" / "app.py").read_text()
            details["implement_diff_digest"] = env["result"]["diff_digest"] if env else None
            # An exact, scoped receipt lookup is a read-only reconciliation
            # path. It must not issue a second edit or disclose another caller's
            # result. Bind to the actual Hive transport's emitted operation ID.
            transport = (env or {}).get("transport") or {}
            receipt_body = {"payload": edit_payload, "task_id": "", "agent_id": "hive-eng-1",
                            "idempotency_key": transport.get("idempotency_key"),
                            "correlation_id": transport.get("correlation_id")}
            before_calls = http_json(proxy_url + "/health").get("upstream_calls")
            before_edit = (ws / "src" / "app.py").read_bytes()
            receipt = http_json(proxy_url + "/v1/receipt/engineering.implement", client_token,
                                method="POST", body=receipt_body)
            checks["exact_proxy_receipt_preserves_effect_evidence"] = (
                receipt.get("ok") is True and receipt.get("duplicate_suppressed") is True
                and receipt.get("evidence_digest") == (env or {}).get("evidence_digest")
                and receipt.get("result", {}).get("diff_digest") == details["implement_diff_digest"])
            try:
                http_json(proxy_url + "/v1/receipt/engineering.implement", client_token,
                          method="POST", body={**receipt_body, "agent_id": "another-agent"})
                checks["conflicting_proxy_receipt_refused"] = False
            except urllib.error.HTTPError as exc:
                checks["conflicting_proxy_receipt_refused"] = exc.code == 409
            checks["proxy_receipt_never_reinvokes_effect"] = (
                http_json(proxy_url + "/health").get("upstream_calls") == before_calls
                and (ws / "src" / "app.py").read_bytes() == before_edit)
            out, env = run("TASK-109D-006", "engineering.test_execute",
                           {"argv": ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"],
                            "timeout_seconds": 60, "include_paths": ["src", "tests"]})
            details["test_execute"] = {k: env["result"].get(k) for k in ("status", "exit_code")} if env else None
            details["sandbox"] = env["result"].get("sandbox") if env else None
            checks["isolated_test_execution_passed"] = bool(out.get("ok")) and env["result"]["status"] == "passed" and env["result"]["exit_code"] == 0
            checks["sandbox_bwrap_network_isolated"] = bool(env) and env["result"].get("sandbox", {}).get("mode") == "bwrap" and env["result"]["sandbox"].get("network") == "isolated"
            checks["explicit_sandbox_input_selection"] = (bool(env) and env["result"].get("sandbox", {}).get("explicit_selection") is True
                and env["result"]["sandbox"].get("files_copied") == 2 and env["result"].get("status") == "passed")
            checks["test_execution_never_false_completed"] = (
                (store.get_task("TASK-109D-006")["status"] == "completed")
                == checks["isolated_test_execution_passed"])
            details["test_command_receipt"] = ({k: env["result"].get(k)
                for k in ("argv_sha256", "duration_ms", "stderr_tail")} if env else None)
            zero_payload = {"argv": ["python3", "-m", "unittest", "discover", "-s", "tests",
                                     "-p", "no_matching_tests_*.py"],
                            "timeout_seconds": 60, "include_paths": ["src", "tests"]}
            zero_out, _ = run("TASK-109D-ZERO", "engineering.test_execute", zero_payload)
            details["zero_test_execution"] = {"classification": zero_out.get("classification"),
                                               "completed": store.get_task("TASK-109D-ZERO")["status"] == "completed"}
            # Python 3.12+ exits nonzero for discovery with zero tests; older
            # versions can exit zero. The real provider receipt is checked below.
            checks["zero_test_not_accepted"] = (
                not zero_out.get("ok") and zero_out.get("classification") in ("failed", "test_count_unconfirmed")
                and not details["zero_test_execution"]["completed"])
            (ws / "tests" / "skip_only.py").write_text(
                "import unittest\n"
                "class SkipOnly(unittest.TestCase):\n"
                "    @unittest.skip('negative control')\n"
                "    def test_skip(self): pass\n", encoding="utf-8")
            skip_payload = {"argv": ["python3", "-m", "unittest", "discover", "-s", "tests",
                                     "-p", "skip_only.py"],
                            "timeout_seconds": 60, "include_paths": ["src", "tests"]}
            skip_out, _ = run("TASK-109D-SKIP", "engineering.test_execute", skip_payload)
            details["all_skipped_execution"] = {"classification": skip_out.get("classification"),
                                               "completed": store.get_task("TASK-109D-SKIP")["status"] == "completed"}
            checks["all_skipped_exit_zero_not_accepted"] = (
                not skip_out.get("ok") and skip_out.get("classification") == "test_count_unconfirmed"
                and not details["all_skipped_execution"]["completed"])
            before_no_scope = http_json(proxy_url + "/health").get("upstream_calls")
            no_scope, _ = run("TASK-109D-NOSCOPE", "engineering.test_execute",
                              {"argv": zero_payload["argv"]})
            checks["no_explicit_input_selection_not_dispatched"] = (
                not no_scope.get("ok") and no_scope.get("classification") == "invalid_test_request"
                and store.get_task("TASK-109D-NOSCOPE")["status"] != "completed"
                and http_json(proxy_url + "/health").get("upstream_calls") == before_no_scope)
            checkpoint_note = ("after implement and passed isolated tests" if checks["isolated_test_execution_passed"]
                               else "diagnostic snapshot only; isolated test did not pass")
            out, env = run("TASK-109D-007", "engineering.checkpoint",
                           {"task_id": "TASK-109D-001", "note": checkpoint_note, "files": ["src/app.py"]})
            checkpoint_id = env["result"]["checkpoint"]["checkpoint_id"] if env else None
            checks["checkpoint_created"] = bool(out.get("ok")) and bool(checkpoint_id)
            out, env = run("TASK-109D-008", "engineering.verify",
                           {"checkpoint_id": checkpoint_id, "expected_task_id": "TASK-109D-001"})
            checks["checkpoint_digest_verified"] = bool(out.get("ok")) and env["result"]["digest_valid"] is True
            out, env = run("TASK-109D-011", "engineering.plan",
                           {"goal": "Raise clamp limit in fixture repo and confirm tests",
                            "acceptance_criteria": ["tests pass after edit", "only src/app.py changed"]})
            plan = env["result"]["plan"] if env else None
            roles = [s["role"] for s in plan["steps"]] if plan else []
            def _canon_sha(obj):
                return "sha256:" + hashlib.sha256(
                    json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
            plan_verified = False
            if out.get("ok") and isinstance(plan, dict):
                recomputed = _canon_sha(plan)
                altered = dict(plan)
                altered["goal"] = str(plan.get("goal", "")) + " (altered)"
                plan_verified = (env["result"].get("plan_digest") == recomputed
                                 and _canon_sha(altered) != env["result"].get("plan_digest"))
                details["plan_digest_recomputed_match"] = env["result"].get("plan_digest") == recomputed
            checks["plan_completed_through_proxy"] = (bool(out.get("ok")) and
                roles == ["requirements_analyst", "backend_engineer", "test_engineer", "independent_reviewer"] and
                plan_verified)
            details["plan_digest"] = env["result"].get("plan_digest") if env else None
            # proxy traversal counters
            ph = http_json(proxy_url + "/health")
            details["proxy_health"] = {"requests": ph.get("requests"), "upstream_calls": ph.get("upstream_calls")}
            checks["proxy_served_engineering_requests"] = int(ph.get("requests", 0)) >= 8 and int(ph.get("upstream_calls", 0)) >= 8
            # negative proxy probes (direct HTTP, not through orchestrator)
            def proxy_post(cap, body, tok):
                req = urllib.request.Request(proxy_url + "/v1/capability/" + cap, data=json.dumps(body).encode(),
                                             method="POST", headers={"Content-Type": "application/json",
                                                                     **({"Authorization": "Bearer " + tok} if tok else {})})
                try:
                    with urllib.request.urlopen(req, timeout=10) as r: return r.status, json.loads(r.read().decode())
                except urllib.error.HTTPError as e: return e.code, json.loads(e.read().decode())
            st, _ = proxy_post("engineering.source_read", {"payload": {"path": "src/app.py"}, "idempotency_key": "scope-1"}, scoped_token)
            checks["proxy_rejects_out_of_scope_capability"] = st == 403
            st, body = proxy_post("engineering.discover", {"payload": {}, "idempotency_key": "exp-1"}, expired_token)
            checks["proxy_rejects_expired_token"] = st == 403 and body.get("error", {}).get("code") == "token_expired"
            st, _ = proxy_post("engineering.discover", {"payload": {}, "idempotency_key": "bad-1"}, "wrong-token")
            checks["proxy_rejects_invalid_token"] = st == 401
            st, _ = proxy_post("engineering.shell", {"payload": {}, "idempotency_key": "cap-1"}, client_token)
            checks["proxy_rejects_unknown_capability"] = st == 403
            # direct node wire probes through proxy route: traversal errors
            def raw_node(task_id, capability, payload):
                req = {"protocol_version": FEDERATION_PROTOCOL, "task_id": task_id, "source_node": "aetherius-one",
                       "source_project": "Aetherius_One", "target_node": "node-ergynth-eng",
                       "target_project": "Ergynth", "capability": capability, "payload": payload,
                       "trust_token": node_token}
                return http_json(node_endpoint + "/task", method="POST", body=req)
            zero_wire = raw_node("native-zero-test-count", "engineering.test_execute", zero_payload)
            skip_wire = raw_node("native-all-skip-count", "engineering.test_execute", skip_payload)
            zero_result = zero_wire.get("output", {}).get("result", {})
            skip_result = skip_wire.get("output", {}).get("result", {})
            details["zero_test_execution"]["wire_receipt"] = {k: zero_result.get(k) for k in
                ("status", "exit_code", "executed", "stderr_tail", "argv_sha256")}
            details["all_skipped_execution"]["wire_receipt"] = {k: skip_result.get(k) for k in
                ("status", "exit_code", "executed", "stderr_tail", "argv_sha256")}
            checks["native_zero_test_wire_confirmed"] = (
                zero_result.get("executed") is True and zero_result.get("exit_code") in (0, 5)
                and "Ran 0 tests" in (zero_result.get("stderr_tail") or ""))
            checks["native_all_skipped_wire_exit_zero_confirmed"] = (
                skip_result.get("executed") is True and skip_result.get("exit_code") == 0
                and "Ran 1 test" in (skip_result.get("stderr_tail") or "")
                and "OK (skipped=1)" in (skip_result.get("stderr_tail") or ""))
            r = raw_node("neg-escape", "engineering.source_read", {"path": "../../etc/passwd"})
            checks["path_traversal_refused_via_proxy"] = r.get("output", {}).get("ok") is False and r["output"]["error"]["code"] in ("path_escape", "invalid_path")
            r = raw_node("neg-argv", "engineering.test_execute", {"argv": ["bash", "-c", "id"]})
            checks["invalid_test_argv_refused_via_proxy"] = r.get("output", {}).get("ok") is False and r["output"]["error"]["code"] == "permission_denied"
            r = raw_node("neg-plan", "engineering.plan", {"goal": "x"})
            checks["invalid_plan_refused_via_proxy"] = (r.get("output", {}).get("ok") is False
                                                       and r["output"]["error"]["code"] == "invalid_request")
            # duplicate suppression at proxy: same logical task id => same derived idempotency key
            r1 = raw_node("dup-task", "engineering.discover", {"max_files": 20})
            r2 = raw_node("dup-task", "engineering.discover", {"max_files": 20})
            checks["duplicate_task_suppressed_via_proxy"] = (r1.get("output", {}).get("ok") is True and
                                                             (r2.get("duplicate_suppressed") is True or r2.get("output", {}).get("duplicate_suppressed") is True))
            ph_before = http_json(proxy_url + "/health").get("upstream_calls")
            # conflicting payload for same logical task id: node dedupes on task id, orchestrator blocks conflicts;
            # through orchestrator same task id + different payload must raise conflict
            try:
                orch.dispatch_task("TASK-109D-002", capability="engineering.source_read", payload={"path": "README.md"})
                conflict_refused = False
            except OrchestrationError as exc:
                conflict_refused = exc.code == "conflict"
            checks["conflicting_payload_refused_by_authority"] = conflict_refused
            # proxy interruption: NO silent direct fallback
            proxy_proc.terminate(); proxy_proc.wait(timeout=5)
            r = raw_node("proxy-down-1", "engineering.discover", {})
            checks["proxy_down_returns_structured_error_no_fallback"] = (
                r.get("output", {}).get("ok") is False and r["output"]["error"]["code"] == "proxy_unreachable")
            store.register_task(task_body("TASK-109D-NEG-PROXYDOWN", "engineering.discover", {}), session="aetherius-one-stage109d")
            out = orch.dispatch_task("TASK-109D-NEG-PROXYDOWN", capability="engineering.discover",
                                     payload={}, verify=dict(VERIFY))
            details["proxy_down_outcome"] = {"ok": out.get("ok"), "classification": out.get("classification")}
            checks["task_not_completed_while_proxy_down"] = (not out.get("ok")) and store.get_task("TASK-109D-NEG-PROXYDOWN")["status"] != "completed"
            # restart proxy on the same port/state and recover with a fresh task
            proxy_proc2, _ = start_proxy(proxy_port, state_path, cap_url, upstream_token, json.dumps(tokens), os.environ)
            procs.append(proxy_proc2)
            out, env = run("TASK-109D-009", "engineering.discover", {"max_files": 10})
            checks["recovered_after_proxy_restart"] = bool(out.get("ok"))
            # node-process restart keeps persisted node tasks
            node_proc.terminate(); node_proc.wait(timeout=5)
            node_proc2, nline2 = start([sys.executable, str(HERE / "stage109_hive_node.py")], nenv)
            procs.append(node_proc2)
            endpoint2 = nline2.split()[2]
            checks["hive_node_restart_persisted_tasks"] = http_json(endpoint2 + "/health").get("tasks", 0) >= 3
            orch.register_peer(endpoint2, node_token, expect_project="Ergynth")
            out, env = run("TASK-109D-010", "engineering.source_read", {"path": "README.md"})
            checks["new_task_after_all_restarts"] = bool(out.get("ok")) and "# fixture" in env["result"]["content"]
            # restart recovery of the authoritative programme store
            store2 = ProgrammeControlStore(str(td / "programme-state"))
            orch2 = FederationOrchestrator(store2, "restarted-stage109d")
            checks["programme_state_survives_restart"] = (store2.get_task("TASK-109D-001")["status"] == "completed"
                                                           and orch2.evidence_for("TASK-109D-001")["digest_valid"])
            # secrets never in evidence files
            leaked = False
            for path in Path(orch.evidence_dir).glob("*.json"):
                text = path.read_text(encoding="utf-8")
                if any(tok in text for tok in (upstream_token, client_token, node_token, scoped_token, expired_token)):
                    leaked = True
            checks["no_credentials_in_evidence"] = not leaked
            # proxy state never stores tokens
            state_text = state_path.read_text(encoding="utf-8")
            checks["proxy_state_has_no_credentials"] = not any(t in state_text for t in (upstream_token, client_token, node_token))
    finally:
        for proc in procs:
            try:
                if proc.poll() is None:
                    proc.terminate(); proc.wait(timeout=5)
            except Exception:
                try: proc.kill()
                except Exception: pass
    report = {"schema": "aetherius.stage109d-engineering-federation-qualification/v1",
              "classification": "SAME_HOST_INDEPENDENT_PROCESSES_FOUR_COMPONENT_AETHERIUS_ONE_HIVE_AGENT_BRIDGE_ERGYNTH",
              "note": "Direct-route evidence (Stage 109B, run 52214847858) remains separate; Hive node holds no upstream credential on this route.",
              "checks": checks, "details": details, "ok": all(v is True for v in checks.values()),
              "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    Path("stage109d-engineering-report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n")
    bad = sorted(k for k, v in checks.items() if v is not True)
    print(json.dumps({"ok": report["ok"], "checks_total": len(checks), "failed_checks": bad}, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
