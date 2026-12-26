"""Stage 62 (S60-F002/F003/F008): injection-safe worker batch + durable go_task_save."""
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from harness import worker_batch as wb
from harness import worker_results as wr


class WorkerBatchValidationTests(unittest.TestCase):
    def test_single_worker_scope_is_validated(self):
        plan = wb.plan_batch("1", "batch-001", "harness.tests.test_tri_compute_vm", "")
        self.assertEqual(plan["workers"], 1)
        self.assertEqual(plan["tasks"][0]["worker_id"], "W-1")
        self.assertEqual(plan["tasks"][0]["scope"], "harness.tests.test_tri_compute_vm")
        self.assertEqual(plan["tasks"][0]["task_id"], "batch-001-T-1")

    def test_four_distinct_tasks_from_manifest(self):
        manifest = json.dumps([
            {"task_id": "t1", "scope": "harness.tests.test_ternary"},
            {"task_id": "t2", "scope": "harness.tests.test_compute_reference"},
            {"task_id": "t3", "scope": "harness.tests.test_acceptance_review"},
            {"task_id": "t4", "scope": "harness.tests.test_round23"},
        ])
        plan = wb.plan_batch("4", "batch-004", "", manifest)
        self.assertEqual(plan["workers"], 4)
        self.assertEqual(len({t["task_id"] for t in plan["tasks"]}), 4)
        self.assertEqual(len({t["scope"] for t in plan["tasks"]}), 4)
        out = wb.matrix_output(plan)
        decoded = json.loads(out)
        self.assertEqual(len(decoded["include"]), 4)
        self.assertTrue(decoded["include"][0]["worker_index"])

    def test_shell_injection_and_malformed_inputs_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            marker = Path(td) / "pwned"
            hostile = [
                f"harness.tests.test_x; touch {marker}",
                f"harness.tests.test_x && touch {marker}",
                f"$(touch {marker})",
                f"`touch {marker}`",
                "harness.tests.test_x\nrm -rf /",
                "harness.tests.test_x' OR '1'='1",
                'harness.tests.test_x"',
                "harness.tests.test_x | tee /etc/passwd",
                "../harness/tests/test_x",
                "harness.tests.test_x/../../etc/passwd",
                "harness.tests.test_",
                "-c import os",
                "harness.tests.test_x;id",
                "harness.tests.test_x\x00tail",
                "harness.tests.test_" + "a" * 200,
            ]
            for bad in hostile:
                with self.subTest(scope=bad):
                    with self.assertRaises(wb.InputValidationError):
                        wb.plan_batch("1", "batch-001", bad, "")
            for bad_batch in ["b;id", "b$(id)", "batch/1", "a" * 65, "-batch", "batch 1"]:
                with self.subTest(batch=bad_batch):
                    with self.assertRaises(wb.InputValidationError):
                        wb.plan_batch("1", bad_batch, "harness.tests.test_ternary", "")
            for bad_workers in ["0", "3", "9", "1;id", "$(id)", "1\n2", "a" * 100]:
                with self.subTest(workers=bad_workers):
                    with self.assertRaises(wb.InputValidationError):
                        wb.plan_batch(bad_workers, "batch-001", "harness.tests.test_ternary", "")
            self.assertFalse(marker.exists(), "hostile input must never execute")

    def test_duplicate_workloads_and_malformed_manifests_rejected(self):
        one = [{"task_id": "t1", "scope": "harness.tests.test_ternary"}]
        # Multiple workers with one scope (the legacy duplicate-workload bug) rejected.
        with self.assertRaises(wb.InputValidationError):
            wb.plan_batch("2", "batch-002", "harness.tests.test_ternary", "")
        # manifest size must match workers and scopes/task ids must be unique
        with self.assertRaises(wb.InputValidationError):
            wb.plan_batch("2", "batch-002", "", json.dumps(one))
        dup_scope = [
            {"task_id": "t1", "scope": "harness.tests.test_ternary"},
            {"task_id": "t2", "scope": "harness.tests.test_ternary"},
        ]
        with self.assertRaises(wb.InputValidationError):
            wb.plan_batch("2", "batch-002", "", json.dumps(dup_scope))
        dup_task = [
            {"task_id": "t1", "scope": "harness.tests.test_ternary"},
            {"task_id": "t1", "scope": "harness.tests.test_ternary_v2"},
        ]
        with self.assertRaises(wb.InputValidationError):
            wb.plan_batch("2", "batch-002", "", json.dumps(dup_task))
        for bad_manifest in [
            "{not json",
            "{}",
            "[]",
            json.dumps([{"task_id": "t1"}]),
            json.dumps([{"task_id": "t1", "scope": "harness.tests.test_ternary", "extra": "x"}]),
            json.dumps([{"task_id": "t1", "scope": "harness.tests.test_ternary"}, {"task_id": "t2", "scope": "harness.tests.test_ternary_v2"}] ) + " " * 9000,
            '[{"task_id":"t1","scope":"harness.tests.test_ternary","scope":"harness.tests.test_other"}]',
        ]:
            with self.subTest(manifest=bad_manifest[:40]):
                with self.assertRaises(wb.InputValidationError):
                    wb.plan_batch("1", "batch-002", "", bad_manifest)

    def test_cli_plan_uses_github_output_without_shell(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "gh_output"
            out.write_text("")
            old = dict(os.environ)
            try:
                os.environ.update({
                    "GITHUB_OUTPUT": str(out),
                    "WORKERS": "2",
                    "BATCH_ID": "batch-cli",
                    "SCOPE": "harness.tests.test_ternary",
                    "MANIFEST": json.dumps([
                        {"task_id": "alpha", "scope": "harness.tests.test_ternary"},
                        {"task_id": "beta", "scope": "harness.tests.test_compute_reference"},
                    ]),
                })
                self.assertEqual(wb.main(["plan"]), 0)
                text = out.read_text()
                self.assertIn("matrix=", text)
                line = [l for l in text.splitlines() if l.startswith("matrix=")][0]
                matrix = json.loads(line.split("=", 1)[1])
                self.assertEqual([t["task_id"] for t in matrix["include"]], ["alpha", "beta"])
                os.environ["SCOPE"] = "harness.tests.test_ternary;id"
                os.environ["WORKERS"] = "1"
                os.environ["MANIFEST"] = ""
                os.environ["BATCH_ID"] = "batch-cli"
                self.assertEqual(wb.main(["plan"]), 2)
                # Host workflow may legitimately set TASK_ID for the running worker; the CLI
                # must not mutate it while rejecting hostile input.
                self.assertEqual(os.environ.get("TASK_ID"), old.get("TASK_ID"))
            finally:
                os.environ.clear()
                os.environ.update(old)

    def test_workflow_never_interpolates_inputs_or_matrix_in_run_blocks(self):
        text = (ROOT / ".github/workflows/worker-batch.yml").read_text(encoding="utf-8")
        lines = text.splitlines()
        run_blocks = []
        i = 0
        while i < len(lines):
            line = lines[i]
            stripped = line.strip()
            if stripped.startswith("run: |"):
                indent = len(line) - len(line.lstrip())
                block = []
                i += 1
                while i < len(lines):
                    nxt = lines[i]
                    if nxt.strip() and (len(nxt) - len(nxt.lstrip())) <= indent:
                        break
                    block.append(nxt)
                    i += 1
                run_blocks.append("\n".join(block))
                continue
            if stripped.startswith("run: "):
                run_blocks.append(stripped[len("run: "):])
            i += 1
        self.assertGreaterEqual(len(run_blocks), 6)
        for block in run_blocks:
            for dangerous in ("${{ inputs.", "${{ matrix.", "${{ secrets.", "${GITHUB_ENV}"):
                self.assertNotIn(dangerous, block)
        self.assertIn("matrix: ${{ fromJson(needs.prepare.outputs.matrix) }}", text)
        self.assertIn("python3 -m harness.worker_batch plan", text)
        self.assertIn("python3 -m harness.worker_batch check-worker", text)
        self.assertIn("measured_overlap", text)
        self.assertIn("overlapping_pairs", text)


class GoTaskSaveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Path(self.tmp.name) / "worker-store"
        self.kw = dict(
            worker_id="W-1",
            task_id="TASK-001",
            parent_task_id="PARENT-000",
            batch_id="batch-001",
            repository="jayprophit/Aetherius_One",
            base_commit="a" * 64,
            input_digest="sha256:" + "b" * 64,
            raw_response={"answer": "42", "meta": {"trace": "ok"}},
            structured_deliverable={"summary": "forty-two"},
            provider="opencode-go",
            model="deepseek-v4.1-flash",
            started_at="2026-12-26T15:00:00Z",
            completed_at="2026-12-26T15:00:05Z",
            validation_status="validated",
            evidence_references=["programme/verification/decisions/INF-032.json"],
            resource_consumption={"tokens": 123, "seconds": 5},
            retry_state={"attempt": 1, "max_attempts": 3},
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_save_persists_all_required_fields_and_restricted_raw(self):
        view = wr.go_task_save(self.store, **self.kw)
        self.assertFalse(view["duplicate"])
        self.assertTrue(view["published"])
        for key in ("worker_id", "task_id", "parent_task_id", "batch_id", "repository", "base_commit",
                    "input_digest", "output_digest", "provider", "model", "started_at", "completed_at",
                    "structured_deliverable", "validation_status", "evidence_references",
                    "resource_consumption", "retry_state", "raw_response_ref", "raw_response_sha256"):
            self.assertIn(key, view, key)
        self.assertEqual(view["structured_deliverable"], {"summary": "forty-two"})
        self.assertRegex(view["output_digest"], r"^sha256:[0-9a-f]{64}$")
        raw = self.store / "raw" / "TASK-001.json"
        rec = self.store / "records" / "TASK-001.json"
        self.assertTrue(raw.is_file() and rec.is_file())
        self.assertEqual(stat.S_IMODE(raw.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(rec.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((self.store / "raw").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.store / "records").stat().st_mode), 0o700)
        loaded = wr.load_result(self.store, "TASK-001")
        self.assertEqual(loaded["output_digest"], view["output_digest"])

    def test_secrets_and_private_reasoning_are_never_persisted(self):
        # Assemble credential-shaped fixtures at runtime so the repository secret scanner
        # never sees literal token patterns in this test file.
        fake_sk = "s" + "k-" + "1234567890abcdef1234567890"
        fake_bearer = "Bearer " + "s" + "k-" + "abcdefghijklmnop"
        fake_ghp = "g" + "hp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
        kw = dict(self.kw)
        kw["raw_response"] = {
            "answer": "done",
            "thinking": "PRIVATE_PROVIDER_REASONING",
            "reasoning_content": "MORE_PRIVATE_THOUGHT",
            "api_key": fake_sk,
            "headers": {"Authorization": "Bearer abcdefghijklmnop", "X-Trace": "ok"},
            "nested": {"chain_of_thought": "hidden", "note": "Authorization: " + fake_bearer},
        }
        kw["structured_deliverable"] = {
            "summary": "safe", "reasoning": "SECRET_REASONING", "text": "token=" + fake_ghp,
        }
        view = wr.go_task_save(self.store, **kw)
        self.assertEqual(view["structured_deliverable"]["summary"], "safe")
        self.assertNotIn("SECRET_REASONING", json.dumps(view))
        self.assertNotIn("g" + "hp_", json.dumps(view))
        all_disk = (self.store / "raw" / "TASK-001.json").read_text() + (self.store / "records" / "TASK-001.json").read_text()
        for forbidden in ("PRIVATE_PROVIDER_REASONING", "MORE_PRIVATE_THOUGHT", "s" + "k-1234567890",
                          "abcdefghijklmnop", "chain_of_thought", "secret", "g" + "hp_"):
            self.assertNotIn(forbidden, all_disk, forbidden)
        self.assertIn("[REDACTED]", all_disk)

    def test_output_digest_verification_and_tamper_detection(self):
        with self.assertRaises(wr.WorkerResultError):
            wr.go_task_save(self.store, **dict(self.kw, output_digest="sha256:" + "0" * 64))
        self.assertFalse((self.store / "records" / "TASK-001.json").exists())
        view = wr.go_task_save(self.store, **dict(self.kw, output_digest=None))
        raw = self.store / "raw" / "TASK-001.json"
        raw.write_text(raw.read_text() + " ")
        with self.assertRaises(wr.WorkerResultError):
            wr.load_result(self.store, "TASK-001")
        self.assertEqual(view["task_id"], "TASK-001")

    def test_idempotent_retry_and_conflict_detection(self):
        first = wr.go_task_save(self.store, **self.kw)
        second = wr.go_task_save(self.store, **self.kw)
        self.assertTrue(second["duplicate"])
        self.assertEqual(first["output_digest"], second["output_digest"])
        changed = dict(self.kw, raw_response={"answer": "different"})
        with self.assertRaises(wr.TaskResultConflict):
            wr.go_task_save(self.store, **changed)
        files = list((self.store / "records").glob("*.json"))
        self.assertEqual(len(files), 1)

    def test_only_validated_sanitised_deliverables_are_published(self):
        kw = dict(self.kw, validation_status="pending_review")
        view = wr.go_task_save(self.store, **kw)
        self.assertFalse(view["published"])
        self.assertNotIn("structured_deliverable", view)
        self.assertIn("withheld_reason", view)
        record = json.loads((self.store / "records" / "TASK-001.json").read_text())
        self.assertNotIn("structured_deliverable", record)

    def test_interrupted_session_recovery_from_fresh_store_instance(self):
        def session_one():
            wr.go_task_save(self.store, **self.kw)
            # Simulate the original session terminating before it can return a summary.
            raise RuntimeError("session terminated")
        with self.assertRaises(RuntimeError):
            session_one()
        # A brand-new store object (new process/session) recovers the durable completed result.
        recovered = wr.recover_completed(self.store)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["task_id"], "TASK-001")
        self.assertEqual(recovered[0]["structured_deliverable"], {"summary": "forty-two"})
        self.assertTrue(recovered[0]["published"])

    def test_agent_bridge_wiring_persists_completed_result(self):
        from harness.workers import AgentBridge
        class Dummy:
            result_store = str(self.store)
        job = {
            "id": "JOB-0001", "task_id": "TASK-BRIDGE-1", "revision": "c" * 64,
            "project_id": "PROJ-1", "workflow_id": "WF-1", "attempts": 1, "status": "completed",
            "spec": {"repo": "jayprophit/Aetherius_One"},
        }
        result = {"schema": "worker-result/v1", "status": "ok", "exit_code": 0,
                  "tests": {"ok": True, "total": 1, "failed": 0, "errors": 0, "skipped": 0},
                  "evidence": [{"path": "e.txt", "sha256": "d" * 64}], "job_id": "JOB-0001",
                  "worker_id": "W-1", "revision": "c" * 64}
        view = AgentBridge._persist_worker_result(Dummy(), job, result, "W-1", "validated")
        self.assertEqual(view["task_id"], "TASK-BRIDGE-1")
        self.assertTrue(view["published"])
        recovered = wr.load_result(self.store, "TASK-BRIDGE-1")
        self.assertEqual(recovered["provider"], "agent-bridge")

    def test_invalid_inputs_rejected(self):
        bad_updates = [
            {"task_id": "../evil"},
            {"input_digest": "not-a-digest"},
            {"base_commit": "xyz"},
            {"worker_id": ""},
            {"provider": ""},
            {"validation_status": "BAD STATUS"},
            {"raw_response": None, "output_digest": "sha256:" + "0" * 64},
        ]
        for upd in bad_updates:
            with self.subTest(upd=list(upd)):
                with self.assertRaises(wr.WorkerResultError):
                    wr.go_task_save(self.store, **dict(self.kw, **upd))


if __name__ == "__main__":
    unittest.main()
