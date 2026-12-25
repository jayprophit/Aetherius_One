"""Regression tests for durable controls at bounded work-package boundaries."""
import tempfile
import unittest
from unittest.mock import patch

from harness.continuous_controller import ContinuousController
from harness.store import StateLocked, StoreError


class TestContinuousControllerControls(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.TemporaryDirectory()
        self.state = tempfile.TemporaryDirectory()
        self.addCleanup(self.repo.cleanup)
        self.addCleanup(self.state.cleanup)
        self.runner = ContinuousController(self.repo.name, self.state.name, batch_size=2, max_batches=1)
        self.control = ContinuousController(self.repo.name, self.state.name)

    @patch("harness.continuous_controller.auto_delivery.generate_from_crosswalk")
    @patch("harness.continuous_controller.bounded_delivery.select_next", return_value=None)
    def test_pause_from_another_instance_prevents_dispatch(self, select, generate):
        self.control.pause()
        with patch("harness.continuous_controller.RequirementsEngine.termination_status", return_value="IN_PROGRESS"):
            result = self.runner.run()
        self.assertTrue(result["paused"])
        self.assertEqual(result["termination_status"], "PAUSED")
        generate.assert_not_called()
        select.assert_not_called()

    @patch("harness.continuous_controller.auto_delivery.generate_from_crosswalk")
    @patch("harness.continuous_controller.bounded_delivery.select_next", return_value="INF-047")
    @patch("harness.continuous_controller.bounded_delivery.run_package")
    def test_stop_between_packages_is_persisted(self, package, select, generate):
        def stop_after_dispatch(*args):
            self.control.stop()
            return {"requirement_id": "INF-047", "ok": True}

        package.side_effect = stop_after_dispatch
        with patch("harness.continuous_controller.RequirementsEngine.termination_status", return_value="IN_PROGRESS"):
            result = self.runner.run()
        self.assertEqual(package.call_count, 1)
        self.assertTrue(result["stopped"])
        self.assertEqual(result["termination_status"], "SUSPENDED")
        self.assertEqual(result["history"][0]["selected"], ["INF-047"])
        self.assertEqual(result["next_batch"], 2)
        latest = ContinuousController(self.repo.name, self.state.name)
        self.assertTrue(latest.state["stopped"])
        self.assertEqual(latest.state["next_batch"], 2)
        self.control.resume()
        latest = ContinuousController(self.repo.name, self.state.name)
        self.assertTrue(latest.state["stopped"])
        self.assertEqual(latest.state["next_batch"], 2)

    @patch("harness.continuous_controller.auto_delivery.generate_from_crosswalk")
    @patch("harness.continuous_controller.bounded_delivery.select_next", return_value=None)
    def test_concurrent_runner_lock_fails_closed(self, select, generate):
        lock = self.runner.store.lock(self.runner.DOC + "_runner")
        self.addCleanup(self.runner.store.unlock, lock)
        with patch("harness.continuous_controller.RequirementsEngine.termination_status", return_value="IN_PROGRESS"):
            with self.assertRaises(StateLocked):
                self.runner.run()
        generate.assert_not_called()


    @patch("harness.continuous_controller.auto_delivery.generate_from_crosswalk")
    @patch("harness.continuous_controller.bounded_delivery.select_next", return_value="INF-047")
    @patch("harness.continuous_controller.bounded_delivery.run_package")
    def test_stop_during_selection_prevents_dispatch(self, package, select, generate):
        def select_and_stop(*args):
            self.control.stop()
            return "INF-047"

        select.side_effect = select_and_stop
        result = self.runner.run()
        package.assert_not_called()
        self.assertEqual(result["batches_executed"], 0)
        self.assertEqual(result["termination_status"], "SUSPENDED")

    @patch("harness.continuous_controller.auto_delivery.generate_from_crosswalk")
    @patch("harness.continuous_controller.bounded_delivery.select_next", return_value="INF-047")
    @patch("harness.continuous_controller.bounded_delivery.run_package")
    def test_normal_batch_and_pause_preserve_checkpoint(self, package, select, generate):
        package.return_value = {"requirement_id": "INF-047", "ok": True}
        with patch("harness.continuous_controller.RequirementsEngine.termination_status", return_value="IN_PROGRESS"):
            result = self.runner.run()
        self.assertEqual(result["batches_executed"], 1)
        self.assertEqual(result["next_batch"], 2)
        self.assertEqual(package.call_count, 2)
        self.assertFalse(result["programme_complete"])
        self.control.pause()
        latest = ContinuousController(self.repo.name, self.state.name)
        self.assertEqual(latest.state["batches"], result["history"])
        self.assertEqual(latest.state["next_batch"], 2)
        self.assertTrue(latest.state["paused"])

    @patch("harness.continuous_controller.auto_delivery.generate_from_crosswalk", side_effect=RuntimeError("fixture failure"))
    def test_runner_lock_released_on_exception(self, generate):
        with self.assertRaises(RuntimeError):
            self.runner.run()
        lock = self.runner.store.lock(self.runner.DOC + "_runner", timeout=0)
        self.runner.store.unlock(lock)

    @patch("harness.continuous_controller.auto_delivery.generate_from_crosswalk")
    def test_invalid_control_state_fails_closed(self, generate):
        self.runner.store.write(self.runner.DOC, {"schema": "invalid"})
        with self.assertRaises(StoreError):
            self.runner.run()
        generate.assert_not_called()
        self.assertEqual(self.runner.store.read(self.runner.DOC), {"schema": "invalid"})


if __name__ == "__main__":
    unittest.main()
