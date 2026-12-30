"""Synthetic same-session lease and direct federation exclusivity regressions."""
import concurrent.futures
from pathlib import Path
import tempfile
import threading
import unittest

from harness import programme_control as PC
from harness.federation_orchestration import FederationOrchestrator, HttpFederationClient
from harness.tests.test_federation_orchestration import FakeFederationNode, make_task, VERIFY
from harness.tests.test_programme_control import task


class ProgrammeLeaseExclusivityTests(unittest.TestCase):
    def test_concurrent_same_session_acquisition_has_one_winner(self):
        with tempfile.TemporaryDirectory() as root:
            store = PC.ProgrammeControlStore(root)
            store.register_task(task(), session="shared", now=1)
            barrier = threading.Barrier(2)
            def acquire():
                local = PC.ProgrammeControlStore(root)
                barrier.wait(timeout=5)
                try:
                    return local.acquire_lease("TASK-0001", session="shared", now=2, lease_seconds=30)["lease"]["lease_id"]
                except PC.LeaseConflict:
                    return None
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                workers = [pool.submit(acquire) for _ in range(2)]
                outcomes = [f.result(timeout=5) for f in workers]
            winners = [x for x in outcomes if x is not None]
            self.assertEqual(len(winners), 1, outcomes)
            self.assertEqual(store.get_task("TASK-0001", now=3)["lease"]["lease_id"], winners[0])
            self.assertEqual([e["event"] for e in store.journal()], ["task_registered","lease_acquired"])
            self.assertTrue(store.journal_health()["ok"])
            replacement = store.acquire_lease("TASK-0001", session="shared", now=33)["lease"]["lease_id"]
            self.assertNotEqual(replacement,winners[0])

    def test_same_session_direct_dispatch_cannot_replace_live_request_or_lease(self):
        with tempfile.TemporaryDirectory() as root:
            store = PC.ProgrammeControlStore(root)
            store.register_task(make_task(), session="shared")
            node = FakeFederationNode()
            self.addCleanup(node.stop)
            started, release = threading.Event(), threading.Event()
            class GatedClient(HttpFederationClient):
                def delegate(self, endpoint, request, *, timeout=None):
                    started.set()
                    if not release.wait(timeout=10):
                        raise RuntimeError("fixture wait expired")
                    return super().delegate(endpoint, request, timeout=timeout)
            first = FederationOrchestrator(store, "shared", client=GatedClient())
            first.register_peer(node.endpoint, "token-b", expect_project="Ergynth")
            second = FederationOrchestrator(PC.ProgrammeControlStore(root), "shared")
            args = dict(capability="engineering.file_read",payload={"path":"manifest.json"},verify=VERIFY)
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                running = pool.submit(first.dispatch_task,"TASK-108-0001",**args)
                try:
                    self.assertTrue(started.wait(timeout=5))
                    files = [Path(store.state_path),Path(store.journal_path),Path(first.requests_path)]
                    before = [p.read_bytes() for p in files]
                    # Same idempotency key, distinct key, stale expected revision,
                    # and a wrong explicit managed-lease token all lack authority.
                    for kwargs in ({}, {"idempotency_key":"different"},
                                   {"expected_revision":0}, {"manage_lease":False,"expected_lease_id":"wrong"}):
                        result = second.dispatch_task("TASK-108-0001",**args,**kwargs)
                        self.assertFalse(result["ok"],result)
                        self.assertIn(result["classification"],("lease_conflict","conflict"))
                        self.assertEqual([p.read_bytes() for p in files],before)
                        self.assertEqual(node.requests,[])
                finally:
                    release.set()
                completed = running.result(timeout=10)
            self.assertTrue(completed["ok"],completed)
            self.assertEqual(len(node.invocations),1)
            self.assertEqual(len(node.requests),1)
            self.assertEqual(store.get_task("TASK-108-0001")["status"],"completed")
            replay=second.dispatch_task("TASK-108-0001",**args)
            self.assertTrue(replay["duplicate_suppressed"])
            self.assertEqual(len(node.requests),1)
