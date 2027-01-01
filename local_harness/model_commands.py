"""Foreground model-management commands; no agent runtime is started."""

import json
import sys
import time

from .coordination import model_access, needs_recovery
from .errors import HarnessError
from .inference_state import reconcile_inference, reconcile_idle_inference
from .model_operations import ACTIVE, ModelOperations
from .model_display import inventory_lines
from .model_progress import ModelProgressPrinter, loading_fraction
from .model_selection import ModelSelection, read_active_selection
from .models import ModelManager, ModelError
from .state import prepare_state_directory
from .terminal_text import terminal_text


def _load_target(config, manager, target):
    if target:
        return target
    default = getattr(config, "default_model_key", "")
    if default:
        return default
    # Older configurations saved an instance alias rather than a download key.
    rows = manager._catalog()
    selected = next((m for m in rows if m.get("type") == "llm" and
                     (m.get("key") == config.model or any(i["id"] == config.model for i in manager._instances(m)))), None)
    if selected:
        return selected["key"]
    raise ModelError("No default downloaded model is configured. Run qode setup or specify a model key from qode models.")


def _report(job):
    if not job:
        return
    progress = loading_fraction(job)
    suffix = f" ({int(progress * 100)}%)" if progress is not None else ""
    print(terminal_text(f"{job['phase']}{suffix}: {job.get('message', '')}"), flush=True)


def operation_updates(operations):
    """Bounded polling and settlement shared by CLI and interactive model loading."""
    previous, reported = None, 0.0
    while True:
        job = operations.snapshot()
        if not job:
            raise ModelError("The model operation disappeared before its result could be verified.")
        now = time.monotonic()
        if job["phase"] != previous or now - reported >= .25:
            yield job
            previous, reported = job["phase"], now
        if job["phase"] not in ACTIVE - {"unknown"}:
            if operations._thread:
                operations._thread.join(timeout=1)
            return
        time.sleep(0.1)


def _wait_for_operation(operations):
    display = ModelProgressPrinter()
    try:
        for job in operation_updates(operations):
            display.update(job)
    finally:
        display.close()
    _report(job)
    if job['phase'] == 'needs_confirmation':
        for warning in (job.get('assessment') or {}).get('warnings', []):
            print(warning)
        print('Review these warnings, then rerun with --accept-warnings if you want to proceed.')
    return 0 if job['phase'] == 'succeeded' else 2 if job['phase'] in {'unknown', 'needs_confirmation'} else 1


def run_model_command(config, action, target=None, accept_warnings=False, *, confirm_stopped=False,
                      details=False, inventory_output=None):
    """Run models/status/load/unload/recover and return a shell exit status."""
    manager, operations = None, None
    try:
        if action not in {"models", "status", "load", "unload", "recover"}:
            raise ValueError("Unknown model command")
        if not isinstance(accept_warnings, bool) or not isinstance(confirm_stopped, bool):
            raise ValueError("Confirmation options must be booleans")
        manager = ModelManager(config)
        reconcile_idle_inference(config, manager)
        selection = ModelSelection(config)
        if action == "models":
            inventory = manager.inventory(selection.status()["model"])
            lines = list(inventory_lines(inventory))
            if inventory_output is not None:
                inventory_output('\n'.join(text for text, detail in lines if not detail), detail=False)
                technical = '\n'.join(text for text, detail in lines if detail)
                if technical:
                    inventory_output('Model identifiers and load settings\n' + technical, detail=True)
            else:
                for text, detail in lines:
                    if not details and detail:
                        continue
                    print(terminal_text(text))
            if inventory_output is None and inventory['models'] and not details:
                print('\nExact keys and load settings: qode models --details')
            return 0
        if action == "status":
            print(json.dumps({"endpoint": config.endpoint, "default_model_key": getattr(config, "default_model_key", ""),
                              "active_selection": read_active_selection(config),
                              "model_state": manager.state(selection.status()["model"], refresh=True)}, indent=2))
            return 0
        prepare_state_directory(config.state_dir)
        operations = ModelOperations(manager, selection, owner="cli")
        if action == "recover":
            with model_access(config.state_dir, exclusive=True, recovery=True, inference_recovery=True):
                pending = reconcile_inference(config.state_dir, confirm_stopped=confirm_stopped)
            if pending:
                print(json.dumps(pending, indent=2))
                print("Inference cleanup remains unverified. Check LM Studio, then use qode model recover --confirm-stopped.")
                return 2
            job = operations.snapshot()
            if not job:
                print("No unresolved model operation remains.")
                return 0
            job = operations.reconcile(job["id"], confirm_stopped=confirm_stopped)
            _report(job)
            return 2 if needs_recovery(job) else 0
        if action == "unload":
            operations.unload(target)
        else:
            key = _load_target(config, manager, target)
            assessment = operations.preflight(key) if accept_warnings else None
            operations.start(key, assessment_id=assessment["id"] if assessment else None,
                             accept_warnings=accept_warnings)
        return _wait_for_operation(operations)
    except KeyboardInterrupt:
        print("\nCancellation requested; checking model operation cleanup.", flush=True)
        if operations and operations._thread and operations._thread.is_alive():
            operations.cancel(operations.snapshot()["id"])
            operations._thread.join(timeout=config.model_cancel_grace + 2)
            _report(operations.snapshot())
        return 130
    except (HarnessError, OSError, ValueError) as exc:
        print(terminal_text(f"qode: {exc}"), file=sys.stderr)
        return 1
    finally:
        if operations is not None:
            operations.close()
        elif manager is not None:
            manager.adapter.close()
