import json, sqlite3, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.cross_device import (
    DeviceRegistry, CompanionServer, CompanionClient, CrossDeviceError,
    InMemoryCredentialStore, save_offline_queue, load_offline_queue, migrate_legacy_queue,
    _digest, _canon,
)


class Clock:
    def __init__(self): self.t = 10000.0
    def __call__(self): return self.t


class CrossDeviceTests(unittest.TestCase):
    def setup_pair(self, caps=None):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        clock = Clock(); reg = DeviceRegistry(Path(td.name) / "devices.db", clock=clock)
        chosen = caps or ["read", "write", "sync.push", "approval.decide"]
        code = reg.create_pairing_code(capabilities=chosen)
        dev = reg.pair(code, "iPad companion", chosen)
        return reg, clock, dev

    def test_pairing_signed_delivery_replay_and_tamper_refusal(self):
        reg, clock, dev = self.setup_pair()
        store = InMemoryCredentialStore(); server = CompanionServer(reg)
        client = CompanionClient(server, dev["device_id"], dev["token"], credential_store=store)
        self.assertEqual(client.call("capabilities")["capabilities"], ["approval.decide", "read", "sync.push", "write"])
        env = client.queue("record.put", {"key": "mission", "value": "v1", "base_revision": 0})
        self.assertNotIn("token", env)
        self.assertEqual(client.deliver(env)["record"]["revision"], 1)
        with self.assertRaises(CrossDeviceError) as replay:
            client.deliver(env)
        self.assertEqual(replay.exception.code, "replay")
        tampered = client.queue("record.put", {"key": "mission", "value": "v2", "base_revision": 1})
        tampered["payload"]["value"] = "tampered"
        with self.assertRaises(CrossDeviceError) as badsig:
            client.deliver(tampered)
        self.assertEqual(badsig.exception.code, "signature")

    def test_stale_proof_revoked_and_capability_boundaries(self):
        reg, clock, dev = self.setup_pair(caps=["read"])
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        with self.assertRaises(CrossDeviceError) as forbidden:
            client.call("record.put", {"key": "x", "value": "y"})
        self.assertEqual(forbidden.exception.code, "forbidden")
        env = client.queue("record.get", {"key": "x"})
        fields = {"device_id": dev["device_id"], "envelope_digest": _digest(_canon(env)), "timestamp": clock.t - 301, "nonce": "delivery-stale"}
        sig = __import__("hmac").new(dev["token"].encode(), _canon(fields), __import__("hashlib").sha256).hexdigest()
        with self.assertRaises(CrossDeviceError) as stale:
            server.deliver(env, {"timestamp": clock.t - 301, "nonce": "delivery-stale", "signature": sig}, dev["token"])
        self.assertEqual(stale.exception.code, "stale")
        reg.revoke(dev["device_id"])
        with self.assertRaises(CrossDeviceError) as revoked:
            client.call("record.get", {"key": "x"})
        self.assertEqual(revoked.exception.code, "unauthenticated")

    def test_offline_sync_conflict_and_global_journal_cursor(self):
        reg, clock, dev = self.setup_pair()
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        self.assertEqual(client.call("record.put", {"key": "A", "value": "a1", "base_revision": 0})["record"]["seq"], 1)
        self.assertEqual(client.call("record.put", {"key": "A", "value": "a2", "base_revision": 1})["record"]["seq"], 2)
        b = client.call("record.put", {"key": "B", "value": "b1", "base_revision": 0})
        self.assertEqual(b["record"]["seq"], 3)
        # S84-F003 regression: since seq 2 must include record B created at seq 3.
        pulled = client.call("sync.pull", {"since_seq": 2})
        self.assertEqual([r["key"] for r in pulled["records"]], ["B"])
        self.assertEqual(pulled["records"][0]["value"], "b1")
        self.assertEqual(pulled["next_cursor"], 3)
        first = client.call("sync.pull", {"since_seq": 0, "limit": 2})
        self.assertTrue(first["has_more"]); self.assertEqual(first["next_cursor"], 2)
        second = client.call("sync.pull", {"since_seq": first["next_cursor"], "limit": 2})
        self.assertEqual([r["key"] for r in second["records"]], ["B"]); self.assertFalse(second["has_more"])
        # conflict and tombstone journal entry
        c2 = CompanionClient(server, dev["device_id"], dev["token"])
        conflict = c2.call("sync.push", {"changes": [{"key": "A", "value": "stale", "base_revision": 1}]})
        self.assertFalse(conflict["results"][0]["ok"]); self.assertEqual(conflict["results"][0]["code"], "conflict")
        deleted = client.call("record.delete", {"key": "A", "base_revision": 2})
        self.assertTrue(deleted["record"]["deleted"])
        tail = client.call("sync.pull", {"since_seq": 3})
        self.assertEqual(tail["records"][0]["key"], "A"); self.assertEqual(tail["records"][0]["deleted"], 1)
        self.assertIsNone(client.call("record.get", {"key": "A"})["record"])

    def test_approval_authoritative_pending_and_applied_once(self):
        reg, clock, dev = self.setup_pair()
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        with self.assertRaises(CrossDeviceError) as invalid:
            client.call("approval.decide", {"decision": "approve"})
        self.assertEqual(invalid.exception.code, "validation")
        reg.register_pending_approval("apr-1", "a" * 64, "deploy:staging", ttl_seconds=60)
        with self.assertRaises(CrossDeviceError) as mismatch:
            client.call("approval.decide", {"approval_id": "apr-1", "decision": "approve", "payload_digest": "b" * 64})
        self.assertEqual(mismatch.exception.code, "conflict")
        with self.assertRaises(CrossDeviceError) as bad_scope:
            client.call("approval.decide", {"approval_id": "apr-1", "decision": "approve", "payload_digest": "a" * 64, "scope": "deploy:prod"})
        self.assertEqual(bad_scope.exception.code, "conflict")
        ok = client.call("approval.decide", {"approval_id": "apr-1", "decision": "reject", "payload_digest": "a" * 64, "scope": "deploy:staging"})
        self.assertTrue(ok["persisted"]); self.assertTrue(ok["applied_once"])
        with self.assertRaises(CrossDeviceError) as duplicate:
            client.call("approval.decide", {"approval_id": "apr-1", "decision": "approve", "payload_digest": "a" * 64})
        self.assertEqual(duplicate.exception.code, "conflict")

    def test_capabilities_cannot_escalate_and_projects_are_authorised(self):
        reg, clock, dev = self.setup_pair(caps=["read"])
        with self.assertRaises(CrossDeviceError) as escalation:
            reg.pair(reg.create_pairing_code(capabilities=["read"]), "evil", ["read", "write"])
        self.assertEqual(escalation.exception.code, "forbidden")
        dev2 = reg.pair(reg.create_pairing_code(capabilities=["read"]), "other", ["read"])
        reg.create_project("PROJ-A", "Authorised Project", dev["device_id"])
        reg.create_project("PROJ-B", "Private Project", dev2["device_id"])
        reg.grant_project("PROJ-A", dev2["device_id"])
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        c2 = CompanionClient(server, dev2["device_id"], dev2["token"])
        self.assertEqual([p["id"] for p in client.call("project.list")["projects"]], ["PROJ-A"])
        self.assertEqual(sorted(p["id"] for p in c2.call("project.list")["projects"]), ["PROJ-A", "PROJ-B"])

    def test_offline_queue_persists_without_credentials_and_survives_delay(self):
        reg, clock, dev = self.setup_pair()
        server = CompanionServer(reg); store = InMemoryCredentialStore()
        client = CompanionClient(server, dev["device_id"], dev["token"], credential_store=store)
        env = client.queue("record.put", {"key": "offline", "value": "queued", "base_revision": 0})
        root = tempfile.TemporaryDirectory(); self.addCleanup(root.cleanup)
        qp = Path(root.name) / "queue.json"
        save_offline_queue(qp, [env])
        raw = qp.read_text()
        self.assertNotIn(dev["token"], raw); self.assertNotIn("token", json.loads(raw)["envelopes"][0])
        self.assertEqual(qp.stat().st_mode & 0o777, 0o600)
        recovered = load_offline_queue(qp)
        # S84-F002: five-minute, one-hour and twenty-four-hour delayed delivery accepted
        clock.t += 301
        self.assertEqual(client.deliver(recovered[0])["record"]["revision"], 1)
        for delay in (3600, 86400):
            env2 = client.queue("record.put", {"key": "offline", "value": "v-" + str(delay), "base_revision": client.call("record.get", {"key": "offline"})["record"]["revision"]})
            clock.t += delay
            self.assertTrue(client.deliver(env2)["record"]["revision"])
        # credential store can recover token independently after restart; queue never held it
        client2 = CompanionClient(server, dev["device_id"], credential_store=store)
        self.assertEqual(client2.call("capabilities")["capabilities"], ["approval.decide", "read", "sync.push", "write"])
        # beyond durable offline policy expiry rejected
        old = client2.queue("record.get", {"key": "offline"}, issued_at=clock.t - 7 * 86400 - 1)
        with self.assertRaises(CrossDeviceError) as expired:
            client2.deliver(old)
        self.assertEqual(expired.exception.code, "stale")
        # sensitive approval cannot rely on a delayed offline intention
        reg.register_pending_approval("apr-delay", "c" * 64, "deploy:staging", ttl_seconds=3600)
        pending = client2.queue("approval.decide", {"approval_id": "apr-delay", "decision": "approve", "payload_digest": "a" * 64})
        clock.t += 301
        with self.assertRaises(CrossDeviceError) as reauth:
            client2.deliver(pending)
        self.assertEqual(reauth.exception.code, "reauth_required")

    def test_legacy_credential_queue_migration_and_stage83_database_upgrade(self):
        root = tempfile.TemporaryDirectory(); self.addCleanup(root.cleanup)
        qp = Path(root.name) / "legacy.json"
        legacy = [{"device_id": "dev_x", "operation": "record.get", "payload": {"key": "x"}, "nonce": "n", "timestamp": 1, "token": "SECRET-TOKEN", "signature": "s"}]
        qp.write_text(json.dumps({"schema": "aetherius.cross-device-offline-queue/v1", "envelopes": legacy}))
        with self.assertRaises(CrossDeviceError) as legacy_err:
            load_offline_queue(qp)
        self.assertEqual(legacy_err.exception.code, "legacy_credential")
        migrated = migrate_legacy_queue(qp)
        self.assertGreaterEqual(migrated["credentials_removed"], 1)
        self.assertNotIn("SECRET-TOKEN", qp.read_text())
        self.assertNotIn("token", load_offline_queue(qp)[0])
        # Older database missing capabilities column and change journal migrates with data preserved.
        db = Path(root.name) / "old.db"
        con = sqlite3.connect(db)
        con.executescript("""
          CREATE TABLE pairings (id INTEGER PRIMARY KEY AUTOINCREMENT, code_hash TEXT UNIQUE NOT NULL, expires_at REAL NOT NULL, used INTEGER NOT NULL DEFAULT 0);
          CREATE TABLE records (key TEXT PRIMARY KEY, value TEXT NOT NULL, revision INTEGER NOT NULL);
          INSERT INTO records VALUES ('legacy-key','legacy-value',1);
        """); con.commit(); con.close()
        clock = Clock(); reg = DeviceRegistry(db, clock=clock)
        cols = {r[1] for r in sqlite3.connect(db).execute("PRAGMA table_info(pairings)")}
        self.assertIn("capabilities", cols)
        # registry has a server; use a paired device to pull migrated journal
        code = reg.create_pairing_code(capabilities=["read"])
        dev = reg.pair(code, "device", ["read"])
        srv = CompanionServer(reg); cl = CompanionClient(srv, dev["device_id"], dev["token"])
        pulled = cl.call("sync.pull", {"since_seq": 0})
        self.assertEqual(pulled["records"][0]["key"], "legacy-key")
        self.assertEqual(pulled["records"][0]["value"], "legacy-value")


    def test_stage83_genuine_queue_migrates_with_reauthorisation_and_quarantine(self):
        import hashlib, hmac
        reg, clock, dev = self.setup_pair()
        server = CompanionServer(reg)
        def legacy_env(op, payload, nonce):
            ts = clock.t
            fields = {"device_id": dev["device_id"], "operation": op, "payload": payload, "nonce": nonce, "timestamp": ts}
            sig = hmac.new(dev["token"].encode(), _canon(fields), hashlib.sha256).hexdigest()
            return {"device_id": dev["device_id"], "token": dev["token"], "operation": op, "payload": payload,
                    "nonce": nonce, "timestamp": ts, "signature": sig}
        root = tempfile.TemporaryDirectory(); self.addCleanup(root.cleanup)
        qp = Path(root.name) / "stage83-queue.json"
        qp.write_text(json.dumps({"schema": "aetherius.cross-device-offline-queue/v1", "envelopes": [
            legacy_env("record.put", {"key": "from83", "value": "recover-me", "base_revision": 0}, "stage83-put"),
            legacy_env("approval.decide", {"approval_id": "apr-83", "decision": "approve", "payload_digest": "d" * 64}, "stage83-approval"),
            legacy_env("unsupported.op", {"x": 1}, "stage83-bad"),
        ]}))
        outcome = migrate_legacy_queue(qp)
        self.assertGreaterEqual(outcome["credentials_removed"], 3)
        self.assertEqual(outcome["migrated_count"], 1)
        self.assertEqual(outcome["quarantined_count"], 2)
        self.assertNotIn(dev["token"], qp.read_text())
        qf = Path(outcome["quarantine_file"])
        self.assertTrue(qf.is_file()); self.assertNotIn(dev["token"], qf.read_text())
        qdata = json.loads(qf.read_text())
        reasons = {x["reason"] for x in qdata["quarantined"]}
        self.assertIn("sensitive_approval_requires_fresh_request", reasons)
        self.assertIn("unsupported_or_unverifiable", reasons)
        loaded = load_offline_queue(qp)
        self.assertEqual(len(loaded), 1); self.assertTrue(loaded[0]["requires_reauth"])
        self.assertEqual(loaded[0]["provenance"]["legacy_schema"], "aetherius.cross-device-offline-queue/v1")
        self.assertEqual(loaded[0]["provenance"]["legacy_nonce"], "stage83-put")
        client = CompanionClient(server, dev["device_id"], dev["token"])
        with self.assertRaises(CrossDeviceError) as needs_reauth:
            client.deliver(loaded[0])
        self.assertEqual(needs_reauth.exception.code, "reauth_required")
        fresh = client.reauthorize(loaded[0])
        self.assertIsNotNone(fresh["provenance"].get("reauthorized_at"))
        clock.t += 301
        delivered = client.deliver(fresh)
        self.assertEqual(delivered["record"]["value"], "recover-me")
        self.assertEqual(delivered["record"]["revision"], 1)
        again = migrate_legacy_queue(qp)
        self.assertEqual(again["migrated_count"], 1)
        self.assertEqual(again["quarantined_count"], 0)
        self.assertNotIn(dev["token"], qp.read_text())


    def test_s86_f001_interrupted_quarantine_and_queue_writes_recover_without_loss(self):
        import hashlib, hmac
        from unittest import mock
        import harness.cross_device as cd
        reg, clock, dev = self.setup_pair()
        root = tempfile.TemporaryDirectory(); self.addCleanup(root.cleanup)
        def stage83_file(name):
            def legacy_env(op, payload, nonce):
                ts = clock.t
                fields = {"device_id": dev["device_id"], "operation": op, "payload": payload, "nonce": nonce, "timestamp": ts}
                sig = hmac.new(dev["token"].encode(), _canon(fields), hashlib.sha256).hexdigest()
                return {"device_id": dev["device_id"], "token": dev["token"], "operation": op, "payload": payload,
                        "nonce": nonce, "timestamp": ts, "signature": sig}
            qp = Path(root.name) / name
            qp.write_text(json.dumps({"schema": "aetherius.cross-device-offline-queue/v1", "envelopes": [
                legacy_env("record.put", {"key": "k", "value": "v", "base_revision": 0}, "recover-1"),
                legacy_env("approval.decide", {"approval_id": "a", "decision": "approve", "payload_digest": "e" * 64}, "sensitive-1"),
            ]}))
            return qp
        for fail_name, target_suffix in (("q-quarantine-fail.json", ".quarantine.json"), ("q-queue-fail.json", "q-queue-fail.json")):
            qp = stage83_file(fail_name); original_bytes = qp.read_bytes()
            real_write = cd._write_json_atomic
            def flaky(path, obj, mode=0o600):
                if str(path).endswith(target_suffix):
                    raise OSError("simulated storage failure")
                return real_write(path, obj, mode)
            with mock.patch.object(cd, "_write_json_atomic", side_effect=flaky):
                with self.assertRaises(OSError):
                    cd.migrate_legacy_queue(qp)
            # Neither input loss nor credential persistence allowed; queued action still recoverable from state.
            if target_suffix == ".quarantine.json":
                self.assertEqual(qp.read_bytes(), original_bytes)
            self.assertTrue(Path(str(qp) + ".migration-state.db").is_file())
            self.assertNotIn(dev["token"], Path(str(qp) + ".migration-state.db").read_bytes().decode("latin1"))
            outcome = cd.migrate_legacy_queue(qp)
            self.assertTrue(outcome.get("recovered_interrupted_migration"))
            self.assertEqual(outcome["migrated_count"], 1)
            self.assertEqual(outcome["quarantined_count"], 1)
            self.assertEqual(len(outcome["outcomes"]), 2)
            self.assertEqual({o["status"] for o in outcome["outcomes"]}, {"awaiting_reauth", "quarantined"})
            qf = Path(outcome["quarantine_file"])
            self.assertTrue(qf.is_file()); self.assertNotIn(dev["token"], qp.read_text()); self.assertNotIn(dev["token"], qf.read_text())
            self.assertEqual(len(load_offline_queue(qp)), 1)
            self.assertFalse(Path(str(qp) + ".migration-state.db").exists())

    def test_s86_f001_corrupt_migration_state_fails_safely(self):
        import harness.cross_device as cd
        reg, clock, dev = self.setup_pair()
        root = tempfile.TemporaryDirectory(); self.addCleanup(root.cleanup)
        qp = Path(root.name) / "q.json"
        qp.write_text(json.dumps({"schema": "aetherius.cross-device-offline-queue/v1", "envelopes": [
            {"device_id": dev["device_id"], "token": dev["token"], "operation": "record.get", "payload": {"key": "x"}, "nonce": "n", "timestamp": clock.t, "signature": "s"}]}))
        before = qp.read_bytes()
        Path(str(qp) + ".migration-state.db").write_bytes(b"corrupt state bytes")
        with self.assertRaises(CrossDeviceError) as err:
            cd.migrate_legacy_queue(qp)
        self.assertEqual(err.exception.code, "migration_state_corrupt")
        self.assertEqual(qp.read_bytes(), before)
        self.assertTrue(Path(str(qp) + ".migration-state.db").is_file())


    def test_batch5_two_device_offline_reconcile_and_handover(self):
        reg, clock, dev = self.setup_pair(caps=["read", "write", "sync.push", "approval.decide"])
        dev2 = reg.pair(reg.create_pairing_code(capabilities=["read", "write", "sync.push"]), "Android companion", ["read", "write", "sync.push"])
        server = CompanionServer(reg); a = CompanionClient(server, dev["device_id"], dev["token"]); b = CompanionClient(server, dev2["device_id"], dev2["token"])
        created = a.call("record.put", {"key": "handover", "value": "A-v1", "base_revision": 0})
        rev1 = created["record"]["revision"]; self.assertEqual(rev1, 1)
        b_offline = b.queue("sync.push", {"changes": [{"key": "handover", "value": "B-stale", "base_revision": rev1}]})
        a_update = a.call("record.put", {"key": "handover", "value": "A-v2", "base_revision": rev1})
        self.assertEqual(a_update["record"]["revision"], 2)
        clock.t += 3600
        refused = b.deliver(b_offline)
        self.assertFalse(refused["results"][0]["ok"]); self.assertEqual(refused["results"][0]["code"], "conflict")
        latest = b.call("sync.pull", {"since_seq": created["record"]["seq"]})
        self.assertEqual(latest["records"][-1]["value"], "A-v2")
        reconciled = b.call("sync.push", {"changes": [{"key": "handover", "value": "B-reconciled", "base_revision": 2}]})
        self.assertTrue(reconciled["results"][0]["ok"])
        seen_by_a = a.call("sync.pull", {"since_seq": latest["next_cursor"]})
        self.assertEqual(seen_by_a["records"][-1]["value"], "B-reconciled")

if __name__ == "__main__":
    unittest.main()
