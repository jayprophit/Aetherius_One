import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from harness.policy import Policy, PolicyPathError
from harness.tasks import TaskBoard, EvidenceError, TransitionError, VerificationError, TaskError
from harness.providers import ProviderRegistry
from harness.store import JsonStore, StoreError

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.board = TaskBoard(self.root)
        self.ev = os.path.join(self.root, "test-output.txt")
        with open(self.ev, "w") as f: f.write("12 tests passed\n")

class TestTasks(Base):
    def test_create_persist_and_reload(self):
        t = self.board.create("Write tests", acceptance=["suite green"])
        self.assertEqual(t["id"], "TASK-0001"); self.assertEqual(t["status"], "queued")
        b2 = TaskBoard(self.root)
        self.assertEqual(b2.get("TASK-0001")["title"], "Write tests")

    def test_idempotent_client_key(self):
        a = self.board.create("Job", client_key="req-42")
        b = self.board.create("Job again", client_key="req-42")
        self.assertEqual(a["id"], b["id"]); self.assertEqual(len(self.board.list()), 1)

    def test_transition_rules(self):
        t = self.board.create("x")
        with self.assertRaises(TransitionError): self.board._transition(t["id"], "verified", "genesis")
        self.board.start(t["id"]); self.assertEqual(self.board.get(t["id"])["status"], "in_progress")

    def test_complete_requires_evidence(self):
        t = self.board.create("x"); self.board.start(t["id"]); self.board._transition(t["id"], "awaiting_evidence", "genesis")
        with self.assertRaises(EvidenceError): self.board.complete(t["id"])
        self.assertEqual(self.board.get(t["id"])["status"], "awaiting_evidence")

    def test_missing_evidence_file_refused(self):
        t = self.board.create("x"); self.board.start(t["id"])
        with self.assertRaises(EvidenceError): self.board.submit_evidence(t["id"], [os.path.join(self.root, "nope.txt")])

    def test_complete_with_evidence_records_hash(self):
        t = self.board.create("x"); self.board.start(t["id"])
        self.board.submit_evidence(t["id"], [self.ev]); self.board.verify(t["id"], "reviewer", [self.ev], source_revision="rev-1")
        done = self.board.complete(t["id"])
        self.assertEqual(done["status"], "verified"); self.assertEqual(len(done["evidence"]), 1)
        self.assertEqual(len(done["evidence"][0]["sha256"]), 64)

    def test_duplicate_complete_is_idempotent(self):
        t = self.board.create("x"); self.board.start(t["id"])
        self.board.submit_evidence(t["id"], [self.ev]); self.board.verify(t["id"], "reviewer", [self.ev], source_revision="rev-1")
        d1 = self.board.complete(t["id"]); n = d1["events"]
        d2 = self.board.complete(t["id"])
        self.assertEqual(d2["status"], "verified"); self.assertEqual(d2["events"], n)
        audit = self.board.store.read_jsonl("audit")
        self.assertEqual(sum(1 for a in audit if a.get("event") == "task_transition" and a.get("to") == "verified"), 1)

    def test_tampered_evidence_detected(self):
        t = self.board.create("x"); self.board.start(t["id"])
        self.board.submit_evidence(t["id"], [self.ev])
        with open(self.ev, "a") as f: f.write("changed\n")
        with self.assertRaises(EvidenceError): self.board.complete(t["id"])

    def test_verify_requires_independent_verifier(self):
        t = self.board.create("x", agent="genesis"); self.board.start(t["id"])
        self.board.submit_evidence(t["id"], [self.ev])
        with self.assertRaises(VerificationError): self.board.verify(t["id"], "genesis", [self.ev])
        with self.assertRaises(VerificationError): self.board.verify(t["id"], "engineer", [])
        ok = self.board.verify(t["id"], "reviewer", [self.ev], source_revision="rev-1")
        self.assertEqual(ok["verified_by"], "reviewer")
        self.assertEqual(ok["verification"]["rechecked"][0]["sha256"], ok["evidence"][0]["sha256"])

    def test_complete_refused_without_independent_verification(self):
        t = self.board.create("x"); self.board.start(t["id"])
        self.board.submit_evidence(t["id"], [self.ev])
        with self.assertRaises(VerificationError): self.board.complete(t["id"])
        self.assertEqual(self.board.get(t["id"])["status"], "awaiting_evidence")

    def test_tamper_after_verification_detected_on_repeat_complete(self):
        t = self.board.create("x"); self.board.start(t["id"])
        self.board.submit_evidence(t["id"], [self.ev]); self.board.verify(t["id"], "reviewer", [self.ev], source_revision="rev-1")
        self.board.complete(t["id"])
        with open(self.ev, "a") as f: f.write("swapped after verification\n")
        with self.assertRaises(EvidenceError): self.board.complete(t["id"])

    def test_export_import_roundtrip(self):
        self.board.create("one"); self.board.create("two")
        p = os.path.join(self.root, "export.json"); self.board.export_state(p)
        other = TaskBoard(os.path.join(self.root, "other")); n = other.import_state(p)
        self.assertEqual(n, 2); self.assertEqual(len(other.list()), 2)

class TestCheckpoints(Base):
    def test_save_load_resume_after_disconnect(self):
        t = self.board.create("long job"); self.board.start(t["id"])
        self.board.save_checkpoint(t["id"], {"step": 3, "cursor": "page-4"})
        b2 = TaskBoard(self.root)  # simulate app restart / disconnect
        r = b2.resume(t["id"])
        self.assertEqual(r["checkpoint"]["state"], {"step": 3, "cursor": "page-4"})
        self.assertEqual(r["checkpoint"]["seq"], 1)

    def test_checkpoint_sequence_increments(self):
        t = self.board.create("j"); self.board.save_checkpoint(t["id"], {"step": 1}); r = self.board.save_checkpoint(t["id"], {"step": 2})
        self.assertEqual(r["seq"], 2)

    def test_store_rejects_bad_keys_and_paths(self):
        s = JsonStore(self.root)
        with self.assertRaises(StoreError): s.write("../evil", {})
        with self.assertRaises(StoreError): s.read("a/b")

class TestPolicy(Base):
    def test_levels_and_actions(self):
        p = Policy(self.root)
        self.assertEqual(p.check("genesis", "read_file"), "allow")
        self.assertEqual(p.check("researcher", "write_file"), "deny")
        self.assertEqual(p.check("engineer", "write_file"), "allow")
        self.assertEqual(p.check("unknown-agent", "read_file"), "deny")
        self.assertEqual(p.check("genesis", "run_everything"), "deny")

    def test_owner_approval_required(self):
        p = Policy(self.root)
        self.assertEqual(p.check("genesis", "spend_money"), "deny")        # L6 < L7: spending is owner-only
        self.assertEqual(p.check("genesis", "git_push"), "needs_approval") # L6 ok, but owner approval required
        self.assertEqual(p.check("reviewer", "git_push"), "deny")          # L4 < L5
        import json as _j
        cfg = _j.loads(_j.dumps(p.data)); cfg["agents"]["owner"] = "L7"
        with open(p.path, "w") as f: _j.dump(cfg, f)
        p.reload()
        self.assertEqual(p.check("owner", "spend_money"), "needs_approval")  # even owner-level action lists approval

    def test_authority_plane_write_blocked(self):
        p = Policy(self.root)
        target = os.path.join(self.root, "policy", "policy.json")
        with self.assertRaises(PolicyPathError): p.guard_write(target)
        t = self.board.create("x"); self.board.start(t["id"])
        with self.assertRaises(PolicyPathError): self.board.submit_evidence(t["id"], [target])

    def test_policy_has_no_mutator(self):
        p = Policy(self.root)
        pub = [n for n in dir(p) if not n.startswith("_") and callable(getattr(p, n))]
        self.assertEqual(sorted(pub), ["check", "guard_write", "is_reviewer", "level_of", "reload"])

class TestProviders(Base):
    def test_primary_prefers_subscription_then_free(self):
        c = ProviderRegistry().candidates(tier="primary")
        self.assertEqual([x["provider"] for x in c], ["opencode-go", "openrouter-free", "local"])
        self.assertEqual(c[0]["model"], "deepseek-v4.1-flash")

    def test_advanced_tier_model(self):
        c = ProviderRegistry().candidates(tier="advanced")
        self.assertEqual(c[0]["model"], "deepseek-v4-pro")

    def test_free_tier_skips_subscription(self):
        c = ProviderRegistry().candidates(tier="free")
        self.assertEqual(c[0]["provider"], "openrouter-free"); self.assertFalse(c[0]["paid"])

    def test_quota_cooldown_falls_to_free_only(self):
        r = ProviderRegistry(); r.mark_quota("opencode-go", 10**12)
        c = r.candidates(tier="primary")
        self.assertNotIn("opencode-go", [x["provider"] for x in c])
        self.assertTrue(all(x["paid"] in (False, True) for x in c))
        self.assertFalse(any(x["paid"] and x["provider"] != "opencode-go" for x in c))  # no paid outside subscription

    def test_paid_outside_subscription_never_selected(self):
        r = ProviderRegistry(providers=[{"id": "paid-api", "tier": "paid", "paid": True, "in_subscription": False, "models": {"primary": "x"}, "caps": ["text"]}])
        self.assertEqual(r.candidates(tier="primary"), [])
