import sys, tempfile, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.cross_device import DeviceRegistry, CompanionServer, CompanionClient, CrossDeviceError, save_offline_queue, load_offline_queue

class Clock:
    def __init__(self): self.t = 10000.0
    def __call__(self): return self.t

class CrossDeviceTests(unittest.TestCase):
    def setup_pair(self, caps=None):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        clock = Clock(); reg = DeviceRegistry(Path(td.name) / "devices.db", clock=clock)
        chosen = caps or ["read", "write", "sync.push", "approval.decide"]
        code = reg.create_pairing_code(capabilities=chosen); dev = reg.pair(code, "iPad companion", chosen)
        return reg, clock, dev

    def test_pairing_signed_request_and_replay_protection(self):
        reg, clock, dev = self.setup_pair()
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        self.assertEqual(client.call("capabilities")["capabilities"], ["approval.decide", "read", "sync.push", "write"])
        env = client.queue("record.put", {"key": "mission", "value": "v1", "base_revision": 0})
        self.assertEqual(client.deliver(env)["record"]["revision"], 1)
        with self.assertRaises(CrossDeviceError) as replay:
            client.deliver(env)
        self.assertEqual(replay.exception.code, "replay")
        # tampered payload rejected before nonce consumption
        env2 = client.queue("record.put", {"key": "mission", "value": "v2", "base_revision": 1})
        env2["payload"]["value"] = "tampered"
        with self.assertRaises(CrossDeviceError) as badsig:
            client.deliver(env2)
        self.assertEqual(badsig.exception.code, "signature")

    def test_stale_revoked_and_capability_boundaries(self):
        reg, clock, dev = self.setup_pair(caps=["read"])
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        with self.assertRaises(CrossDeviceError) as forbidden:
            client.call("record.put", {"key": "x", "value": "y"})
        self.assertEqual(forbidden.exception.code, "forbidden")
        stale = client.queue("record.get", {"key": "x"}); clock.t += 301
        with self.assertRaises(CrossDeviceError) as stale_err:
            client.deliver(stale)
        self.assertEqual(stale_err.exception.code, "stale")
        reg.revoke(dev["device_id"])
        with self.assertRaises(CrossDeviceError) as revoked:
            client.call("record.get", {"key": "x"})
        self.assertEqual(revoked.exception.code, "unauthenticated")

    def test_offline_sync_conflict_requires_resolution(self):
        reg, clock, dev = self.setup_pair()
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        client.call("record.put", {"key": "note", "value": "base", "base_revision": 0})
        # second device pairs and both queue edits against revision 1
        dev2 = reg.pair(reg.create_pairing_code(capabilities=["read", "write", "sync.push"]), "Android companion", ["read", "write", "sync.push"])
        c2 = CompanionClient(server, dev2["device_id"], dev2["token"])
        a = client.queue("sync.push", {"changes": [{"key": "note", "value": "from iPad", "base_revision": 1}]})
        b = c2.queue("sync.push", {"changes": [{"key": "note", "value": "from Android", "base_revision": 1}]})
        ra = client.deliver(a); rb = c2.deliver(b)
        self.assertTrue(ra["results"][0]["ok"])
        self.assertFalse(rb["results"][0]["ok"])
        self.assertEqual(rb["results"][0]["code"], "conflict")
        self.assertTrue(rb["conflicts_require_owner_resolution"])
        pulled = client.call("sync.pull", {"since_revision": 0})
        self.assertEqual(pulled["records"][0]["value"], "from iPad")

    def test_approval_requires_authoritative_pending_request_and_is_applied_once(self):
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
        self.assertTrue(ok["persisted"]); self.assertEqual(ok["decision"], "reject"); self.assertTrue(ok["applied_once"])
        with self.assertRaises(CrossDeviceError) as duplicate:
            client.call("approval.decide", {"approval_id": "apr-1", "decision": "approve", "payload_digest": "a" * 64})
        self.assertEqual(duplicate.exception.code, "conflict")
        code = reg.create_pairing_code(capabilities=["read"]); reg.pair(code, "device", ["read"])
        with self.assertRaises(CrossDeviceError) as reused:
            reg.pair(code, "device2", ["read"])
        self.assertEqual(reused.exception.code, "pairing")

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
        p1 = client.call("project.list"); p2 = c2.call("project.list")
        self.assertEqual([p["id"] for p in p1["projects"]], ["PROJ-A"])
        self.assertEqual(sorted(p["id"] for p in p2["projects"]), ["PROJ-A", "PROJ-B"])
        # read-only cannot write; revoked device cannot deliver previously queued signed action
        with self.assertRaises(CrossDeviceError) as no_write:
            client.call("record.put", {"key": "x", "value": "y"})
        self.assertEqual(no_write.exception.code, "forbidden")
        queued = client.queue("record.get", {"key": "x"})
        reg.revoke(dev["device_id"])
        with self.assertRaises(CrossDeviceError) as revoked:
            client.deliver(queued)
        self.assertEqual(revoked.exception.code, "unauthenticated")

    def test_offline_queue_persists_and_recovers_safely(self):
        reg, clock, dev = self.setup_pair()
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        env = client.queue("record.put", {"key": "offline", "value": "queued", "base_revision": 0})
        root = tempfile.TemporaryDirectory(); self.addCleanup(root.cleanup)
        qp = Path(root.name) / "queue.json"
        save_offline_queue(qp, [env])
        self.assertEqual(qp.stat().st_mode & 0o777, 0o600)
        recovered = load_offline_queue(qp)
        self.assertEqual(len(recovered), 1)
        delivered = client.deliver(recovered[0])
        self.assertEqual(delivered["record"]["revision"], 1)
        save_offline_queue(qp, [])
        self.assertEqual(load_offline_queue(qp), [])

if __name__ == "__main__": unittest.main()
