# Setup and terminal harness implementation

The requested terminal default is built-in Qode. The browser continues to use
upstream Codex, with capability checks instead of an exact release pin. Existing native history and cached branded builds
are retained. Built-in history has its own SQLite store.

Implementation order:

1. Separate validated shared settings, model selection, and coordinated model
   operations from the optional Codex integration. Refresh the journal under
   exclusive access and scope cancellation to its owner. Add standalone unload.
2. Add the prerequisite installer, endpoint/executable discovery, guided setup,
   atomic migration with backup, doctor, and explicit management commands.
3. Add saved harness profiles and structured launch arguments. Keep upstream
   names, session formats, and capabilities explicit.
4. Reuse the relay transport for Responses, Chat Completions, Messages, and model
   listing. Preserve external protocol payloads, isolate Codex transformations,
   track cleanup, and retain uncertain inference reservations.
5. Add SDK streaming, separate SQLite conversations, attachments, interruption,
   resume, and terminal controls without an agent tool loop.
6. Run deterministic and available integration checks, update architecture and
   handoff, then rewrite README around verified commands.

Initial checkout: feat/native-terminal at f613df9. Existing uncommitted changes
in coordination.py, model_operations.py, models.py and new errors.py,
inference_state.py, model_selection.py predate this implementation turn. They
are preserved and reviewed as part of the requested integration.

Live checks must distinguish fixture transports from actual LM Studio inference.
Clean Linux/WSL installation and native Linux GPU behavior need suitable hosts;
simulation alone cannot establish those claims.

## Implemented architecture

Shared settings and model operations no longer require Codex. Built-in chat
uses SDK streaming and separate SQLite history. External launchers use structured
arguments and a shared fixed-upstream relay. All inference paths retain unknown
provider outcomes until explicit recovery. Setup, doctor, model/server commands,
and terminal harness selection are implemented. See [HANDOFF.md](HANDOFF.md)
for the actual verification evidence and remaining live checks. README is rewritten
after implementation and command verification.
