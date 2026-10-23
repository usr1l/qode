# Local LLM Harness

A local Python application for running a personal assistant around an interchangeable language model. The initial commit captures the working offline Qwen browser chat. File tools and a terminal agent interface are the next development steps.

This repository cuerrently stays local. Commits record progress; a GitHub remote and push will be added only when explicitly requested.

## Current implementation

- `flight_chat.py` serves the browser interface at `http://127.0.0.1:8765` and sends requests to LM Studio at `http://127.0.0.1:1234/api/v1/chat`.
- `start-flight.sh` starts the LM Studio daemon, loads the model if the `qwen` alias is absent, starts the local API, and launches the browser helper if it is not already running.
- `Start Local Harness.cmd` starts the repository's launcher from Windows.

The application supports text conversations, image selection, pasted screenshots, a picker for the existing Windows screenshots folder, editable instructions, and JSON chat export. It uses Python's standard library and local browser assets. No package installation is required for the existing helper.

The current setup uses `unsloth/Qwen3.5-9B-GGUF`, the Q4_K_M model and its vision projector, through the loaded alias `qwen`. The launcher defaults to CPU execution and 65,536 context tokens. An already-loaded `qwen` instance is preserved, including its current context setting.

The browser sends the latest six messages and only the newest attached image. Replies are limited to 1,024 tokens and reasoning is disabled. Chat history exists only in browser memory until exported. Export it before reloading or closing the page.

## Run in Ubuntu WSL2

Requirements: Python 3.10 or later, the installed LM Studio `lms` CLI and runtime, and the downloaded Qwen model and vision projector.

```bash
cd /home/tkny/projects/local-llm-harness
./start-flight.sh
```

Open `http://127.0.0.1:8765` in a Windows browser. Keep the launcher running while using the interface. Ctrl+C in its terminal stops the browser helper; LM Studio may remain running separately.

The working flight kit also exists in `C:\Users\zheng\Downloads\Local-LLM-Flight-Kit`. This initial repository was copied from that kit. An existing helper on port 8765 is reused by the launcher. After changing this repository's code, stop that helper and start this launcher to serve the updated code. Export any browser conversation before refreshing it.

The current prototype has machine-specific paths: the launcher uses `/home/tkny/.lmstudio/bin`, and the screenshot picker uses `/mnt/c/Users/zheng/OneDrive/Pictures/Screenshots 1`. The model alias and interface labels are also currently fixed to Qwen. Moving these settings into configuration is planned.

## Verify changes

```bash
python3 -m py_compile flight_chat.py
bash -n start-flight.sh
git diff --check
```

For UI changes, inspect the running page and exercise the changed controls. For model integration changes, send an actual request and distinguish measured results from resource estimates.

## Next development steps

The selected target keeps this repository and the harness in Ubuntu WSL while native Windows LM Studio runs the model and GPU inference. The current launcher above still starts the legacy Linux CPU setup. Controls-first work remains next; B1 then replaces that startup behavior and configures the WSL-to-Windows connection. This requires a verified host endpoint under the current WSL NAT networking mode, not an assumed Windows service at WSL loopback. See [the runtime boundary](docs/FILE_ACCESS_PLAN.md#selected-runtime-boundary).

Start with terminal controls, configuration, and permissions. Then build the model adapter and bounded read-only file tools in parallel, integrate the conversational tool loop, and evaluate it before adding durable sessions, model switching, and browser reuse. The selected read scope includes mounted locations the OS account can read; a selected search folder does not silently become a project-only access restriction.

Use [the current agent handoff](docs/HANDOFF.md) for project status and assignments, [the roadmap](docs/ROADMAP.md) for independent work packages and dependencies, and [the file-access specification](docs/FILE_ACCESS_PLAN.md) for detailed behavior. Agents update task handoff notes with relevant checkpoint commits.

The first three implementation assignments and their shared controls contract are in [agent-plans/phase-a/](agent-plans/phase-a/PLAN.md). Each agent uses its assigned isolated worktree and stops for the later combined audit.

General filesystem access, file editing, command execution, PDF extraction, durable conversation storage, and fine-tuning are not implemented in this baseline.

## Local Git workflow

```bash
git status
git log --oneline
```

Commit small, completed changes after relevant verification. The ignore rules exclude downloaded model weights, credentials, personal-data directories, chat exports, and generated outputs. Inspect staged changes before committing. No remote is configured.
