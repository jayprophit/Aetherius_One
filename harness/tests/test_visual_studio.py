import copy
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import visual_studio as V
from harness import visual_service as SVC
from harness.approvals import Approvals
from harness.policy import Policy
from harness.tool_boundary import ToolBoundary

VERIFIER = lambda actor, proof: proof == "proof:" + actor


def graph(nodes, edges=None, project="p1", mode="no_code"):
    return {"schema": V.GRAPH_SCHEMA, "project": {"id": project, "name": "Test"}, "mode": mode,
            "nodes": nodes, "edges": edges or []}


def node(nid, bid, params=None, version="1.0.0"):
    return {"id": nid, "block_id": bid, "version": version, "params": params or {},
            "position": {"x": 0, "y": 0}}


def edge(eid, src, sp, dst, dp, kind="data", **kw):
    d = {"id": eid, "from": src, "from_port": sp, "to": dst, "to_port": dp, "connection_type": kind}
    d.update(kw)
    return d


def custom(reg, bid, inputs, outputs, impl, *, action="read_file", pure=True, cost=0, version="1.0.0", params=None):
    b = V.BlockDefinition(
        block_id=bid, name=bid, description="test reviewed block", category="custom",
        version=version, inputs=tuple(inputs), outputs=tuple(outputs), implementation=impl,
        parameters=params or {}, action=action, pure=pure, cost_tokens=cost, trust="reviewed_plugin",
        provenance="implementer-reviewed-test", licence="MIT")
    digest = b.manifest()["provenance_digest"]
    reg.register(b, actor="owner", approved_digest=digest)
    return b


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.workspace = os.path.join(self.root, "workspace")
        os.makedirs(self.workspace)
        self.engine = V.VisualExecutionEngine(
            self.root, agent="genesis", identity_verifier=VERIFIER,
            workspace=self.workspace, budget_limit=0)

    def tearDown(self):
        self.tmp.cleanup()

    def run_graph(self, g, **kw):
        return self.engine.execute(g, actor_proof="proof:genesis", **kw)


class TestRegistryAndValidation(Base):
    def test_registry_real_implementations_and_trust_boundary(self):
        reg = V.default_registry()
        blocks = reg.list_blocks()
        self.assertGreaterEqual(len(blocks), 28)
        for b in blocks:
            if b["executable"]:
                self.assertEqual(b["status"], "implemented")
        self.assertFalse(reg.get("core.quantum.circuit", "0.1.0").executable)
        self.assertFalse(reg.get("core.code.custom", "1.0.0").executable)
        # Untrusted executable code cannot be constructed or registered.
        with self.assertRaises(V.BlockRegistryError):
            V.BlockDefinition(block_id="custom.evil", name="x", description="x", category="x",
                              version="1.0.0", inputs=(), outputs=(), implementation=lambda p, i, c: {},
                              trust="untrusted_plugin")
        b = V.BlockDefinition(block_id="custom.plug", name="x", description="x", category="x",
                              version="1.0.0", inputs=(), outputs=(), implementation=lambda p, i, c: {},
                              trust="reviewed_plugin", provenance="reviewed", licence="MIT")
        reg2 = V.BlockRegistry()
        with self.assertRaises(V.BlockRegistryError):
            reg2.register(b, actor="owner", approved_digest="wrong")
        reg2.register(b, actor="owner", approved_digest=b.manifest()["provenance_digest"])
        with self.assertRaises(V.BlockRegistryError):
            reg2.register(V.BlockDefinition(block_id="custom.b", name="x", description="x", category="x",
                                            version="1.0.0", inputs=(), outputs=(), implementation=lambda p, i, c: {}),
                          actor="not-builtin")

    def test_explicit_version_pinning_required(self):
        g = graph([{"id": "a", "block_id": "core.data.constant", "params": {"value": 1}}])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g)
        g2 = graph([node("a", "core.data.constant", {"value": 1}, version="9.9.9")])
        with self.assertRaises(V.BlockRegistryError):
            V.validate_graph(g2)

    def test_execute_arithmetic_through_tool_boundary_and_ledger(self):
        g = graph([
            node("a", "core.data.constant", {"value": 2}),
            node("b", "core.data.constant", {"value": 3}),
            node("sum", "core.math.add"),
        ], [edge("e1", "a", "value", "sum", "a"), edge("e2", "b", "value", "sum", "b")])
        result = self.run_graph(g, execution_id="run-1")
        self.assertEqual(result["outputs"]["sum"]["value"], 5.0)
        self.assertTrue(result["simulated_isolation"])
        self.assertEqual(len(result["executed"]), 3)
        rid = result["executed"][-1]["tool_request_id"]
        rec = self.engine.tool_boundary.request_record(rid)
        self.assertEqual(rec["status"], "completed")
        ledger = self.engine.ledger.get("run-1")
        self.assertEqual(ledger["status"], "completed")
        self.assertEqual(len(ledger["tool_receipts"]), 3)
        self.assertIn("sum:1", ledger["checkpoints"])
        # Reusing a completed execution id without resume fails closed.
        with self.assertRaises(V.VisualExecutionError):
            self.run_graph(g, execution_id="run-1")

    def test_identity_authentication_fail_closed(self):
        g = graph([node("a", "core.data.constant", {"value": 1})])
        with self.assertRaises(V.VisualPermissionDenied):
            self.engine.execute(g)
        with self.assertRaises(V.VisualPermissionDenied):
            self.engine.execute(g, actor_proof="wrong")
        eng2 = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=lambda a, p: "allow")
        with self.assertRaises(V.VisualPermissionDenied):
            eng2.execute(g, actor_proof="x")

    def test_policy_unexpected_decision_fails_closed(self):
        g = graph([node("a", "core.data.constant", {"value": 1})])
        old = self.engine.policy.check
        self.engine.policy.check = lambda agent, action: "unexpected"
        try:
            with self.assertRaises(V.VisualPermissionDenied):
                self.run_graph(g)
        finally:
            self.engine.policy.check = old

    def test_typed_connections_required_inputs_duplicate_inputs(self):
        g = graph([
            node("a", "core.data.constant", {"value": 2}),
            node("b", "core.data.constant", {"value": 3}),
            node("add", "core.math.add"),
            node("not", "core.logic.not"),
        ], [
            edge("e1", "a", "value", "add", "a"),
            edge("e2", "b", "value", "add", "b"),
            edge("e3", "add", "value", "not", "a"),
        ])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g)
        # Required input missing.
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(graph([node("add", "core.math.add")]))
        # Duplicate connections to one input rejected.
        g2 = graph([
            node("a", "core.data.constant", {"value": 1}),
            node("b", "core.data.constant", {"value": 2}),
            node("add", "core.math.add"),
        ], [
            edge("e1", "a", "value", "add", "a"),
            edge("e2", "b", "value", "add", "a"),
            edge("e3", "a", "value", "add", "b"),
        ])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g2)

    def test_condition_security_physical_ai_delegation_and_execution_connections(self):
        # Condition false skips the downstream node; true executes it.
        for flag, expect_skipped in ((False, True), (True, False)):
            g = graph([
                node("flag", "core.data.constant", {"value": flag}),
                node("check", "core.test.assert_true"),
            ], [edge("e1", "flag", "value", "check", "condition", kind="condition")])
            res = self.run_graph(g)
            self.assertEqual("check" in res["skipped"], expect_skipped)
        # Execution ports order start -> end.
        g = graph([node("s", "core.control.start"), node("e", "core.control.end")],
                  [edge("x", "s", "trigger", "e", "trigger", kind="execution")])
        res = self.run_graph(g)
        self.assertTrue(res["outputs"]["e"]["done"])
        self.assertEqual([x["node"] for x in res["executed"]], ["s", "e"])
        # Security connection fails closed on false (any-typed custom blocks).
        reg = V.default_registry()
        custom(reg, "custom.sec.src", [], [V.Port("value", "any", "output")],
               lambda p, i, c: {"value": p.get("ok")}, pure=True,
               params={"ok": {"type": "boolean", "default": True}})
        custom(reg, "custom.sec.dst", [V.Port("value", "any", "input")], [V.Port("value", "boolean", "output")],
               lambda p, i, c: {"value": True}, pure=True)
        eng = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER, registry=reg)
        for ok, should_fail in ((True, False), (False, True)):
            g = graph([node("src", "custom.sec.src", {"ok": ok}, version="1.0.0"),
                       node("dst", "custom.sec.dst", version="1.0.0")],
                      [edge("s", "src", "value", "dst", "value", kind="security")])
            if should_fail:
                with self.assertRaises(V.VisualPermissionDenied):
                    eng.execute(g, actor_proof="proof:genesis")
            else:
                self.assertTrue(eng.execute(g, actor_proof="proof:genesis")["outputs"]["dst"]["value"])
        # Physical typed connection and rejection of ordinary data into physical port.
        custom(reg, "custom.phys.src", [], [V.Port("value", "physical", "output")],
               lambda p, i, c: {"value": {"value": 1, "unit": "m"}}, pure=True)
        custom(reg, "custom.phys.dst", [V.Port("value", "physical", "input")],
               [V.Port("value", "number", "output")],
               lambda p, i, c: {"value": i["value"]["value"]}, pure=True)
        eng2 = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER, registry=reg)
        g = graph([node("s", "custom.phys.src", version="1.0.0"), node("d", "custom.phys.dst", version="1.0.0")],
                  [edge("p", "s", "value", "d", "value", kind="physical")])
        self.assertEqual(eng2.execute(g, actor_proof="proof:genesis")["outputs"]["d"]["value"], 1)
        g_bad = graph([node("s", "custom.phys.src", version="1.0.0"), node("d", "core.test.assert_equal")],
                      [edge("p", "s", "value", "d", "actual", kind="physical")])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g_bad, reg)
        # ai_delegation target must be AI category; ordinary target rejected.
        g_bad_ai = graph([node("a", "core.data.constant", {"value": "x"}),
                          node("add", "core.math.add")],
                         [edge("a", "a", "value", "add", "a", kind="ai_delegation")])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g_bad_ai)
        # Valid AI delegation works with a local adapter.
        eng3 = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER,
                                       adapters={"local": lambda r: {"echo": r["prompt"]}})
        g_ai = graph([node("p", "core.data.constant", {"value": "go"}), node("ai", "core.ai.invoke", {"adapter": "local"})],
                     [edge("a", "p", "value", "ai", "prompt", kind="ai_delegation")])
        self.assertEqual(eng3.execute(g_ai, actor_proof="proof:genesis")["outputs"]["ai"]["response"], {"echo": "go"})

    def test_graph_size_and_execution_limits(self):
        g = graph([node("a", "core.data.constant", {"value": 1}),
                   node("b", "core.data.constant", {"value": 2}),
                   node("c", "core.data.constant", {"value": 3})])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g, max_nodes=2)
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g, max_graph_bytes=100)
        # Node time limit via injected clock.
        ticks = iter([0, 0, 0, 0, 2, 2, 2, 2])
        eng = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER,
                                      clock=lambda: next(ticks, 2), max_node_seconds=1)
        with self.assertRaises(V.VisualExecutionError):
            eng.execute(graph([node("a", "core.data.constant", {"value": 1})]),
                        actor_proof="proof:genesis")
        # Output byte limit.
        eng2 = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER,
                                       max_output_bytes=10)
        with self.assertRaises(V.VisualExecutionError):
            eng2.execute(graph([node("a", "core.data.constant", {"value": "x" * 100})]),
                         actor_proof="proof:genesis")

    def test_domain_types_and_nested_nonfinite_rejected(self):
        self.assertFalse(V.value_matches_type(float("nan"), "any"))
        self.assertFalse(V.value_matches_type([1, float("inf")], "list"))
        self.assertFalse(V.value_matches_type({"value": 1, "unit": "m", "x": float("nan")}, "physical"))
        self.assertFalse(V.value_matches_type(2, "ternary"))
        self.assertFalse(V.value_matches_type({"qubits": 0}, "quantum"))
        self.assertTrue(V.value_matches_type({"value": 1, "unit": "m"}, "physical"))
        self.assertTrue(V.value_matches_type(-1, "ternary"))
        self.assertTrue(V.value_matches_type("read_file", "permission"))
        g = graph([node("a", "core.data.constant", {"value": [1, float("nan")]})])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g)

    def test_mode_switch_preserves_graph(self):
        g = graph([node("a", "core.data.constant", {"value": 1})], mode="no_code")
        out = V.switch_mode(g, "touch_first")
        self.assertEqual(out["mode"], "touch_first")
        self.assertEqual(out["nodes"], g["nodes"])
        self.assertEqual(g["mode"], "no_code")
        with self.assertRaises(V.GraphValidationError):
            V.switch_mode(g, "not-a-mode")


class TestExecutionHardening(Base):
    def test_budget_service_enforced_for_paid_block(self):
        reg = V.default_registry()
        custom(reg, "custom.paid", [], [V.Port("value", "number", "output")],
               lambda p, i, c: {"value": 1}, cost=5)
        g = graph([node("p", "custom.paid", version="1.0.0")])
        with tempfile.TemporaryDirectory() as root2:
            eng0 = V.VisualExecutionEngine(root2, agent="genesis", identity_verifier=VERIFIER,
                                           registry=reg, budget_limit=0)
            with self.assertRaises(V.VisualBudgetExceeded):
                eng0.execute(g, actor_proof="proof:genesis")
            eng1 = V.VisualExecutionEngine(root2, agent="genesis", identity_verifier=VERIFIER,
                                           registry=reg, budget_limit=10)
            out = eng1.execute(g, actor_proof="proof:genesis")
            self.assertEqual(out["outputs"]["p"]["value"], 1)
            self.assertEqual(eng1.budget_status() if hasattr(eng1, "budget_status") else
                             eng1.budget.exec_store.read()["budgets"]["usage"]["global"], 5)

    def test_approval_bound_to_graph_node_pass_and_not_consumed_on_preflight_failure(self):
        reg = V.default_registry()
        custom(reg, "custom.push", [], [V.Port("done", "boolean", "output")],
               lambda p, i, c: {"done": True}, action="git_push", pure=False)
        eng = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER, registry=reg)
        g = graph([node("push", "custom.push", version="1.0.0")])
        binding = V.approval_binding(g, "push", registry=reg)
        approvals = Approvals(self.root)
        req = approvals.request("genesis", "git_push", "p1", uses=1,
                                resource=binding["resource"], payload_digest=binding["payload_digest"])
        approvals.decide(req["id"], "owner", True)
        # A different graph revision (params/identity) is not covered by the approval.
        g_other = graph([node("push", "custom.push", version="1.0.0")], project="p2")
        with self.assertRaises(V.VisualPermissionDenied):
            eng.execute(g_other, actor_proof="proof:genesis", approval_ids={"push": req["id"]})
        # A later preflight failure must not consume an earlier approval.
        g_bad = graph([node("push", "custom.push", version="1.0.0"),
                       node("q", "core.quantum.circuit", version="0.1.0")])
        b_bad = V.approval_binding(g_bad, "push", registry=reg)
        req2 = approvals.request("genesis", "git_push", "p1", uses=1,
                                 resource=b_bad["resource"], payload_digest=b_bad["payload_digest"])
        approvals.decide(req2["id"], "owner", True)
        with self.assertRaises(V.NotExecutableError):
            eng.execute(g_bad, actor_proof="proof:genesis", approval_ids={"push": req2["id"]})
        rec = approvals.store.read("approvals")["items"][req2["id"]]
        self.assertEqual(rec["state"], "approved")
        self.assertEqual(rec["uses_left"], 1)
        # Exact grant succeeds once and cannot be replayed.
        out = eng.execute(g, actor_proof="proof:genesis", approval_ids={"push": req["id"]})
        self.assertTrue(out["outputs"]["push"]["done"])
        with self.assertRaises(V.VisualPermissionDenied):
            eng.execute(g, actor_proof="proof:genesis", approval_ids={"push": req["id"]})

    def test_approval_checked_consumed_each_feedback_pass(self):
        reg = V.default_registry()
        custom(reg, "custom.approve_add",
               [V.Port("a", "number", "input"), V.Port("b", "number", "input")],
               [V.Port("value", "number", "output")],
               lambda p, i, c: {"value": i["a"] + i["b"]}, action="git_push", pure=True)
        eng = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER, registry=reg)
        g = graph([
            node("one", "core.data.constant", {"value": 1}),
            node("add", "custom.approve_add", version="1.0.0"),
            node("set", "core.variables.set", {"name": "n"}),
        ], [
            edge("e1", "one", "value", "add", "b"),
            edge("e2", "add", "value", "set", "value"),
            edge("e3", "set", "value", "add", "a", kind="feedback", initial=0, max_iterations=2),
        ])
        approvals = Approvals(self.root)
        ids = {}
        for p in (1, 2):
            b = V.approval_binding(g, "add", pass_index=p, registry=reg)
            req = approvals.request("genesis", "git_push", "p1", uses=1,
                                    resource=b["resource"], payload_digest=b["payload_digest"])
            approvals.decide(req["id"], "owner", True)
            ids["add:%d" % p] = req["id"]
        res = eng.execute(g, actor_proof="proof:genesis", approval_ids=ids)
        self.assertEqual(res["variables"]["n"], 2.0)
        items = approvals.store.read("approvals")["items"]
        self.assertTrue(all(items[ids[k]]["state"] == "consumed" for k in ids))

    def test_bounded_feedback_per_edge_and_unrelated_not_repeated(self):
        g = graph([
            node("one", "core.data.constant", {"value": 1}),
            node("add", "core.math.add"),
            node("set", "core.variables.set", {"name": "n"}),
            node("unrelated", "core.data.constant", {"value": 99}),
        ], [
            edge("e1", "one", "value", "add", "b"),
            edge("e2", "add", "value", "set", "value"),
            edge("e3", "set", "value", "add", "a", kind="feedback", initial=0, max_iterations=2),
        ])
        res = self.run_graph(g)
        self.assertEqual(res["variables"]["n"], 2.0)
        self.assertEqual(res["passes"], 2)
        unrelated_runs = [e for e in res["executed"] if e["node"] == "unrelated"]
        self.assertEqual(len(unrelated_runs), 1)
        loop_runs = [e for e in res["executed"] if e["node"] == "add"]
        self.assertEqual(len(loop_runs), 2)

    def test_workspace_atomic_write_backup_confinement_and_denial(self):
        gw = graph([node("text", "core.data.constant", {"value": "hello"}),
                    node("write", "core.files.write_text", {"path": "notes/out.txt"})],
                   [edge("e1", "text", "value", "write", "text")])
        self.run_graph(gw)
        gw2 = graph([node("text", "core.data.constant", {"value": "world"}),
                     node("write", "core.files.write_text", {"path": "notes/out.txt"})],
                    [edge("e1", "text", "value", "write", "text")])
        self.run_graph(gw2)
        with open(os.path.join(self.workspace, "notes", "out.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "world")
        with open(os.path.join(self.workspace, "notes", "out.txt.bak"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "hello")
        gr = graph([node("read", "core.files.read_text", {"path": "notes/out.txt"}),
                    node("world", "core.data.constant", {"value": "world"}),
                    node("assert", "core.test.assert_equal")],
                   [edge("e1", "read", "text", "assert", "actual"),
                    edge("e2", "world", "value", "assert", "expected")])
        self.assertTrue(self.run_graph(gr)["outputs"]["assert"]["value"])
        for bad in ("../escape.txt", "/etc/passwd", "a/../../escape.txt"):
            with self.assertRaises((V.VisualExecutionError, V.GraphValidationError, V.VisualPermissionDenied)):
                self.run_graph(graph([node("read", "core.files.read_text", {"path": bad})]))
        # Symlink escape is refused by O_NOFOLLOW traversal.
        try:
            os.symlink("/tmp", os.path.join(self.workspace, "link"))
            gsym = graph([node("write", "core.files.write_text", {"path": "link/escape.txt"}),
                          node("text", "core.data.constant", {"value": "x"})],
                         [edge("e1", "text", "value", "write", "text")])
            with self.assertRaises(V.VisualExecutionError):
                self.run_graph(gsym)
        except (OSError, NotImplementedError):
            pass
        # Researcher L1 denied write_file by authoritative policy/ToolBoundary.
        eng = V.VisualExecutionEngine(self.root, agent="researcher", identity_verifier=VERIFIER,
                                      workspace=self.workspace)
        with self.assertRaises(V.VisualPermissionDenied):
            eng.execute(gw, actor_proof="proof:researcher")

    def test_execution_receipts_ledger_and_resume(self):
        reg = V.default_registry()
        state = {"count": 0, "flaky": 0}
        custom(reg, "custom.count", [], [V.Port("value", "number", "output")],
               lambda p, i, c: (state.__setitem__("count", state["count"] + 1) or {"value": 7}), pure=True)
        def flaky(p, i, c):
            state["flaky"] += 1
            if state["flaky"] == 1:
                raise V.VisualExecutionError("transient first-run failure")
            return {"value": i["value"]}
        custom(reg, "custom.flaky", [V.Port("value", "number", "input")],
               [V.Port("value", "number", "output")], flaky, pure=True)
        eng = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER, registry=reg)
        g = graph([node("c", "custom.count", version="1.0.0"),
                   node("f", "custom.flaky", version="1.0.0")],
                  [edge("e", "c", "value", "f", "value")])
        with self.assertRaises(V.VisualExecutionError):
            eng.execute(g, actor_proof="proof:genesis", execution_id="resume-1")
        rec = eng.ledger.get("resume-1")
        self.assertEqual(rec["status"], "failed")
        self.assertIn("c:1", rec["checkpoints"])
        self.assertEqual(state["count"], 1)
        out = eng.execute(g, actor_proof="proof:genesis", execution_id="resume-1", resume=True)
        self.assertEqual(out["outputs"]["f"]["value"], 7)
        # c was not re-executed because its durable checkpoint was restored.
        self.assertEqual(state["count"], 1)
        self.assertEqual(eng.ledger.get("resume-1")["status"], "completed")

    def test_project_history_access_control_and_persistence(self):
        store = V.VisualProjectStore(self.root, identity_verifier=VERIFIER)
        g1 = graph([node("a", "core.data.constant", {"value": 1})])
        g2 = graph([node("a", "core.data.constant", {"value": 2})])
        with self.assertRaises(V.VisualPermissionDenied):
            store.save("p1", g1, "genesis", "wrong")
        store.save("p1", g1, "genesis", "proof:genesis")
        store.save("p1", g2, "genesis", "proof:genesis")
        self.assertEqual(store.get("p1", "genesis", "proof:genesis")["nodes"][0]["params"]["value"], 2)
        self.assertEqual(store.get("p1", "genesis", "proof:genesis", revision=1)["nodes"][0]["params"]["value"], 1)
        self.assertEqual(len(store.list_revisions("p1", "genesis", "proof:genesis")), 2)
        with self.assertRaises(V.VisualPermissionDenied):
            store.get("p1", "other", "proof:other")
        with self.assertRaises(V.VisualPermissionDenied):
            store.save("p1", g1, "other", "proof:other")
        with self.assertRaises(V.VisualPermissionDenied):
            store.rollback("p1", 1, "other", "proof:other")
        store.rollback("p1", 1, "genesis", "proof:genesis")
        store2 = V.VisualProjectStore(self.root, identity_verifier=VERIFIER)
        self.assertEqual(store2.get("p1", "genesis", "proof:genesis")["nodes"][0]["params"]["value"], 1)

    def test_optional_ai_adapter_and_ui_descriptors(self):
        g = graph([node("prompt", "core.data.constant", {"value": "summarise"}),
                   node("ai", "core.ai.invoke", {"adapter": "local-test"})],
                  [edge("e1", "prompt", "value", "ai", "prompt")])
        with self.assertRaises(V.VisualExecutionError):
            self.run_graph(g)
        eng = V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER,
                                      adapters={"local-test": lambda req: {"echo": req["prompt"]}})
        self.assertEqual(eng.execute(g, actor_proof="proof:genesis")["outputs"]["ai"]["response"],
                         {"echo": "summarise"})
        ui = graph([node("b", "core.ui.button", {"label": "Run", "action": "run"})])
        self.assertEqual(self.run_graph(ui)["outputs"]["b"]["component"],
                         {"type": "button", "label": "Run", "action": "run"})

    def test_non_executable_blocks_rejected(self):
        custom_g = graph([node("c", "core.code.custom", {"language": "python", "source": "print(1)"})])
        with self.assertRaises(V.NotExecutableError):
            self.run_graph(custom_g)
        quant = graph([node("q", "core.quantum.circuit", version="0.1.0")])
        with self.assertRaises(V.NotExecutableError):
            self.run_graph(quant)

    def test_application_export_and_authenticated_browser_service_dispatch(self):
        ui_graph = graph([
            node("title", "core.ui.text", {"text": "Hello <world>"}),
            node("btn", "core.ui.button", {"label": "Run task", "action": "run"}),
            node("panel", "core.ui.panel", {"title": "Results"}),
        ])
        html = V.export_application_html(ui_graph, title="Demo App")
        self.assertIn("Hello &lt;world&gt;", html)
        self.assertIn("Run task", html)
        self.assertIn("function runAction", html)
        with self.assertRaises(V.VisualStudioError):
            V.export_application_html(graph([node("a", "core.data.constant", {"value": 1})]))
        svc = SVC.VisualExecutionService(
            lambda: V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER),
            VERIFIER)
        calc = graph([node("a", "core.data.constant", {"value": 4}),
                      node("b", "core.data.constant", {"value": 5}),
                      node("sum", "core.math.add")],
                     [edge("e1", "a", "value", "sum", "a"),
                      edge("e2", "b", "value", "sum", "b")])
        self.assertEqual(svc.dispatch("POST", "/api/visual/validate", {"graph": calc},
                                     "genesis", "proof:genesis")["order"][-1], "sum")
        bad = svc.dispatch("POST", "/api/visual/validate", {"graph": calc}, "genesis", "wrong")
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["error"], "authentication_failed")
        out = svc.dispatch("POST", "/api/visual/execute", {"graph": calc},
                           "genesis", "proof:genesis")
        self.assertTrue(out["ok"])
        self.assertEqual(out["result"]["outputs"]["sum"]["value"], 9.0)


    def test_service_rejects_non_boolean_resume(self):
        svc = SVC.VisualExecutionService(
            lambda: V.VisualExecutionEngine(self.root, agent="genesis", identity_verifier=VERIFIER),
            VERIFIER)
        for value in ("false", "true", 0, 1, None, [], {}):
            with self.subTest(value=value):
                out = svc.dispatch("POST", "/api/visual/execute",
                                   {"graph": {}, "resume": value}, "genesis", "proof:genesis")
                self.assertEqual(out, {"ok": False, "error": "resume_must_be_boolean"})

    def test_service_verifier_exception_fails_closed(self):
        def broken_verifier(actor, proof):
            raise RuntimeError("private verifier detail")
        def forbidden_factory():
            self.fail("unauthenticated request reached engine factory")
        svc = SVC.VisualExecutionService(forbidden_factory, broken_verifier)
        self.assertEqual(svc.dispatch("POST", "/api/visual/execute", {}, "genesis", "proof"),
                         {"ok": False, "error": "authentication_failed"})
        self.assertEqual(svc.dispatch(None, "/api/visual/execute", {}, "genesis", "proof"),
                         {"ok": False, "error": "method_not_allowed"})

    def test_service_errors_do_not_disclose_internal_details(self):
        for exc, expected in ((V.VisualStudioError("private path"), "visual_request_rejected"),
                              (RuntimeError("private detail"), "internal_error")):
            def broken_factory():
                raise exc
            svc = SVC.VisualExecutionService(broken_factory, VERIFIER)
            out = svc.dispatch("POST", "/api/visual/execute", {"graph": {}},
                               "genesis", "proof:genesis")
            self.assertEqual(out, {"ok": False, "error": expected})


if __name__ == "__main__":
    unittest.main()
