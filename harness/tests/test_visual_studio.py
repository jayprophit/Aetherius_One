import copy
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from harness import visual_studio as V
from harness.approvals import Approvals
from harness.policy import Policy


def graph(nodes, edges=None, project="p1", mode="no_code"):
    return {"schema": V.GRAPH_SCHEMA, "project": {"id": project, "name": "Test"}, "mode": mode,
            "nodes": nodes, "edges": edges or []}


def node(nid, bid, params=None):
    return {"id": nid, "block_id": bid, "params": params or {}, "position": {"x": 0, "y": 0}}


def edge(eid, src, sp, dst, dp, kind="data", **kw):
    d = {"id": eid, "from": src, "from_port": sp, "to": dst, "to_port": dp, "connection_type": kind}
    d.update(kw)
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.workspace = os.path.join(self.root, "workspace")
        os.makedirs(self.workspace)
        self.engine = V.VisualExecutionEngine(self.root, agent="genesis", workspace=self.workspace)

    def tearDown(self):
        self.tmp.cleanup()


class TestRegistryAndGraph(Base):
    def test_every_executable_block_has_real_callable(self):
        reg = V.default_registry()
        blocks = reg.list_blocks()
        self.assertGreaterEqual(len(blocks), 20)
        for b in blocks:
            if b["executable"]:
                self.assertEqual(b["status"], "implemented")
        # Explicitly non-executable blocks are visible but never claim executable.
        self.assertFalse(reg.get("core.quantum.circuit").executable)
        self.assertFalse(reg.get("core.code.custom").executable)
        self.assertEqual(reg.get("core.code.custom").status, "preserved_custom_code")

    def test_block_registry_extensible_and_manifest(self):
        reg = V.default_registry()
        reg.register(V.BlockDefinition(
            block_id="domain.custom.echo", name="Echo", description="Echo input",
            category="custom", version="1.0.0", inputs=(V.Port("x", "text", "input"),),
            outputs=(V.Port("value", "text", "output"),),
            implementation=lambda params, inputs, ctx: {"value": inputs["x"]}))
        self.assertIn("domain.custom.echo", [b["block_id"] for b in reg.list_blocks(category="custom")])
        self.assertEqual(reg.manifest()["schema"], V.REGISTRY_SCHEMA)

    def test_execute_arithmetic_graph(self):
        g = graph([
            node("a", "core.data.constant", {"value": 2}),
            node("b", "core.data.constant", {"value": 3}),
            node("sum", "core.math.add"),
        ], [
            edge("e1", "a", "value", "sum", "a"),
            edge("e2", "b", "value", "sum", "b"),
        ])
        plan = V.validate_graph(g)
        self.assertEqual(plan["order"][-1], "sum")
        result = self.engine.execute(g)
        self.assertEqual(result["outputs"]["sum"]["value"], 5.0)
        self.assertEqual(result["passes"], 1)

    def test_typed_connection_validation_rejects_incompatible(self):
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

    def test_execution_connection_requires_execution_ports(self):
        g = graph([
            node("a", "core.data.constant", {"value": 2}),
            node("b", "core.data.constant", {"value": 3}),
        ], [edge("e1", "a", "value", "b", "value", kind="execution")])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g)

    def test_cycle_rejected_without_feedback(self):
        g = graph([
            node("add1", "core.math.add"),
            node("add2", "core.math.add"),
        ], [
            edge("e1", "add1", "value", "add2", "a"),
            edge("e2", "add2", "value", "add1", "a"),
        ])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g)

    def test_parameters_schema_validated(self):
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(graph([node("x", "core.math.add", {"unknown": 1})]))
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(graph([node("x", "core.variables.get")]))  # missing name
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(graph([node("x", "core.variables.get", {"name": 5})]))

    def test_mode_switch_preserves_graph(self):
        g = graph([node("a", "core.data.constant", {"value": 1})], mode="no_code")
        out = V.switch_mode(g, "touch_first")
        self.assertEqual(out["mode"], "touch_first")
        self.assertEqual(out["nodes"], g["nodes"])
        self.assertEqual(g["mode"], "no_code")
        with self.assertRaises(V.GraphValidationError):
            V.switch_mode(g, "not-a-mode")


class TestExecution(Base):
    def test_logic_variables_and_modes(self):
        g2 = graph([
            node("one", "core.data.constant", {"value": 1}),
            node("set", "core.variables.set", {"name": "x"}),
            node("check", "core.test.assert_true"),
            node("cond", "core.logic.equals"),
            node("oneb", "core.data.constant", {"value": 1}),
        ], [
            edge("e1", "one", "value", "set", "value"),
            edge("e2", "set", "value", "cond", "a"),
            edge("e3", "oneb", "value", "cond", "b"),
            edge("e4", "cond", "value", "check", "condition"),
        ])
        r = self.engine.execute(g2)
        self.assertEqual(r["variables"]["x"], 1)
        self.assertTrue(r["outputs"]["check"]["value"])
        g3 = graph([node("get", "core.variables.get", {"name": "x"})])
        self.assertEqual(self.engine.execute(g3, variables={"x": 7})["outputs"]["get"]["value"], 7)
        self.assertEqual(V.switch_mode(g2, "ai_assisted")["mode"], "ai_assisted")

    def test_divide_by_zero_and_nonfinite_rejected(self):
        g = graph([
            node("a", "core.data.constant", {"value": 1}),
            node("b", "core.data.constant", {"value": 0}),
            node("div", "core.math.divide"),
        ], [edge("e1", "a", "value", "div", "a"), edge("e2", "b", "value", "div", "b")])
        with self.assertRaises(V.VisualExecutionError):
            self.engine.execute(g)
        g2 = graph([
            node("a", "core.data.constant", {"value": float("nan")}),
            node("b", "core.data.constant", {"value": 1}),
            node("add", "core.math.add"),
        ], [edge("e1", "a", "value", "add", "a"), edge("e2", "b", "value", "add", "b")])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g2)

    def test_bounded_feedback_loop(self):
        g = graph([
            node("one", "core.data.constant", {"value": 1}),
            node("add", "core.math.add"),
            node("set", "core.variables.set", {"name": "n"}),
        ], [
            edge("e1", "one", "value", "add", "b"),
            edge("e2", "add", "value", "set", "value"),
            edge("e3", "set", "value", "add", "a", kind="feedback", initial=0, max_iterations=3),
        ])
        r = self.engine.execute(g)
        self.assertEqual(r["variables"]["n"], 3.0)
        self.assertEqual(r["passes"], 3)

    def test_feedback_requires_bound_and_pure_blocks(self):
        g = graph([
            node("one", "core.data.constant", {"value": 1}),
            node("add", "core.math.add"),
            node("set", "core.variables.set", {"name": "n"}),
        ], [
            edge("e1", "one", "value", "add", "b"),
            edge("e2", "add", "value", "set", "value"),
            edge("e3", "set", "value", "add", "a", kind="feedback", initial=0, max_iterations=0),
        ])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g)
        g2 = graph([
            node("w", "core.files.write_text", {"path": "out.txt"}),
            node("add", "core.math.add"),
            node("one", "core.data.constant", {"value": 1}),
        ], [
            edge("e1", "one", "value", "add", "a"),
            edge("e2", "add", "value", "w", "text"),
            edge("e3", "w", "path", "add", "b", kind="feedback", initial=0, max_iterations=2),
        ])
        with self.assertRaises(V.GraphValidationError):
            V.validate_graph(g2)

    def test_file_blocks_workspace_confinement_and_permissions(self):
        gw = graph([node("text", "core.data.constant", {"value": "hello"}),
                    node("write", "core.files.write_text", {"path": "notes/out.txt"})],
                   [edge("e1", "text", "value", "write", "text")])
        self.engine.execute(gw)
        with open(os.path.join(self.workspace, "notes", "out.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "hello")
        gr = graph([node("read", "core.files.read_text", {"path": "notes/out.txt"}),
                    node("hello", "core.data.constant", {"value": "hello"}),
                    node("assert", "core.test.assert_equal")],
                   [edge("e1", "read", "text", "assert", "actual"),
                    edge("e2", "hello", "value", "assert", "expected")])
        self.assertTrue(self.engine.execute(gr)["outputs"]["assert"]["value"])
        bad = graph([node("read", "core.files.read_text", {"path": "../escape.txt"})])
        with self.assertRaises(V.VisualExecutionError):
            self.engine.execute(bad)
        # researcher L1 cannot write_file (L3)
        engineer = V.VisualExecutionEngine(self.root, agent="researcher", workspace=self.workspace)
        with self.assertRaises(V.VisualPermissionDenied):
            engineer.execute(gw)

    def test_owner_approval_via_authoritative_approvals(self):
        reg = V.default_registry()
        reg.register(V.BlockDefinition(
            block_id="custom.push", name="Push", description="approval test", category="custom",
            version="1.0.0", inputs=(), outputs=(V.Port("done", "boolean", "output"),),
            implementation=lambda params, inputs, ctx: {"done": True},
            action="git_push", pure=False))
        eng = V.VisualExecutionEngine(self.root, agent="genesis", registry=reg)
        g = graph([node("push", "custom.push")])
        with self.assertRaises(V.VisualPermissionDenied):
            eng.execute(g)
        approvals = Approvals(self.root)
        req = approvals.request("genesis", "git_push", "p1", uses=1)
        approvals.decide(req["id"], "owner", True)
        out = eng.execute(g, approval_ids={"push": req["id"]})
        self.assertTrue(out["outputs"]["push"]["done"])
        with self.assertRaises(V.VisualPermissionDenied):
            eng.execute(g, approval_ids={"push": req["id"]})

    def test_optional_ai_adapter_and_tests_ui(self):
        g = graph([
            node("prompt", "core.data.constant", {"value": "summarise"}),
            node("ai", "core.ai.invoke", {"adapter": "local-test"}),
        ], [edge("e1", "prompt", "value", "ai", "prompt")])
        with self.assertRaises(V.VisualExecutionError):
            self.engine.execute(g)
        eng = V.VisualExecutionEngine(self.root, agent="genesis",
                                      adapters={"local-test": lambda req: {"echo": req["prompt"]}})
        self.assertEqual(eng.execute(g)["outputs"]["ai"]["response"], {"echo": "summarise"})
        ui = graph([node("b", "core.ui.button", {"label": "Run", "action": "run"})])
        self.assertEqual(self.engine.execute(ui)["outputs"]["b"]["component"],
                         {"type": "button", "label": "Run", "action": "run"})

    def test_non_executable_blocks_rejected(self):
        custom = graph([node("c", "core.code.custom", {"language": "python", "source": "print(1)"})])
        self.assertEqual(custom["nodes"][0]["params"]["source"], "print(1)")
        with self.assertRaises(V.NotExecutableError):
            self.engine.execute(custom)
        quant = graph([node("q", "core.quantum.circuit")])
        with self.assertRaises(V.NotExecutableError):
            self.engine.execute(quant)


class TestProjectStore(Base):
    def test_project_history_and_rollback_persist(self):
        store = V.VisualProjectStore(self.root)
        g1 = graph([node("a", "core.data.constant", {"value": 1})])
        g2 = graph([node("a", "core.data.constant", {"value": 2})])
        store.save("p1", g1)
        store.save("p1", g2)
        self.assertEqual(store.get("p1")["nodes"][0]["params"]["value"], 2)
        self.assertEqual(store.get("p1", 1)["nodes"][0]["params"]["value"], 1)
        self.assertEqual(len(store.list_revisions("p1")), 2)
        store.rollback("p1", 1)
        self.assertEqual(store.get("p1")["nodes"][0]["params"]["value"], 1)
        store2 = V.VisualProjectStore(self.root)
        self.assertEqual(store2.get("p1")["nodes"][0]["params"]["value"], 1)
        with self.assertRaises(V.VisualStudioError):
            store.save("wrong", g1)


if __name__ == "__main__":
    unittest.main()
