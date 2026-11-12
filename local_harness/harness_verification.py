"""Explicit live checks through the selected harness and normal model coordinator."""

from pathlib import Path
import subprocess
import tempfile

import json
from .state import atomic_write, prepare_state_directory
from .harness_probe import HarnessProbe
from .model_observation import observe_requests
from .model_selection import selected_config


def verify_harness(config, name=None, *, tools=False):
    from .harnesses import executable_version
    from .deepseek_launch import launch
    if name not in (None, "deepseek"):
        raise ValueError("Only DeepSeek Harness is supported")
    config = selected_config(config)
    executable, version = executable_version(config.executable)
    stamp = {"executable": executable, "version": version, "model": config.model,
             "endpoint": config.endpoint, "context_tokens": config.context_tokens, "max_output_tokens": config.max_output_tokens,
             "temperature": config.temperature}
    print("Verifying DeepSeek through Qode's local relay with an explicit test prompt.", flush=True)
    exit_code, error = 0, None
    with tempfile.TemporaryDirectory(prefix="qode-harness-probe-") as directory:
        probe = HarnessProbe(Path(directory) / "read-probe.txt" if tools else None)
        try:
            with observe_requests(probe):
                exit_code = launch(config, web=False, prompt=probe.prompt)
        except KeyboardInterrupt:
            exit_code, error = 130, "interrupted"
        except SystemExit as exc:
            exit_code, error = exc.code if isinstance(exc.code, int) and exc.code else 1, "terminated"
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            # Retain the failure category, never prompts, tool output, or credentials.
            exit_code, error = 1, type(exc).__name__
        record = {**probe.results(exit_code), "identity": stamp, "exit_code": exit_code, "error": error}
        atomic_write(prepare_state_directory(config.state_dir) / "deepseek-verification.json", json.dumps(record, indent=2))
    print("Live probe " + record["status"] + ": " + ", ".join(key + "=" + value for key, value in record["capabilities"].items()))
    if record["requests"] == 0:
        print("No matching completed model exchange was observed through Qode. Check the launch profile and adapter.")
    if error:
        print("Verification stopped in DeepSeek" + ": " + error + ". Check qode doctor and the harness output.")
    if record["unresolved"]:
        print("Provider outcome is unresolved. Check LM Studio before qode model recover.")
    print("This result covers this version/model/profile and the listed probes, not general compatibility.")
    return 0 if record["status"] == "passed" else exit_code or 1
