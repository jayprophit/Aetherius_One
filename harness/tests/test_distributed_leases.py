"""Distributed lease CAS engine tests (unit backend; multi-host workflow separate)."""
import os
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from harness.distributed_leases import (  # noqa: E402
    LeaseBusy, LeaseError, LeaseManager, MemoryCASStore,
)


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class DistributedLeaseTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryCASStore()
        self.clock = Clock()
        self.m1 = LeaseManager(self.store, clock=self.clock)
        self.m2 = LeaseManager(self.store, clock=self.clock)

    def test_atomic_concurrent_acquisition_single_winner(self):
        barrier = threading.Barrier(8)
        def attempt(i):
            m = LeaseManager(self.store, clock=self.clock)
            barrier.wait()
            try:
                return ("won", m.acquire("k", "owner-%d" % i, "host-%d" % i, 10)["fence"])
            except LeaseBusy:
                return ("busy", None)
        with ThreadPoolExecutor(max_workers=8) as ex:
            out = list(ex.map(attempt, range(8)))
        self.assertEqual(sum(1 for x in out if x[0] == "won"), 1)
        self.assertEqual(sum(1 for x in out if x[0] == "busy"), 7)
        state = self.store.read()[0]
        self.assertEqual(len(state["leases"]), 1)

    def test_renew_and_expiry_takeover_with_fencing(self):
        a = self.m1.acquire("k", "a", "host-a", 10)
        self.assertEqual(a["fence"], 1)
        self.clock.t += 5
        renewed = self.m1.renew("k", "a", 1, 10)
        self.assertGreater(renewed["expires_at"], a["expires_at"])
        self.m1.start_task("T1", "k", "a", 1)
        self.clock.t = renewed["expires_at"] - 1
        with self.assertRaises(LeaseBusy):
            self.m2.acquire("k", "b", "host-b", 10)
        # released lease can be reacquired with a new fence
        self.m1.release("k", "a", 1)
        r = self.m2.acquire("k", "b", "host-b", 10)
        self.assertEqual(r["fence"], 2)

    def test_expired_takeover_stale_worker_rejected(self):
        a = self.m1.acquire("k", "a", "host-a", 5)
        t0 = self.clock.t
        self.clock.t = t0 + 6
        b = self.m2.acquire("k", "b", "host-b", 10)
        self.assertEqual(b["fence"], a["fence"] + 1)
        self.assertEqual(b["previous_owner"], "a")
        for fn in (
            lambda: self.m1.renew("k", "a", a["fence"], 10),
            lambda: self.m1.complete_task("T1", "k", "a", a["fence"]),
            lambda: self.m1.start_task("T1", "k", "a", a["fence"]),
        ):
            with self.assertRaises(LeaseError) as cm:
                fn()
            self.assertIn(cm.exception.code, ("lease_not_active", "stale_fence", "lease_expired"))

    def test_duplicate_execution_prevented_across_leases(self):
        a = self.m1.acquire("k", "a", "host-a", 5)
        self.m1.start_task("T-DUP", "k", "a", a["fence"])
        self.m1.complete_task("T-DUP", "k", "a", a["fence"])
        self.m1.release("k", "a", a["fence"])
        b = self.m2.acquire("k", "b", "host-b", 5)
        self.assertGreater(b["fence"], a["fence"])
        with self.assertRaises(LeaseError) as cm:
            self.m2.start_task("T-DUP", "k", "b", b["fence"])
        self.assertEqual(cm.exception.code, "duplicate_execution")
        with self.assertRaises(LeaseError):
            # cannot complete a task that this lease never started
            self.m2.complete_task("T-NEW", "k", "b", b["fence"])

    def test_persistent_history_and_clock_expiry(self):
        a = self.m1.acquire("k", "a", "host-a", 4)
        self.clock.t += 2
        self.m1.renew("k", "a", 1, 4)
        self.clock.t += 5
        with self.assertRaises(LeaseError) as cm:
            self.m1.renew("k", "a", 1, 4)
        self.assertEqual(cm.exception.code, "lease_expired")
        b = self.m2.acquire("k", "b", "host-b", 4)
        self.assertEqual(b["fence"], 2)
        state = self.m2.snapshot()
        kinds = [e["type"] for e in state["events"]]
        self.assertIn("LEASE_ACQUIRED", kinds)
        self.assertIn("LEASE_RENEWED", kinds)
        self.assertIn("LEASE_EXPIRED_TAKEOVER", kinds)
        self.assertEqual(state["fence"], 2)


if __name__ == "__main__":
    unittest.main()
