"""Explicit live checks through the selected harness and normal model coordinator."""

from contextlib import closing
from pathlib import Path
import sys
import subprocess
import tempfile

from .harness_evidence import identity, save_evidence
from .harness_probe import HarnessProbe
from .model_observation import observe_requests
from .model_selection import selected_config
from .terminal_text import terminal_text


def verify_harness(config, name=None, *, tools=False):
    from .harnesses import available_harnesses, launch_selected

    name = name or config.terminal_harness
    if tools and name == "qode":
        raise ValueError("Built-in Qode has no agent tools. Run verification without --tools.")
    row = next((item for item in available_harnesses(config) if item["name"] == name), None)
    if row is None or row["availability"] not in {"built-in", "installed"}:
        raise ValueError("Harness is not installed/configured. Run qode setup to configure " + name)
    if name != "qode" and (not sys.stdin.isatty() or not sys.stdout.isatty()):
        raise ValueError("Verify external harnesses in an interactive terminal.")
    config = selected_config(config)
    stamp = identity(config, row)
    print(terminal_text("Verifying " + row["label"] + " with " + config.model + ". The model must already be loaded."))
    print("This sends a test prompt. External harnesses keep their normal tools and approvals.")
    if name != "qode":
        print("Let the reply finish, then exit the harness normally to record the result.")
    exit_code, error = 0, None
    with tempfile.TemporaryDirectory(prefix="qode-harness-probe-") as directory:
        probe = HarnessProbe(Path(directory) / "read-probe.txt" if tools else None)
        try:
            if name == "qode":
                from .basic_chat import BasicChat
                with closing(BasicChat(config)) as chat:
                    result = chat.turn(probe.prompt, emit=lambda text: print(text, end="", flush=True))
                    probe.sdk_result(result)
                    print()
            else:
                with observe_requests(probe):
                    exit_code = launch_selected(config, harness=name, prompt=probe.prompt)
        except KeyboardInterrupt:
            exit_code, error = 130, "interrupted"
        except SystemExit as exc:
            exit_code, error = exc.code if isinstance(exc.code, int) and exc.code else 1, "terminated"
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
            # Retain the failure category, never prompts, tool output, or credentials.
            exit_code, error = 1, type(exc).__name__
        record = {**probe.results(exit_code), "identity": stamp, "exit_code": exit_code, "error": error}
        save_evidence(config, record)
    print("Live probe " + record["status"] + ": " + ", ".join(key + "=" + value for key, value in record["capabilities"].items()))
    if record["requests"] == 0:
        print("No matching completed model exchange was observed through Qode. Check the launch profile and adapter.")
    if error:
        print("Verification stopped in " + name + ": " + error + ". Check qode doctor and the harness output.")
    if record["unresolved"]:
        print("Provider outcome is unresolved. Check LM Studio before qode model recover.")
    print("This result covers this version/model/profile and the listed probes, not general compatibility.")
    return 0 if record["status"] == "passed" else exit_code or 1
