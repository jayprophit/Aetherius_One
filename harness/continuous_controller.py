"""Durable continuous engineering batch controller with automatic batch selection and checkpoints.

Pause and stop are cooperative controls: they are reloaded at work-package
boundaries, not a guarantee of preempting an already dispatched package.
"""
import os
import time

from . import auto_delivery, bounded_delivery
from .requirements_engine import RequirementsEngine
from .store import StoreError


class ContinuousController:
    DOC = "continuous_controller"

    def __init__(self, repo_root, state_root, batch_size=2, max_batches=10):
        self.repo_root = os.path.abspath(repo_root)
        self.state_root = os.path.abspath(state_root)
        self.batch_size = int(batch_size)
        self.max_batches = int(max_batches)
        self.store = RequirementsEngine(self.repo_root, self.state_root).store
        self.state = self._read_state()

    @staticmethod
    def _default():
        return {"schema": "continuous-controller/v1", "batches": [], "next_batch": 1,
                "paused": False, "stopped": False}

    def _read_state(self):
        state = self.store.read(self.DOC, self._default())
        if (not isinstance(state, dict)
                or state.get("schema") != "continuous-controller/v1"
                or not isinstance(state.get("batches"), list)
                or type(state.get("next_batch")) is not int
                or state["next_batch"] < 1
                or type(state.get("paused")) is not bool
                or type(state.get("stopped")) is not bool):
            raise StoreError("invalid continuous controller state; explicit recovery required")
        return state

    def _mutate(self, change):
        # Atomic read/modify/write under the existing store lock. Never overwrite a
        # stop or a newer checkpoint using this instance's stale snapshot.
        lock = self.store.lock(self.DOC)
        try:
            state = self._read_state()
            change(state)
            self.store.write(self.DOC, state)
            self.state = state
        finally:
            self.store.unlock(lock)

    def pause(self):
        self._mutate(lambda state: state.update(paused=True))

    def resume(self):
        # Resume clears pause only; an explicit stop remains latched.
        self._mutate(lambda state: state.update(paused=False))

    def stop(self):
        self._mutate(lambda state: state.update(stopped=True))

    def _should_halt(self):
        self.state = self._read_state()
        return self.state["paused"] or self.state["stopped"]

    def _record_batch(self, batch):
        num = batch["batch"]

        def append(state):
            if state["next_batch"] != num:
                raise StoreError("continuous controller batch changed; explicit recovery required")
            state["batches"].append(batch)
            state["next_batch"] = num + 1

        self._mutate(append)

    def run(self):
        # Only one runner may select and checkpoint packages in this state root.
        # Separate control-document locking permits pause/stop during work. A
        # stale runner lock requires the existing explicit operator recovery.
        runner_lock = self.store.lock(self.DOC + "_runner", timeout=0)
        try:
            executed_batches = 0
            while executed_batches < self.max_batches and not self._should_halt():
                auto_delivery.generate_from_crosswalk(self.repo_root, self.state_root,
                                                      limit=self.batch_size * 2)
                results = []
                for _ in range(self.batch_size):
                    if self._should_halt():
                        break
                    rid = bounded_delivery.select_next(self.repo_root, self.state_root)
                    if not rid or self._should_halt():
                        break
                    results.append(bounded_delivery.run_package(self.repo_root, self.state_root, rid))
                if not results:
                    break
                num = self._read_state()["next_batch"]
                batch = {"batch": num, "started_auto": True,
                         "selected": [r["requirement_id"] for r in results], "results": results,
                         "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                eng = RequirementsEngine(self.repo_root, self.state_root)
                cp_path = os.path.join(self.state_root, "state",
                                       "checkpoint-continuous-batch-%03d.json" % num)
                cp = eng.export_checkpoint(cp_path)
                batch["checkpoint"] = {"path": cp_path, "digest": cp["digest"]}
                self._record_batch(batch)
                executed_batches += 1
            self.state = self._read_state()
            eng = RequirementsEngine(self.repo_root, self.state_root)
            term = ("SUSPENDED" if self.state["stopped"] else
                    "PAUSED" if self.state["paused"] else eng.termination_status())
            return {"batches_executed": executed_batches, "next_batch": self.state["next_batch"],
                    "paused": self.state["paused"], "stopped": self.state["stopped"],
                    "history": self.state["batches"], "termination_status": term,
                    "programme_complete": term == "PROGRAMME_COMPLETE"}
        finally:
            self.store.unlock(runner_lock)
