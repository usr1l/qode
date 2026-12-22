"""One explicit model operation, with durable identity and truthful recovery."""

import copy
import json
import os
from pathlib import Path
import queue
import threading
import time
import uuid

from .models import SWITCH_CHANGED, ModelError, reasoning_options, switch_identity, validate_model_key
from .model_transport import AdapterError, AdapterSetupError
from .errors import BusyError
from .coordination import ACTIVE_MODEL_PHASES, model_access, pending_adoption, read_operation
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
        try:
            return read_operation(self._record)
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
        with model_access(self.config.state_dir, for_switch=True):
            try:
                return self._preflight(key)
            except AdapterError as exc:
                raise ModelError(f"Cannot verify model settings. {exc}") from exc

    def _preflight(self, key):
        resolved = self.models.resolve(key)
        target = resolved["target"]
        loaded = self.models.switch_instance(resolved["models"])
        selected = loaded["identifier"] if loaded else self.runtime.status()["model"]
        result = {"id": str(uuid.uuid4()), "key": key, "target": target["key"],
                  "selected": selected, "created": time.time(), "estimate": None, "host": None,
                  "client_selected": self.runtime.status()['model'],
                  "settings": self.models.settings(target["key"]),
                  "warnings": [], "warning_codes": [], "loaded_instance": loaded,
                  "previous_key": loaded["modelKey"] if loaded else None}
        def warn(code, text):
            result["warning_codes"].append(code)
            result["warnings"].append(text)
        # A verified existing target needs no new allocation or load operation.
        if loaded and loaded["modelKey"] == target["key"]:
            verified = self.models.verify_instance(selected, target["key"], expected=loaded)
            if not verified["mismatches"]:
                result["reuse"] = selected
        if not result.get("reuse"):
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

    def _replacement_record(self):
        """Check the latest journal under exclusive access before replacing it."""
        current = self._read_record()
        if current and current["phase"] in ACTIVE:
            raise BusyError("A model operation is active or unresolved. Reconcile it first.")
        if pending_adoption(current) and current.get("endpoint") != self.config.endpoint:
            raise BusyError("The unverified load belongs to a different endpoint. Recover it on that server first.")
        return current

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
            if (accept_warnings or assessment_id is not None) and (
                    not reviewed or reviewed["key"] != key or reviewed["client_selected"] != self.runtime.status()["model"]
                    or time.time() - reviewed["created"] > 120):
                raise ValueError("Refresh the model assessment before proceeding.")
            previous_job, previous_cancel = self._job, self._cancel
            access = model_access(self.config.state_dir, exclusive=True, recovery=True)
            access.__enter__()
            try:
                current = self._replacement_record()
            except BaseException:
                access.__exit__(None, None, None)
                raise
            previous_key = current.get("previous_key") if current else None
            self._cancel = threading.Event()
            self._job = {"id": str(uuid.uuid4()), "key": key, "phase": "preparing", "started": time.time(),
                         "endpoint": self.config.endpoint,
                         "settings": settings, "owned_instance": pending_adoption(current),
                         "previous_model": self.runtime.status()["model"], "previous_key": previous_key,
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
            self._thread = threading.Thread(target=self._run, args=(acknowledged, reviewed), daemon=True)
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

    def unload(self, identifier=None):
        """Unload exactly one selected or explicitly named instance."""
        reconcile_idle_inference(self.config, self.models)
        with self._lock:
            if self.busy:
                raise BusyError(self._busy_message())
            access = model_access(self.config.state_dir, exclusive=True, recovery=True)
            access.__enter__()
            try:
                pending = pending_adoption(self._replacement_record())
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
                if pending:
                    try:
                        if instance["id"] != pending["identifier"] or self.models.switch_instance(catalog) != pending:
                            raise ModelError(SWITCH_CHANGED)
                    except AdapterError as exc:
                        raise ModelError(f"Cannot verify the unadopted model. {exc}") from exc
                self._job = {"id": str(uuid.uuid4()), "phase": "unloading", "action": "unload",
                             "owned_instance": pending,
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
            pending = pending_adoption(self._job)
            if pending:
                self._unload_reviewed(pending)
                self._confirm_empty()
            else:
                self.models.adapter.call("unload", identifier=self._job["identifier"])
                if self._owned_present():
                    raise AdapterError("LM Studio still reports the selected instance as loaded.")
                clear_active_selection(self.config, self._job["identifier"])
            self._update(phase="succeeded", owned_instance=None, message="The selected instance is unloaded.")
        except Exception as exc:
            phase = "unknown" if submitted else "cancelled" if isinstance(exc, InterruptedError) else "failed"
            self._update(phase=phase, message=str(exc)[:1200])
        finally:
            self.models._state_cache = None
            with self._lock:
                access, self._operation_access = self._operation_access, None
                if access is not None:
                    access.__exit__(None, None, None)

    def _reconcile_unload(self, pending, confirm_stopped):
        if pending:
            current = self.models.switch_instance(self.models._catalog())
            if current and current != pending:
                self._reconcile_replacement(current, pending, confirm_stopped)
                return
            present = bool(current)
        else:
            present = self._owned_present()
        if not present:
            clear_active_selection(self.config, self._job["identifier"])
            self._update(phase="succeeded", owned_instance=None, message="The selected instance is confirmed unloaded.")
        elif confirm_stopped:
            self._update(phase="cancelled", message="You confirmed unloading stopped; the instance remains loaded.")
        else:
            self._update(message="The instance is still loaded. Check LM Studio before confirming unloading stopped.")

    def _check_cancel(self):
        if self._cancel.is_set():
            raise InterruptedError("Model change cancelled before loading.")

    def _assessment(self, key, acknowledged, reviewed):
        assessment = self._preflight(key)
        if reviewed is not None and any(assessment.get(field) != reviewed.get(field)
                                        for field in ("target", "loaded_instance", "reuse")):
            raise ModelError(SWITCH_CHANGED)
        pending = pending_adoption(self._job)
        if pending and assessment["loaded_instance"] not in (None, pending):
            raise ModelError(SWITCH_CHANGED)
        self._update(assessment=assessment, target=assessment["target"],
                     owned_instance=pending if assessment["loaded_instance"] else None,
                     previous_model=assessment['selected'] if assessment['previous_key'] else self._job['previous_model'],
                     previous_key=assessment["previous_key"] or self._job.get("previous_key"))
        if set(assessment["warning_codes"]) - acknowledged:
            raise ConfirmationRequired(assessment)
        self._check_cancel()
        return assessment

    def _apply(self, identifier, target, message, *, expected=None):
        verified = self.models.verify_instance(identifier, target, settings=self._job.get("settings"), expected=expected)
        if self._cancel.is_set():
            return False
        if verified["mismatches"]:
            raise ModelError("Loaded, but settings differ from the native preset expected by Qode: " + ", ".join(verified["mismatches"]))
        catalog = self.models._catalog()
        identity = self.models.switch_instance(catalog)
        if (not identity or identity["modelKey"] != target or identity["identifier"] != identifier
                or (expected is not None and identity != expected)):
            raise ModelError(SWITCH_CHANGED)
        model = next(m for m in catalog if m["key"] == target)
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

    def _check_switch(self, expected):
        resolved = self.models.resolve(self._job["key"])
        if resolved["target"]["key"] != self._job["target"] or self.models.switch_instance(resolved["models"]) != expected:
            raise ModelError(SWITCH_CHANGED)
        self._check_cancel()

    def _unload_reviewed(self, expected):
        identifier = expected["identifier"]
        result = self.models.adapter.call("unload", identifier=identifier, expected_instance=expected)
        if isinstance(result, dict) and result.get("outcome") == "inventory_changed":
            raise ModelError(SWITCH_CHANGED)
        if not isinstance(result, dict) or result.get("unloaded") != identifier:
            raise AdapterError("The model service did not confirm the reviewed unload.")
        clear_active_selection(self.config, identifier)

    def _confirm_empty(self):
        if self.models.switch_instance(self.models._catalog()) is not None:
            raise AdapterError("LM Studio still reports a loaded instance.")

    def _run(self, acknowledged, reviewed):
        mutated = False
        try:
            assessment = self._assessment(self._job["key"], acknowledged, reviewed)
            loaded = assessment["loaded_instance"]
            if assessment.get("reuse"):
                if not self._apply(assessment["reuse"], assessment["target"], "Using the verified loaded model.", expected=loaded):
                    raise InterruptedError("Model change cancelled; the existing instance was preserved.")
                return
            if loaded:
                self._update(phase="unloading", message="Releasing the selected model.")
                self._check_switch(loaded)
                mutated = True
                self._unload_reviewed(loaded)
                self._check_cancel()
                # Recalculate fit after releasing memory, without authorizing a new occupant.
                self._assessment(self._job["key"], acknowledged, {"target": assessment["target"], "loaded_instance": None})
            self._load()
        except ConfirmationRequired as exc:
            self._update(phase="needs_confirmation", assessment=exc.assessment,
                         message="Review the memory assessment before continuing.")
        except Exception as exc:
            with self._lock:
                submitted = self._job.get("load_started")
                cancelled = self._cancel.is_set() or self._job.get("cancel_requested")
                if submitted:
                    # Only a completed load with a saved identity can be treated
                    # as a failed verification. All cleanup failures are uncertain.
                    verified_failure = pending_adoption(self._job) and isinstance(exc, ModelError) and not cancelled
                    phase = "failed" if verified_failure else "unknown"
                elif isinstance(exc, InterruptedError):
                    phase = "cancelled"
                elif mutated and isinstance(exc, AdapterError) and not isinstance(exc, AdapterSetupError):
                    phase = "unknown"
                else:
                    phase = "failed"
                message = str(exc)[:1200]
                if submitted:
                    message += " Inference is blocked. Run qode model recover."
                self._update(phase=phase, cancel_requested=cancelled, message=message)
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
        load_config = self.models.load_config(self._job["target"], settings=self._job.get("settings"))
        self._check_switch(None)
        self._update(phase="loading", load_started=True, message="Loading through LM Studio's native preset.")
        if self._cancel.is_set():
            self._update(phase="cancelled", load_started=False, message="Model change cancelled before loading.")
            return
        owner_id = self._job["id"]
        def progress(value):
            with self._lock:
                if self._job["id"] == owner_id:
                    self._update(progress=value, persist=False)
        rpc_id, result = self.models.adapter.begin("load", key=self._job["target"], identifier=self._job["identifier"],
                                                  progress=progress, expected_instance=None,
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
            if loaded.get("outcome") == "inventory_changed":
                self._update(phase="failed", load_started=False, message=SWITCH_CHANGED)
                return
            if loaded.get("outcome") == "cancelled" and loaded.get("submitted") is False:
                self._update(phase="cancelled", load_started=False, message="Model change cancelled before loading.")
                return
            outcome = loaded.get("outcome")
            if outcome == "failed":
                self._update(phase="failed", load_started=False, message=loaded.get("error", "LM Studio rejected the load."))
                return
            if outcome not in {"loaded", "cancelled", "unknown"}:
                raise AdapterError("Unrecognized load response.")
            if outcome == "cancelled":
                self._cancel.set()
            owned = None
            if outcome == "loaded" or loaded.get("info") is not None:
                owned = switch_identity(loaded.get("info"))
                if owned["identifier"] != self._job["identifier"] or owned["modelKey"] != self._job["target"]:
                    raise ModelError(SWITCH_CHANGED)
            with self._lock:
                self._update(phase="verifying", owned_loaded=bool(owned), owned_instance=owned,
                             cancel_requested=self._cancel.is_set(), message="Checking actual loaded settings.")
            if outcome == "unknown":
                self._update(phase="unknown", message="The model service could not verify the load. Run qode model recover.")
                return
            if self._cancel.is_set() or not self._apply(
                    self._job["identifier"], self._job["target"],
                    "Model loaded and verified. Continue the same conversation.", expected=owned):
                self._cleanup_cancelled()
            return

    def _owned_present(self):
        return any(i["id"] == self._job.get("identifier") for m in self.models._catalog() for i in self.models._instances(m))

    def _cleanup_cancelled(self):
        self._update(cancel_requested=True, phase="cancelling", message="Verifying the cancelled load.")
        current = self.models.switch_instance(self.models._catalog())
        if current:
            if current != pending_adoption(self._job) or not self._matches_load(current):
                raise ModelError("Cannot confirm ownership of the loaded instance. Check LM Studio.")
            # A lost reply must never turn recovery into a second unload request.
            self._update(cleanup_started=True, require_persist=True, message="Removing the cancelled instance.")
            self._unload_reviewed(current)
            self._confirm_empty()
        self._update(phase="cancelled", owned_loaded=False, owned_instance=None, host=self.models.probe(),
                     message="The cancelled instance is absent. Memory availability is shown separately.")

    def _matches_load(self, instance):
        return instance["identifier"] == self._job.get("identifier") and instance["modelKey"] == self._job.get("target")

    def reconcile(self, identifier, *, confirm_stopped=False):
        with self._lock:
            if self._thread and self._thread.is_alive():
                raise BusyError("The current operation is still running.")
            with model_access(self.config.state_dir, exclusive=True, recovery=True):
                current = self._read_record()
                if current is None or current["id"] != identifier:
                    raise ValueError("This model operation is no longer current.")
                if not self._local_dirty or self._job["id"] != identifier:
                    self._job = current
                    self._local_dirty = False
                # Cancellation belongs to the journal entry, never a previous
                # worker that happens to share this ModelOperations object.
                self._cancel = threading.Event()
                if self._job.get("phase") in ACTIVE:
                    self._job["phase"] = "unknown"
                self._write_access = True
                try:
                    if self._job.get("corrupt"):
                        if not confirm_stopped:
                            raise ModelError("The recovery record is damaged. Resolve LM Studio state before confirming stopped.")
                        self._update(phase="cancelled", message="You confirmed the damaged operation was stopped.")
                        return self.snapshot()
                    pending = pending_adoption(self._job)
                    if self._job.get("phase") != "unknown" and not pending:
                        return self.snapshot()
                    if self._job.get("endpoint", self.config.endpoint) != self.config.endpoint:
                        if pending or self._job.get("load_started") or not confirm_stopped:
                            raise ModelError("This operation belongs to a different endpoint. Resolve it on that server before confirming stopped.")
                        self._update(phase="cancelled", message="You confirmed the operation on its original server was stopped.")
                        return self.snapshot()
                    try:
                        if self._job.get("action") == "unload":
                            self._reconcile_unload(pending, confirm_stopped)
                        else:
                            self._reconcile_load(pending, confirm_stopped)
                    except (ModelError, AdapterError, OSError, ValueError) as exc:
                        phase = "unknown" if self._job["phase"] in ACTIVE else "failed"
                        advice = ("Check LM Studio and run qode model recover." if phase == "unknown"
                                  else "Use qode load MODEL or qode unload INSTANCE.")
                        self._update(phase=phase, message=f"{str(exc)[:1200]} Inference is blocked. {advice}")
                    return self.snapshot()
                finally:
                    self._write_access = False

    def _reconcile_replacement(self, current, pending, confirm_stopped):
        absent = (current["instanceReference"] != pending["instanceReference"] if pending
                  else current["identifier"] != self._job.get("identifier"))
        if confirm_stopped and absent:
            self._update(phase="cancelled", owned_loaded=False, owned_instance=None,
                         message="The original instance is absent. The replacement was preserved.")
        else:
            self._update(message="Cannot verify the original instance. Check LM Studio and resolve the load before confirming stopped.")

    def _reconcile_load(self, pending, confirm_stopped):
        current = self.models.switch_instance(self.models._catalog())
        if current is None:
            if pending or confirm_stopped:
                self._update(phase="cancelled", owned_loaded=False, owned_instance=None,
                             message="The operation ended and its instance is absent.")
            else:
                self._update(message="No completed instance is visible. Resolve the pending load in LM Studio, then confirm stopped.")
            return
        if current != pending:
            self._reconcile_replacement(current, pending, confirm_stopped)
            return
        if not self._matches_load(current):
            # A replacement attempt can finish before removing the earlier load.
            self._update(phase="failed", message="The earlier load is still unverified. Use qode load MODEL or qode unload INSTANCE.")
            return
        if self._job.get("cancel_requested"):
            if not self._job.get("cleanup_started"):
                self._cleanup_cancelled()
            elif confirm_stopped:
                self._update(phase="failed", message="Cleanup stopped with the instance still loaded. Use qode unload INSTANCE.")
            else:
                self._update(message="The cancelled instance is still loaded. Check LM Studio before confirming cleanup stopped.")
            return
        try:
            self._apply(current["identifier"], current["modelKey"], "The completed load was found and verified.", expected=pending)
        except ModelError:
            # An exact, completed load may now be explicitly replaced or unloaded.
            self._job["phase"] = "failed"
            raise

    def close(self):
        if self._thread and self._thread.is_alive():
            self.cancel(self._job["id"])
            self._thread.join(self.config.model_cancel_grace + 2)
            if self._thread.is_alive():
                self._update(phase="unknown", message="Qode exited before the model operation was verified.")
        self.models.adapter.close()
