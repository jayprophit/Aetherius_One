"""Local synthetic queue/bus persistence and fencing regression fixtures."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness.queue import DurableQueue,QueueError
from harness.agent_runtime import MessageBus,AgentRuntimeError


class DurableQueueBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=str(Path(self.tmp.name)/"queue.json")

    def test_conflicting_key_does_not_return_unrelated_work(self):
        q=DurableQueue(self.path)
        first=q.enqueue({"work":"first"},client_key="fixture")
        self.assertEqual(q.enqueue({"work":"first"},client_key="fixture")["id"],first["id"])
        with self.assertRaises(QueueError):q.enqueue({"work":"different"},client_key="fixture")
        self.assertEqual(q.stats()["total"],1)

    def test_corruption_is_not_silently_reset_or_overwritten(self):
        Path(self.path).write_text("{broken")
        with self.assertRaises(QueueError):DurableQueue(self.path)
        self.assertEqual(Path(self.path).read_text(),"{broken")

    def test_two_instances_do_not_lose_updates(self):
        q1=DurableQueue(self.path);q2=DurableQueue(self.path)
        q1.enqueue({"job":1},client_key="one")
        q2.enqueue({"job":2},client_key="two")
        self.assertEqual(DurableQueue(self.path).stats()["total"],2)

    def test_old_lease_cannot_ack_new_worker_or_unleased_item(self):
        q1=DurableQueue(self.path)
        item=q1.enqueue({"job":1})
        with self.assertRaises(QueueError):q1.ack(item["id"])
        with patch("harness.queue.time.time",return_value=100): first=q1.reserve("worker-a",lease_seconds=10)
        q2=DurableQueue(self.path)
        with patch("harness.queue.time.time",return_value=111):
            second=q2.reserve("worker-b",lease_seconds=10)
            self.assertNotEqual(first["lease_id"],second["lease_id"])
            with self.assertRaises(QueueError):q1.ack(item["id"])
            with self.assertRaises(QueueError):q2.ack(item["id"])
            q2.ack(item["id"],lease_id=second["lease_id"])
        self.assertEqual(DurableQueue(self.path).stats()["counts"]["done"],1)

    def test_expiry_and_invalid_limits_cannot_lease_unbounded(self):
        q=DurableQueue(self.path)
        for bad in (True,-1,1.5):
            with self.assertRaises(QueueError):q.enqueue({"job":1},max_retries=bad)
        item=q.enqueue({"job":2},max_retries=1)
        with patch("harness.queue.time.time",return_value=100):q.reserve("a",lease_seconds=1)
        with patch("harness.queue.time.time",return_value=102):self.assertIsNone(q.reserve("b",lease_seconds=1))
        self.assertEqual(q.stats()["counts"]["failed"],1)

    def test_payload_and_read_snapshot_are_detached_and_finite(self):
        payload={"nested":[1]};q=DurableQueue(self.path)
        item=q.enqueue(payload);payload["nested"].append(2);item["payload"]["nested"].append(3)
        self.assertEqual(q.data["items"][item["id"]]["payload"],{"nested":[1]})
        with self.assertRaises(QueueError):q.enqueue({"bad":float("nan")})


    def test_reopen_requires_exact_token_and_replay_is_refused(self):
        q=DurableQueue(self.path);item=q.enqueue({"job":1})
        lease=q.reserve("worker",lease_seconds=60)
        reopened=DurableQueue(self.path)
        with self.assertRaises(QueueError):reopened.ack(item["id"])
        with self.assertRaises(QueueError):reopened.ack(item["id"],lease_id="wrong")
        reopened.ack(item["id"],lease_id=lease["lease_id"])
        with self.assertRaises(QueueError):q.ack(item["id"],lease_id=lease["lease_id"])
        self.assertEqual(q.stats()["counts"]["done"],1)

    def test_atomic_failure_and_duplicate_json_refused(self):
        q=DurableQueue(self.path);q.enqueue({"one":1})
        before=Path(self.path).read_bytes()
        with patch("harness.local_json_state.os.replace",side_effect=OSError("fixture")):
            with self.assertRaises(QueueError):q.enqueue({"two":2})
        self.assertEqual(Path(self.path).read_bytes(),before)
        self.assertEqual(q.stats()["total"],1)
        Path(self.path).write_text('{"items":{},"items":{},"order":[],"keys":{}}')
        with self.assertRaises(QueueError):DurableQueue(self.path)

    def test_prior_schema_queued_is_readable_active_legacy_fails_closed(self):
        item={"id":"q-fixture","payload":{"job":1},"state":"queued","attempts":0,
              "max_retries":2,"client_key":None,"created_at":1.0}
        state={"items":{"q-fixture":item},"order":["q-fixture"],"keys":{}}
        Path(self.path).write_text(json.dumps(state))
        q=DurableQueue(self.path)
        token=q.reserve("worker",lease_seconds=60)
        q.ack("q-fixture",lease_id=token["lease_id"])
        self.assertEqual(q.stats()["counts"]["done"],1)
        item.update(state="leased",attempts=1,worker_id="legacy",leased_at=1.0,lease_expires=2.0)
        Path(self.path).write_text(json.dumps(state));before=Path(self.path).read_bytes()
        with self.assertRaises(QueueError):DurableQueue(self.path)
        self.assertEqual(Path(self.path).read_bytes(),before)

    def test_cross_process_claims_are_serialized(self):
        q=DurableQueue(self.path);item=q.enqueue({"job":1})
        script=("import json,sys;from harness.queue import DurableQueue;"
                "print(json.dumps(DurableQueue(sys.argv[1]).reserve(sys.argv[2],60)))")
        children=[subprocess.Popen([sys.executable,"-c",script,self.path,n],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) for n in ("a","b")]
        results=[]
        try:
            for proc in children:
                out,err=proc.communicate(timeout=15)
                self.assertEqual(proc.returncode,0,err)
                results.append(json.loads(out))
        finally:
            for proc in children:
                if proc.poll() is None:proc.kill();proc.wait()
        winners=[r for r in results if r is not None]
        self.assertEqual(len(winners),1)
        self.assertEqual(winners[0]["id"],item["id"])
        q.ack(item["id"],lease_id=winners[0]["lease_id"])

    def test_lease_expiry_and_clock_regression_refuse_ack(self):
        q=DurableQueue(self.path);item=q.enqueue({"job":1})
        with patch("harness.queue.time.time",return_value=100):lease=q.reserve("a",10)
        for now in [99,110,111]:
            with patch("harness.queue.time.time",return_value=now),self.assertRaises(QueueError):
                q.ack(item["id"],lease_id=lease["lease_id"])


class MessageBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=str(Path(self.tmp.name)/"messages.json")

    def test_exact_client_key_and_detached_handoff(self):
        b=MessageBus(self.path)
        first=b.send("a","b","fixture",client_key="x")
        first["content"]="rewritten"
        self.assertEqual(b.inbox("b")[0]["content"],"fixture")
        with self.assertRaises(AgentRuntimeError):b.send("a","c","different",client_key="x")
        self.assertEqual(len(b.inbox("b")),1)

    def test_malformed_message_file_not_reset_and_multi_instance_preserves(self):
        Path(self.path).write_text("{broken")
        with self.assertRaises(AgentRuntimeError):MessageBus(self.path)
        self.assertEqual(Path(self.path).read_text(),"{broken")
        Path(self.path).unlink()
        a=MessageBus(self.path);b=MessageBus(self.path)
        a.send("a","b","one");b.send("c","b","two")
        self.assertEqual(len(MessageBus(self.path).inbox("b")),2)

    def test_bus_read_flags_and_write_failure_preserve_exact_contents(self):
        a=MessageBus(self.path);b=MessageBus(self.path)
        sent=a.send("a","b","fixture",client_key="x")
        b.mark_read(sent["id"])
        self.assertEqual(a.inbox("b",unread_only=True),[])
        self.assertTrue(a.inbox("b")[0]["read"])
        before=Path(self.path).read_bytes()
        with patch("harness.local_json_state.os.replace",side_effect=OSError("fixture")):
            with self.assertRaises(AgentRuntimeError):a.send("a","b","not committed")
        self.assertEqual(Path(self.path).read_bytes(),before)
        self.assertEqual(len(a.inbox("b")),1)
