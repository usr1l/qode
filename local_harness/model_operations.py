"""One explicit model operation, with durable identity and truthful recovery."""

import copy
import json
import os
from pathlib import Path
import queue
import threading
import time
import uuid

from .models import ModelError, reasoning_options, validate_model_key
from .model_transport import AdapterError, AdapterSetupError
from .errors import BusyError
from .coordination import ACTIVE_MODEL_PHASES, TERMINAL_MODEL_PHASES, model_access
from .model_selection import ModelSelection, save_active_selection, clear_active_selection
from .state import atomic_write
from .inference_state import reconcile_idle_inference

MIB = 1024 * 1024
ACTIVE = ACTIVE_MODEL_PHASES


class ConfirmationRequired(Exception):
    def __init__(self, assessment):
        self.assessment = assessment


class ModelOperations:
    def __init__(self, models, runtime=None, *, owner=None):
        self.models, self.config = models, models.config
        self.owner = owner or ("browser" if runtime is not None else "cli")
        self.runtime = runtime if runtime is not None else ModelSelection(self.config)
        self._lock = threading.RLock()
        self._cancel = threading.Event()
        self._thread = None
        self._operation_access = None
        self._write_access = False
        self._owned_job_id = None
        self._local_dirty = False
        self._assessments = {}
        self._record = Path(self.config.state_dir) / "model-operation.json"
        self._job = None
        self._refresh()

    def _read_record(self):
        if not self._record.exists():
            return None
        try:
            if self._record.stat().st_size > 1024 * 1024:
                raise ValueError("Oversized operation record")
            job = json.loads(self._record.read_text(encoding="utf-8"))
            if (not isinstance(job, dict) or not isinstance(job.get("id"), str) or not job["id"] or not isinstance(job.get("phase"), str)
                    or job.get("phase") not in ACTIVE | TERMINAL_MODEL_PHASES):
                raise ValueError("Invalid operation record")
            return job
        except (OSError, ValueError):
            return {"id": "invalid-record", "phase": "unknown", "corrupt": True,
                    "message": "Model operation recovery record cannot be read. Resolve the load in LM Studio and confirm stopped."}

    def _refresh(self, *, classify=True):
        """Observers never mutate the shared journal or a live owner's state."""
        if self._operation_access is not None or self._write_access or self._local_dirty:
            return
        self._job = self._read_record()
        if classify and self._job and self._job.get("phase") in ACTIVE - {"unknown"}:
            try:
                with model_access(self.config.state_dir, exclusive=True, recovery=True):
                    self._job = self._read_record()
                    if self._job and self._job.get("phase") in ACTIVE:
                        self._job = {**self._job, "phase": "unknown",
                                     "message": "The model operation no longer owns its lease. Reconcile its state before retrying."}
            except ValueError:
                pass  # The active owner still has the exclusive model lease.

    @property
    def busy(self):
        with self._lock:
            self._refresh()
            return self._operation_access is not None or self._job is not None and self._job.get("phase") in ACTIVE

    def snapshot(self):
        with self._lock:
            self._refresh()
            job = copy.deepcopy(self._job)
        if job:
            job["elapsed_seconds"] = round(max(0, time.time() - job.get("started", time.time())), 1)
            job["cancelable"] = self._owned_job_id == job["id"]
            if not job["cancelable"] and job.get("phase") in ACTIVE | {"needs_confirmation"}:
                job["message"] = (job.get("message", "") +
                    f" Owner: {job.get('owner_client', 'another client')} (PID {job.get('owner_pid', 'unknown')}); status: {job['phase']}.")
        return job

    def _busy_message(self):
        job = self.snapshot() or {}
        return (f"Model operation {job.get('phase', 'active')} belongs to {job.get('owner_client', 'another client')} "
                f"(PID {job.get('owner_pid', 'unknown')}). Stop it in that client or run qode model recover after it exits.")

    def _update(self, *, persist=True, require_persist=False, **changes):
        with self._lock:
            if persist and self._operation_access is None and not self._write_access:
                if not self._job or self._owned_job_id != self._job.get("id"):
                    raise BusyError("Only the operation owner may update this journal. Use recovery for unresolved work.")
                with model_access(self.config.state_dir, exclusive=True, recovery=True):
                    current = self._read_record()
                    if current and self._job and current["id"] != self._job["id"]:
                        raise BusyError("A newer model operation owns the recovery record.")
                    if current and not self._local_dirty:
                        self._job = current
                    self._write_access = True
                    try:
                        return self._update(persist=persist, require_persist=require_persist, **changes)
                    finally:
                        self._write_access = False
            self._job.update(changes)
            self._job["updated"] = time.time()
            if persist:
                try:
                    self._record.parent.mkdir(parents=True, exist_ok=True)
                    atomic_write(self._record, json.dumps(self._job))
                    self._record.chmod(0o600)
                    self._local_dirty = False
                except OSError as exc:
                    if require_persist:
                        raise
                    self._job["persistence_error"] = str(exc)[:1000]
                    self._local_dirty = True
                    if self._job.get("phase") in ACTIVE:
                        # Persistence cannot prevent cancellation or release an unresolved load.
                        self._cancel.set()
                        self._job.setdefault("cancel_reason", "Operation state could not be saved; cancellation requested.")
                        self._job["message"] = "Cannot save model operation state. Cancellation is requested; verify the outcome before retrying."
                    else:
                        self._job["message"] = self._job.get("message", "") + " The recovery record could not be saved."

    def preflight(self, key):
        reconcile_idle_inference(self.config, self.models)
        with model_access(self.config.state_dir):
            return self._preflight(key)

    def _preflight(self, key):
        resolved = self.models.resolve(key)
        target = resolved["target"]
        loaded = [instance for model in resolved['models'] if model.get('type') == 'llm'
                  for instance in self.models._instances(model)]
        if len(loaded) > 1:
            raise ModelError('Multiple models are loaded. Unload the extra models in LM Studio before loading or reusing one.')
        selected = loaded[0]['id'] if loaded else self.runtime.status()['model']
        previous = next((m for m in resolved["models"] if any(i["id"] == selected for i in self.models._instances(m))), None)
        result = {"id": str(uuid.uuid4()), "key": key, "target": target["key"],
                  "selected": selected, "created": time.time(), "estimate": None, "host": None,
                  "client_selected": self.runtime.status()['model'],
                  "settings": self.models.settings(target["key"]),
                  "warnings": [], "warning_codes": [], "previous_key": previous.get("key") if previous else None}
        def warn(code, text):
            result["warning_codes"].append(code)
            result["warnings"].append(text)
        # A verified existing target needs no new allocation or load operation.
        for instance in self.models._instances(target):
            try:
                verified = self.models.verify_instance(instance["id"], target["key"])
                if not verified["mismatches"]:
                    result["reuse"] = instance["id"]
                    break
            except (ModelError, AdapterError):
                pass
        if not result.get("reuse"):
            for model in resolved["models"]:
                if model.get("type") == "llm" and model not in resolved["members"]:
                    for instance in self.models._instances(model):
                        if instance["id"] != selected and instance["id"] != self._cleanup_identifier():
                            raise ModelError("Another model is loaded in LM Studio. Unload it there before starting this load.")
            try:
                load_config = self.models.load_config(target["key"], settings=result["settings"])
                result["estimate"] = self.models.adapter.call("estimate", key=target["key"],
                                                              **({"config": load_config} if load_config else {}))
            except AdapterSetupError:
                raise
            except Exception:
                warn("estimate_unknown", "Memory estimate is unavailable. Fit has not been established.")
            result["host"] = self.models.probe()
            host, estimate = result["host"], result["estimate"] or {}
            memory = estimate.get("memory") or {}
            if host.get("error"):
                warn("host_unknown", "Inference-host memory is unavailable. Automatic low-RAM cancellation cannot operate.")
            else:
                ram = host.get("available_ram", 0)
                if ram < memory.get("totalBytes", 0) + self.config.model_ram_reserve_mb * MIB:
                    warn("ram_risk", "Estimated total memory exceeds available host RAM minus the reserve. This is a conservative risk comparison, not a RAM prediction.")
                gpus = host.get("gpus") or []
                if not gpus:
                    warn("gpu_unknown", "Available GPU memory is unknown.")
                elif len(gpus) != 1:
                    warn("gpu_mapping_unknown", "The estimate cannot be assigned reliably across multiple GPUs.")
                elif memory.get("totalVramBytes", 0) + self.config.model_vram_reserve_mb * MIB > gpus[0]["available"]:
                    warn("vram_risk", "Estimated VRAM exceeds currently available GPU memory minus the reserve.")
            if result["estimate"]:
                if memory.get("confidence") != "high":
                    warn("low_confidence", "LM Studio reports low confidence in this estimate.")
                if not estimate.get("passesGuardrails"):
                    warn("guardrails", "LM Studio reports that its load guardrails are not satisfied.")
        with self._lock:
            self._assessments[result["id"]] = result
            self._assessments = dict(list(self._assessments.items())[-16:])
        return copy.deepcopy(result)

    def start(self, key, *, assessment_id=None, accept_warnings=False):
        reconcile_idle_inference(self.config, self.models)
        validate_model_key(key)
        if not isinstance(accept_warnings, bool):
            raise ValueError("accept_warnings must be a boolean")
        settings = self.models.settings(key)
        with self._lock:
            if self.busy:
                raise BusyError(self._busy_message())
            reviewed = self._assessments.get(assessment_id)
            if accept_warnings and (not reviewed or reviewed["key"] != key or
                                    reviewed["client_selected"] != self.runtime.status()["model"] or time.time() - reviewed["created"] > 120):
                raise ValueError("Refresh the memory assessment before accepting its warnings.")
            cleanup = self._cleanup_identifier()
            previous_key = self._job.get("previous_key") if self._job else None
            previous_job, previous_cancel = self._job, self._cancel
            access = model_access(self.config.state_dir, exclusive=True, recovery=True)
            access.__enter__()
            current = self._read_record()
            if current and current.get("phase") in ACTIVE:
                access.__exit__(None, None, None)
                raise BusyError("A model operation is active or unresolved. Reconcile it first.")
            # Recheck the current journal only after acquiring exclusive access.
            self._job = current
            cleanup = self._cleanup_identifier()
            previous_key = current.get("previous_key") if current else None
            self._cancel = threading.Event()
            self._job = {"id": str(uuid.uuid4()), "key": key, "phase": "preparing", "started": time.time(),
                         "endpoint": self.config.endpoint,
                         "settings": settings,
                         "previous_model": self.runtime.status()["model"], "previous_key": previous_key, "cleanup_identifier": cleanup,
                         "identifier": "qode-load-" + uuid.uuid4().hex, "cancel_requested": False,
                          "action": "load", "owner_pid": os.getpid(), "owner_client": self.owner,
                         "message": "Checking LM Studio settings and memory."}
            self._owned_job_id = self._job["id"]
            self._operation_access = access
            try:
                self._update(require_persist=True)
            except OSError:
                self._job, self._cancel = previous_job, previous_cancel
                self._operation_access = None
                self._owned_job_id = None
                access.__exit__(None, None, None)
                raise
            acknowledged = set(reviewed["warning_codes"]) if accept_warnings else set()
            self._thread = threading.Thread(target=self._run, args=(acknowledged,), daemon=True)
            try:
                self._thread.start()
            except Exception:
                self._update(phase="failed", message="The model worker could not be started.")
                self._operation_access = None
                access.__exit__(None, None, None)
                raise
            return self.snapshot()

    def cancel(self, identifier):
        with self._lock:
            self._refresh()
            if not self._job or self._job["id"] != identifier:
                raise ValueError("This model operation is no longer current.")
            if self._job["phase"] in ACTIVE | {"needs_confirmation"} and self._owned_job_id != identifier:
                raise BusyError(f"This operation belongs to {self._job.get('owner_client', 'another client')} (PID {self._job.get('owner_pid', 'unknown')}). Cancel it in that client.")
            if self._job["phase"] == "needs_confirmation":
                self._update(phase="cancelled", message="Model change cancelled before unloading anything.")
                return self.snapshot()
            if self._job["phase"] not in ACTIVE:
                return self.snapshot()
            if self._owned_job_id != identifier:
                raise BusyError("This model operation belongs to another process. Cancel it in the terminal or browser that started it.")
            self._cancel.set()
            self._update(cancel_requested=True, message="Cancellation requested; waiting for LM Studio.")
            return self.snapshot()

    def _cleanup_identifier(self):
        if not self._job:
            return None
        if self._job.get("phase") in {"failed", "cancelled", "needs_confirmation"}:
            return self._job.get("identifier") if self._job.get("load_started") else self._job.get("cleanup_identifier")
        return self._job.get("cleanup_identifier")

    def unload(self, identifier=None):
        """Unload exactly one selected or explicitly named instance."""
        reconcile_idle_inference(self.config, self.models)
        with self._lock:
            if self.busy:
                raise BusyError(self._busy_message())
            access = model_access(self.config.state_dir, exclusive=True, recovery=True)
            access.__enter__()
            try:
                current = self._read_record()
                if current and current.get("phase") in ACTIVE:
                    raise BusyError("A model operation is active or unresolved. Reconcile it first.")
                chosen = identifier or self.runtime.status()["model"]
                validate_model_key(chosen)
                catalog = self.models._catalog()
                candidates = [(m, i) for m in catalog if m.get("type") == "llm"
                              for i in self.models._instances(m) if i["id"] == chosen]
                if not candidates:
                    canonical = self.config.model_aliases.get(chosen, chosen)
                    candidates = [(m, i) for m in catalog if m.get("type") == "llm"
                                  and self.config.model_aliases.get(m["key"], m["key"]) == canonical
                                  for i in self.models._instances(m)]
                if len(candidates) != 1:
                    raise ModelError("Choose one loaded instance to unload." if candidates else "The selected model is not loaded. Nothing was unloaded.")
                target, instance = candidates[0]
                self._job = {"id": str(uuid.uuid4()), "phase": "unloading", "action": "unload",
                             "started": time.time(), "endpoint": self.config.endpoint, "owner_pid": os.getpid(), "owner_client": self.owner,
                             "key": target["key"], "target": target["key"], "identifier": instance["id"],
                             "cancel_requested": False, "message": "Unloading the selected instance."}
                self._cancel = threading.Event()
                self._owned_job_id = self._job["id"]
                self._operation_access = access
                self._update(require_persist=True)
                self._thread = threading.Thread(target=self._run_unload, daemon=True)
                self._thread.start()
                return self.snapshot()
            except BaseException:
                self._operation_access = None
                self._owned_job_id = None
                self._job = self._read_record()
                access.__exit__(None, None, None)
                raise

    def _run_unload(self):
        submitted = False
        try:
            self._check_cancel()
            submitted = True
            self.models.adapter.call("unload", identifier=self._job["identifier"])
            if self._owned_present():
                raise AdapterError("LM Studio still reports the selected instance as loaded.")
            clear_active_selection(self.config, self._job["identifier"])
            self._update(phase="succeeded", message="The selected instance is unloaded.")
        except InterruptedError as exc:
            self._update(phase="cancelled", message=str(exc))
        except Exception as exc:
            self._update(phase="unknown" if submitted else "failed", message=str(exc)[:1200])
        finally:
            self.models._state_cache = None
            with self._lock:
                access, self._operation_access = self._operation_access, None
                if access is not None:
                    access.__exit__(None, None, None)

    def _reconcile_unload(self, *, confirm_stopped=False):
        if self._job.get("endpoint") != self.config.endpoint:
            if not confirm_stopped:
                raise ModelError("This operation belongs to a different endpoint. Resolve it on that server before confirming stopped.")
            self._update(phase="cancelled", message="You confirmed the operation on its original server was stopped.")
        elif not self._owned_present():
            clear_active_selection(self.config, self._job["identifier"])
            self._update(phase="succeeded", message="The selected instance is confirmed unloaded.")
        elif confirm_stopped:
            self._update(phase="cancelled", message="You confirmed unloading stopped; the instance remains loaded.")
        else:
            self._update(message="The instance is still loaded. Check LM Studio before confirming unloading stopped.")
        return self.snapshot()

    def _check_cancel(self):
        if self._cancel.is_set():
            raise InterruptedError("Model change cancelled before loading.")

    def _assessment(self, key, acknowledged):
        assessment = self._preflight(key)
        self._update(assessment=assessment, target=assessment["target"],
                     previous_model=assessment['selected'] if assessment['previous_key'] else self._job['previous_model'],
                     previous_key=assessment["previous_key"] or self._job.get("previous_key"))
        if set(assessment["warning_codes"]) - acknowledged:
            raise ConfirmationRequired(assessment)
        self._check_cancel()
        return assessment

    def _apply(self, identifier, target, message):
        verified = self.models.verify_instance(identifier, target, settings=self._job.get("settings"))
        if self._cancel.is_set():
            return False
        if verified["mismatches"]:
            raise ModelError("Loaded, but settings differ from the native preset expected by Qode: " + ", ".join(verified["mismatches"]))
        model = next(m for m in self.models._catalog() if m["key"] == target)
        options = reasoning_options(model, legacy=True)
        current = self.runtime.status().get("reasoning_effort")
        effort = current if current in [o["value"] for o in options["options"]] else options["default"]
        with self._lock:
            # A cancellation accepted during provider verification must win before adoption.
            if self._cancel.is_set():
                return False
            save_active_selection(self.config, identifier, target, effort, settings=self._job.get("settings"))
            self.runtime.set_model(identifier, reasoning_effort=effort)
            self.models._state_cache = None
            self._update(phase="succeeded", message=message)
            return True

    def _run(self, acknowledged):
        mutated = False
        try:
            assessment = self._assessment(self._job["key"], acknowledged)
            if assessment.get("reuse"):
                if not self._apply(assessment["reuse"], assessment["target"], "Using the verified loaded model."):
                    raise InterruptedError("Model change cancelled; the existing instance was preserved.")
                return
            resolved = self.models.resolve(self._job["key"])
            unload = []
            for model in resolved["models"]:
                if model.get("type") != "llm":
                    continue
                for instance in self.models._instances(model):
                    if model in resolved["members"] or instance["id"] in {self._job["previous_model"], self._job.get("cleanup_identifier")}:
                        unload.append(instance["id"])
                    else:
                        raise ModelError("Loaded models changed since preflight. Refresh before retrying.")
            self._update(phase="unloading", message="Releasing the selected model.")
            for identifier in unload:
                self._check_cancel()
                mutated = True
                self.models.adapter.call("unload", identifier=identifier)
                clear_active_selection(self.config, identifier)
            self._check_cancel()
            if any(self.models._instances(m) for m in self.models._catalog() if m.get("type") == "llm"):
                raise ModelError("A language model is still loaded. No new load was started.")
            previous_key = self._job.get("previous_key")
            self._assessment(self._job["key"], acknowledged)
            # The second check is after unloading, when previous_key no longer appears.
            self._update(previous_key=previous_key)
            self._load()
        except ConfirmationRequired as exc:
            self._update(phase="needs_confirmation", assessment=exc.assessment,
                         message="Review the memory assessment before continuing.")
        except InterruptedError as exc:
            self._update(phase="cancelled", message=str(exc))
        except Exception as exc:
            # A transport failure after a mutation is not proof the server stopped.
            unknown = (mutated or self._job.get("load_started")) and isinstance(exc, AdapterError) and not isinstance(exc, AdapterSetupError)
            self._update(phase="unknown" if unknown else "failed", message=str(exc)[:1200])
        finally:
            self.models._state_cache = None
            with self._lock:
                access, self._operation_access = self._operation_access, None
                if access is not None:
                    access.__exit__(None, None, None)

    def _load(self):
        self._check_cancel()
        host = self.models.probe()
        if not host.get("error") and host.get("available_ram", 0) < self.config.model_critical_ram_mb * MIB:
            self._update(cancel_reason="Free host RAM crossed the configured critical threshold.")
            raise InterruptedError("Model load cancelled before allocation because host RAM is critically low.")
        self._update(phase="loading", load_started=True, message="Loading through LM Studio's native preset.")
        self._check_cancel()
        owner_id = self._job["id"]
        def progress(value):
            with self._lock:
                if self._job["id"] == owner_id:
                    self._update(progress=value, persist=False)
        load_config = self.models.load_config(self._job["target"], settings=self._job.get("settings"))
        rpc_id, result = self.models.adapter.begin("load", key=self._job["target"], identifier=self._job["identifier"], progress=progress,
                                                  **({"config": load_config} if load_config else {}))
        started, cancelled_at, next_probe = time.monotonic(), None, 0
        while True:
            now = time.monotonic()
            if now >= next_probe:
                host = self.models.probe()
                self._update(host=host, persist=False)
                if not host.get("error") and host.get("available_ram", 0) < self.config.model_critical_ram_mb * MIB:
                    self._cancel.set()
                    self._update(cancel_reason="Free host RAM crossed the configured critical threshold.")
                next_probe = now + 1
            if now - started >= self.config.model_load_timeout:
                self._cancel.set()
                self._update(cancel_reason="The model-load deadline expired.")
            if self._cancel.is_set() and cancelled_at is None:
                cancelled_at = now
                self._update(phase="cancelling", cancel_requested=True, message="Stopping this load and verifying LM Studio state.")
                try:
                    self.models.adapter.call("cancel", operation_id=rpc_id, timeout=3)
                except AdapterError:
                    pass
            if cancelled_at is not None and now - cancelled_at >= self.config.model_cancel_grace:
                self._update(phase="unknown", message="LM Studio has not confirmed load cleanup. Check it before retrying.")
                return
            try:
                value = result.get(timeout=0.1)
            except queue.Empty:
                continue
            # finish() owns protocol validation and removes the pending request.
            result.put(value)
            try:
                loaded = self.models.adapter.finish(rpc_id, result, 0.1)
            except AdapterError:
                self._update(phase="unknown", message="Model service connection ended without a verified outcome.")
                return
            if loaded.get("outcome") == "unknown":
                self._update(phase="unknown", message="Load cancellation lost its transport; check LM Studio.")
                return
            if loaded.get("outcome") == "failed":
                self._update(phase="failed", message=loaded.get("error", "LM Studio rejected the load."))
                return
            self._update(phase="verifying", message="Checking actual loaded settings.")
            if self._cancel.is_set() or loaded.get("outcome") == "cancelled":
                self._cleanup_cancelled()
                return
            self._update(owned_loaded=True)
            if not self._apply(self._job["identifier"], self._job["target"],
                               "Model loaded and verified. Continue the same conversation."):
                self._cleanup_cancelled()
            return

    def _owned_present(self):
        return any(i["id"] == self._job.get("identifier") for m in self.models._catalog() for i in self.models._instances(m))

    def _cleanup_cancelled(self):
        if self._owned_present():
            self.models.adapter.call("unload", identifier=self._job["identifier"])
        if self._owned_present():
            raise AdapterError("The cancelled operation's instance is still loaded")
        self._update(phase="cancelled", owned_loaded=False, host=self.models.probe(),
                     message="Load request ended; its instance is not loaded. Memory availability is shown separately.")

    def reconcile(self, identifier, *, confirm_stopped=False):
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise BusyError("The current operation is still running.")
            with model_access(self.config.state_dir, exclusive=True, recovery=True):
                current = self._read_record()
                if current is None or current["id"] != identifier:
                    raise ValueError("This model operation is no longer current.")
                if not self._local_dirty:
                    self._job = current
                if self._job.get("phase") in ACTIVE:
                    self._job["phase"] = "unknown"
                self._write_access = True
                try:
                    if self._job.get("corrupt"):
                        if not confirm_stopped:
                            raise ModelError("The recovery record is damaged. Resolve LM Studio state before confirming stopped.")
                        self._update(phase="cancelled", message="You confirmed the damaged operation was stopped.")
                        return self.snapshot()
                    if self._job.get("action") == "unload":
                        return self._reconcile_unload(confirm_stopped=confirm_stopped)
                    return self._reconcile(identifier, confirm_stopped=confirm_stopped)
                finally:
                    self._write_access = False

    def _reconcile(self, identifier, *, confirm_stopped=False):
        with self._lock:
            if not self._job or self._job["id"] != identifier:
                raise ValueError("This model operation is no longer current.")
            if self._thread and self._thread.is_alive():
                raise BusyError("The current operation is still running.")
            if self._job.get("phase") != "unknown":
                return self.snapshot()
            if self._job.get("endpoint", self.config.endpoint) != self.config.endpoint:
                if confirm_stopped:
                    self._update(phase="cancelled", message="You confirmed the operation on its original server was stopped.")
                    return self.snapshot()
                raise ModelError("This operation belongs to a different endpoint. Resolve it on that server before confirming stopped.")
        if self._owned_present():
            if self._job.get("cancel_requested"):
                self._cleanup_cancelled()
            else:
                if not self._apply(self._job["identifier"], self._job["target"],
                                   "The completed load was found and verified."):
                    self._cleanup_cancelled()
        elif confirm_stopped:
            self._update(phase="cancelled", message="You confirmed the load was stopped in LM Studio; its instance is absent.")
        else:
            self._update(message="No completed instance is visible. Resolve the pending load in LM Studio, then confirm stopped.")
        return self.snapshot()

    def close(self):
        if self._thread and self._thread.is_alive():
            self.cancel(self._job["id"])
            self._thread.join(self.config.model_cancel_grace + 2)
            if self._thread.is_alive():
                self._update(phase="unknown", message="Qode exited before the model operation was verified.")
        self.models.adapter.close()
