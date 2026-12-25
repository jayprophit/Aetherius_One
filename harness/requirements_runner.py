"""Programme runner for the Requirements Completion Engine.

Implements real bounded/continuous execution loops with checkpointing, recovery, no-progress
detection, pause/resume/stop and emergency stop. It never spawns models or remote jobs itself;
execution and independent verification are supplied by authorised adapters/callbacks.
"""
import json, os, time
from .requirements_engine import RequirementsEngine

class RunnerError(Exception): pass

class ProgrammeRunner:
    def __init__(self, engine, executor, verifier, worker="pi-host-executor", batch_size=1,
                 max_cycles=10, stop_event=None, backoff_seconds=0.0):
        if not isinstance(engine, RequirementsEngine): raise RunnerError("engine required")
        if not callable(executor) or not callable(verifier): raise RunnerError("authorised executor and independent verifier required")
        self.engine = engine; self.executor = executor; self.verifier = verifier
        self.worker = worker; self.batch_size = int(batch_size); self.max_cycles = int(max_cycles)
        self.stop_event = stop_event; self.backoff_seconds = float(backoff_seconds)
        self.last_status = None
    def _stop_requested(self):
        return bool(self.engine._d.get("stopped") or self.engine._d.get("paused") or (self.stop_event is not None and self.stop_event.is_set()))
    def run_once(self):
        self.engine.recover()
        if self.engine._d["cursor"].get("remaining_unmapped", 0) > 0:
            self.engine.reconcile_batch(self.batch_size)
        if not self.engine._eligible():
            self.engine.generate_work_packages(limit=self.batch_size, priorities=("P0", "P1"))
        out = self.engine.run_cycle(self.executor, self.verifier, worker=self.worker, batch_size=self.batch_size)
        out["termination_status"] = self.engine.termination_status()
        self.last_status = out; return out
    def run_batch(self, cycles=None):
        total = 0; cycles_done = 0; no_progress = 0; max_c = int(cycles or self.max_cycles)
        while cycles_done < max_c:
            if self._stop_requested(): break
            before = (self.engine._d["cursor"].get("processed_unmapped", 0), len([r for r in self.engine._d["requirements"].values() if r["status"] == "COMPLETE"]))
            out = self.run_once(); total += int(out.get("executed", 0)); cycles_done += 1
            after = (self.engine._d["cursor"].get("processed_unmapped", 0), len([r for r in self.engine._d["requirements"].values() if r["status"] == "COMPLETE"]))
            if before == after and int(out.get("executed", 0)) == 0: no_progress += 1
            else: no_progress = 0
            if no_progress >= 3: break
            if self.backoff_seconds > 0: time.sleep(self.backoff_seconds)
            if self._stop_requested(): break
        return {"cycles": cycles_done, "executed": total, "stopped": self._stop_requested(),
                "no_progress_cycles": no_progress, "cursor": self.engine._d["cursor"],
                "last": self.last_status, "termination_status": self.engine.termination_status()}
    def run_continuous(self, max_cycles=100, max_seconds=60):
        started = time.time(); total = 0; cycles = 0; no_progress = 0
        while cycles < int(max_cycles) and (time.time() - started) < float(max_seconds):
            if self._stop_requested(): break
            before = (self.engine._d["cursor"].get("processed_unmapped", 0), len([r for r in self.engine._d["requirements"].values() if r["status"] == "COMPLETE"]))
            out = self.run_once(); total += int(out.get("executed", 0)); cycles += 1
            after = (self.engine._d["cursor"].get("processed_unmapped", 0), len([r for r in self.engine._d["requirements"].values() if r["status"] == "COMPLETE"]))
            if before == after and int(out.get("executed", 0)) == 0: no_progress += 1
            else: no_progress = 0
            if no_progress >= 3: break
            if self.backoff_seconds > 0: time.sleep(self.backoff_seconds)
        return {"cycles": cycles, "executed": total, "elapsed_seconds": round(time.time() - started, 3),
                "stopped": self._stop_requested(), "no_progress_cycles": no_progress,
                "cursor": self.engine._d["cursor"], "last": self.last_status,
                "termination_status": self.engine.termination_status()}
    def emergency_stop(self, reason="emergency stop requested"):
        self.engine._d["stopped"] = True; self.engine._event("emergency_stop", reason=reason); self.engine._save()
        return {"stopped": True, "reason": reason}
    def status(self):
        return {"mode": self.engine._d["mode"], "paused": self.engine._d.get("paused"),
                "stopped": self.engine._d.get("stopped"), "cursor": self.engine._d["cursor"],
                "last": self.last_status, "termination_status": self.engine.termination_status()}
