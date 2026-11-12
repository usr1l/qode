"""Model commands share ownership without starting a conversation runtime."""

from dataclasses import replace
import json
import multiprocessing
from pathlib import Path
import tempfile
import time
import unittest

from local_harness.config import RuntimeConfig
from local_harness.coordination import ModelAccessBusy, model_access
from local_harness.errors import BusyError
from local_harness.model_operations import ModelOperations
from local_harness.model_selection import read_active_selection, save_active_selection, selected_config
from local_harness.model_transport import AdapterError
from local_harness.models import ModelManager, ModelError
from test_models import Backend, FakeAdapter, healthy_host, instance, model


def _foreign_operation(directory, pipe):
    with model_access(directory, exclusive=True, recovery=True):
        path = Path(directory) / "model-operation.json"
        path.write_text(json.dumps({"id": "foreign", "phase": "loading", "endpoint": "http://127.0.0.1:1234/v1"}))
        pipe.send("ready")
        pipe.recv()
    pipe.close()


class SharedModelOperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.config = RuntimeConfig(state_dir=self.temp.name, model="qode", model_load_timeout=2, model_cancel_grace=1)
        self.backend = Backend([model("first"), model("second")])

    def operations(self):
        adapter = FakeAdapter(self.backend)
        manager = ModelManager(self.config, self.backend, adapter, healthy_host)
        operations = ModelOperations(manager)
        self.addCleanup(operations.close)
        return operations

    def wait(self, operations):
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            job = operations.snapshot()
            if job and job["phase"] in {"succeeded", "failed", "cancelled", "unknown", "needs_confirmation"}:
                if operations._thread:
                    operations._thread.join(2)
                return job
            time.sleep(.01)
        self.fail(str(operations.snapshot()))

    def test_observer_sees_live_owner_and_cannot_cancel_it(self):
        owner = self.operations()
        owner.models.adapter.release.clear()
        job = owner.start("first")
        self.assertTrue(owner.models.adapter.entered.wait(1))
        observer = self.operations()
        self.assertEqual(observer.snapshot()["phase"], "loading")
        self.assertFalse(observer.snapshot()["cancelable"])
        self.assertIn("Owner:", observer.snapshot()["message"])
        with self.assertRaises(BusyError):
            observer.cancel(job["id"])
        with self.assertRaises(BusyError):
            observer.start("second")
        self.assertEqual(observer.models.adapter.calls, [])
        owner.models.adapter.release.set()
        self.assertEqual(self.wait(owner)["phase"], "succeeded")
        self.assertEqual(observer.snapshot()["phase"], "succeeded")

    def test_cross_process_owner_and_crash_record_block_stale_controller(self):
        observer = self.operations()
        context = multiprocessing.get_context("spawn")
        parent, child = context.Pipe()
        process = context.Process(target=_foreign_operation, args=(self.temp.name, child))
        process.start()
        try:
            self.assertTrue(parent.poll(5))
            self.assertEqual(parent.recv(), "ready")
            self.assertEqual(observer.snapshot()["phase"], "loading")
            with self.assertRaises(BusyError):
                observer.start("first")
            parent.send("exit")
            process.join(5)
            self.assertEqual(process.exitcode, 0)
            self.assertEqual(observer.snapshot()["phase"], "unknown")
            with self.assertRaises(BusyError):
                observer.start("first")
            persisted = json.loads(observer._record.read_text())
            self.assertEqual((persisted["id"], persisted["phase"]), ("foreign", "loading"))
            self.assertEqual(observer.models.adapter.calls, [])
        finally:
            if process.is_alive():
                process.terminate()
            process.join(5)
            parent.close()
            child.close()

    def test_stale_writer_cannot_replace_a_newer_completed_record(self):
        older = self.operations()
        older.start("first")
        old_job = self.wait(older)
        newer = self.operations()
        newer.start("second")
        new_job = self.wait(newer)
        self.assertNotEqual(old_job["id"], new_job["id"])
        with self.assertRaises(BusyError):
            older._update(phase="cancelled")
        self.assertEqual(json.loads(older._record.read_text())["id"], new_job["id"])

    def test_verified_active_selection_does_not_replace_saved_default(self):
        operations = self.operations()
        operations.start("first")
        job = self.wait(operations)
        value = read_active_selection(self.config)
        self.assertEqual((value["model_key"], value["identifier"]), ("first", job["identifier"]))
        self.assertEqual(self.config.model, "qode")
        self.assertEqual(selected_config(self.config).model, job["identifier"])
        other_endpoint = replace(self.config, endpoint="http://127.0.0.1:4321/v1")
        self.assertIsNone(read_active_selection(other_endpoint))
        self.assertEqual(selected_config(other_endpoint).model, "qode")

    def test_unload_removes_only_the_selected_instance_and_selection(self):
        self.backend.models[0]["loaded_instances"] = [instance("selected")]
        self.backend.models[1]["loaded_instances"] = [instance("unrelated")]
        save_active_selection(self.config, "selected", "first", "medium")
        operations = self.operations()
        operations.unload()
        self.assertEqual(self.wait(operations)["phase"], "succeeded")
        self.assertEqual(self.backend.models[0]["loaded_instances"], [])
        self.assertEqual(self.backend.models[1]["loaded_instances"][0]["id"], "unrelated")
        self.assertIsNone(read_active_selection(self.config))
        self.assertEqual(self.config.model, "qode")

    def test_unload_is_blocked_during_inference_and_rejects_ambiguous_key(self):
        self.backend.models[0]["loaded_instances"] = [instance("one"), instance("two")]
        operations = self.operations()
        with model_access(self.config.state_dir):
            with self.assertRaises(ModelAccessBusy):
                operations.unload("one")
        with self.assertRaises(ModelError):
            operations.unload("first")
        self.assertEqual(operations.models.adapter.calls, [])
        self.assertEqual(len(self.backend.models[0]["loaded_instances"]), 2)

    def test_lost_unload_result_is_unknown_until_read_only_recovery(self):
        self.backend.models[0]["loaded_instances"] = [instance("selected")]
        operations = self.operations()
        original = operations.models.adapter.call
        def call(action, **arguments):
            result = original(action, **arguments)
            if action == "unload":
                raise AdapterError("lost reply")
            return result
        operations.models.adapter.call = call
        operations.unload("selected")
        job = self.wait(operations)
        self.assertEqual(job["phase"], "unknown")
        self.assertEqual(operations.reconcile(job["id"])["phase"], "succeeded")
        self.assertEqual(sum(action == "unload" for action, _ in operations.models.adapter.calls), 1)

    def test_portable_load_sends_context_without_laptop_gpu_ratio(self):
        operations = self.operations()
        operations.start("first")
        self.assertEqual(self.wait(operations)["phase"], "succeeded")
        load = next(args for action, args in operations.models.adapter.calls if action == "load")
        self.assertEqual(load["config"], {"contextLength": self.config.context_tokens})


if __name__ == "__main__":
    unittest.main()
