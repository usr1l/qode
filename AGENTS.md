# Project instructions

## Git workflow

Keep this repository local until the user explicitly authorizes a remote and push. Do not create a GitHub repository, add a remote, or push automatically.

Commit coherent, verified changes as work progresses. Preserve unrelated working changes. Use the existing Git identity unless the user requests a change. Keep model weights, secrets, personal files, chat exports, and generated artifacts out of commits.

## Current implementation

Read the existing code before proposing abstractions. `flight_chat.py` is a Python standard-library HTTP server with embedded HTML, CSS, and JavaScript. It connects to the LM Studio API on localhost. `start-flight.sh` loads Qwen when needed and starts the services.

The current app handles chat and selected images. General file tools and an agent tool loop are not implemented. Keep documentation clear about implemented behavior and planned work.

The current model is Qwen3.5-9B Q4_K_M, loaded on CPU with a default context of 65,536 tokens. Keep the services bound to loopback. Existing model aliases and locally running instances must be checked before restarting or unloading anything.

## Development

Teach changes in straightforward language. Keep model connections separate from reusable tools when those tools are introduced. File access and execution permissions must be enforced by code and configurable by the user.

Use the Python standard library where it is sufficient. Do not introduce dependencies or refactors without a concrete need. Preserve existing DOM IDs and interaction behavior during UI changes.

Verify changes appropriately. Python syntax can be checked with `python3 -m py_compile flight_chat.py`; launcher syntax with `bash -n start-flight.sh`. Visually inspect browser changes and exercise the affected interaction. Do not claim live functionality based only on syntax checks. Add meaningful tests when introducing file tools and permission enforcement.
