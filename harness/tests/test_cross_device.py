import sys, tempfile, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness.cross_device import DeviceRegistry, CompanionServer, CompanionClient, CrossDeviceError

class Clock:
    def __init__(self): self.t = 10000.0
    def __call__(self): return self.t

class CrossDeviceTests(unittest.TestCase):
    def setup_pair(self, caps=None):
        td = tempfile.TemporaryDirectory(); self.addCleanup(td.cleanup)
        clock = Clock(); reg = DeviceRegistry(Path(td.name) / "devices.db", clock=clock)
        code = reg.create_pairing_code(); dev = reg.pair(code, "iPad companion", caps or ["read", "write", "sync.push"])
        return reg, clock, dev

    def test_pairing_signed_request_and_replay_protection(self):
        reg, clock, dev = self.setup_pair()
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        self.assertEqual(client.call("capabilities")["capabilities"], ["read", "sync.push", "write"])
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
        dev2 = reg.pair(reg.create_pairing_code(), "Android companion", ["read", "write", "sync.push"])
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

    def test_approval_requires_digest_and_pairing_single_use(self):
        reg, clock, dev = self.setup_pair()
        server = CompanionServer(reg); client = CompanionClient(server, dev["device_id"], dev["token"])
        with self.assertRaises(CrossDeviceError) as invalid:
            client.call("approval.decide", {"decision": "approve"})
        self.assertEqual(invalid.exception.code, "validation")
        ok = client.call("approval.decide", {"decision": "reject", "payload_digest": "a" * 64})
        self.assertEqual(ok["decision"], "reject")
        code = reg.create_pairing_code(); reg.pair(code, "device", ["read"])
        with self.assertRaises(CrossDeviceError) as reused:
            reg.pair(code, "device2", ["read"])
        self.assertEqual(reused.exception.code, "pairing")

if __name__ == "__main__": unittest.main()
