"""Malformed scheduler state cannot re-enable stopped execution or spent budget."""
import json
import os
from pathlib import Path
import unittest

from harness.engineering_scheduler import SchedulerError
from harness.tests import test_engineering_scheduler as fixture_module

task = fixture_module.task


class SchedulerStateBoundaryTests(unittest.TestCase):
    def setUp(self):
        # Reuse the real scheduler fixture, not an injected state machine.
        self.fixture = fixture_module.SchedulerTests(methodName="test_empty_queue")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.sched = self.fixture.sched
        self.path = Path(self.sched.state_path)

    def refused(self):
        before = self.path.read_bytes()
        with self.assertRaises(SchedulerError) as ctx:
            self.sched.run_one(now=self.fixture.clock["t"])
        self.assertEqual(ctx.exception.code, "state_corrupt")
        self.assertEqual(self.path.read_bytes(), before)
        return before

    def test_duplicate_emergency_stop_cannot_dispatch(self):
        self.fixture.store.register_task(task("TASK-DUPLICATE-STOP"),session="s")
        self.sched.emergency_stop("operator stop")
        raw = self.path.read_text()
        self.path.write_text(raw[:-1]+', "emergency_stop": false}')
        original = self.refused()
        self.assertEqual(self.fixture.calls, [])
        copies = list(self.path.parent.glob("scheduler-state.json.corrupt-*"))
        self.assertEqual(len(copies), 1)
        self.assertEqual(copies[0].read_bytes(), original)

    def test_duplicate_budget_cannot_reserve_second_action(self):
        self.fixture.store.register_task(task("TASK-BUDGET-ONE"),session="s")
        self.fixture.store.register_task(task("TASK-BUDGET-TWO"),session="s")
        self.sched = self.fixture.make(max_actions=1)
        self.assertTrue(self.sched.run_one(now=self.fixture.clock["t"])["ok"])
        before = self.path.read_text()
        self.path.write_text(before[:-1]+', "actions_used": 0}')
        self.refused()
        self.assertEqual(len(self.fixture.calls),1)

    def test_nested_duplicate_attempt_and_nonfinite_history_refused(self):
        self.fixture.store.register_task(task("TASK-CORRUPT"),session="s")
        initial = json.loads(self.path.read_text())
        for value in ('"attempts":{"TASK-CORRUPT":{"count":1,"count":0,"next_eligible_at":0}}',
                      '"history":[{"at":NaN}]', '"history":[{"at":1e999}]'):
            key = value.split(':',1)[0].strip('"')
            raw = json.dumps({k:v for k,v in initial.items() if k!=key})
            self.path.write_text(raw[:-1]+', '+value+'}')
            self.refused()
        self.assertEqual(self.fixture.calls, [])
        # Repeated corrupt snapshots cannot overwrite prior evidence.
        copies = list(self.path.parent.glob("scheduler-state.json.corrupt-*"))
        self.assertEqual(len(copies),3)
        self.assertEqual(len({p.read_bytes() for p in copies}),3)

    @unittest.skipUnless(hasattr(os,"symlink") and os.name!="nt", "POSIX link fixture")
    def test_symlinked_state_refused_without_copying_link_target(self):
        target = self.path.parent/"external-fixture.json"
        self.path.rename(target)
        self.path.symlink_to(target)
        with self.assertRaises(SchedulerError) as ctx:
            self.sched.run_one(now=self.fixture.clock["t"])
        self.assertEqual(ctx.exception.code,"state_corrupt")
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(list(self.path.parent.glob("scheduler-state.json.corrupt-*")), [])
        self.assertEqual(self.fixture.calls, [])
