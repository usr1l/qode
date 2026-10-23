# Agent 3 assignment: A3 terminal controls

Implement this assignment, run its checks, commit locally, and stop for the user's later audit. You are Agent 3 only. Other agents implement configuration and permissions independently.

## Worktree and prerequisites

- Ubuntu worktree: `/home/tkny/projects/local-llm-harness-worktrees/a3-terminal`
- Windows path: `\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness-worktrees\a3-terminal`
- Branch: `feat/a3-terminal`
- Common base: the dispatch commit containing this brief and contract A0-1; the coordinator supplies its hash. Record your initial `git rev-parse HEAD` before editing.
- Read `AGENTS.md`, `docs/HANDOFF.md`, `agent-plans/phase-a/PLAN.md`, and `agent-plans/phase-a/INTERFACES.md` in this worktree. Use this assigned base rather than an older dev snapshot.

Inspect status/worktree registration first. If missing or unexpected, report it without reset/clean or moving into the coordinator's checkout.

## Exclusive ownership

You may create or change only `local_harness/cli.py`, `local_harness/__main__.py`, `local_harness/__init__.py`, `tests/test_cli.py`, and `docs/tasks/A3.md`. Creating parent directories is allowed. Keep the initializer free of eager imports. Do not create config.py, permissions.py, shared test helpers, test initializers, or production mocks. Do not edit the browser, launchers, README, aggregate handoff, or shared contract.

## Deliverable

Implement run_cli and main with the exact injected-service APIs and command grammar in INTERFACES.md. Compose configuration and policy without reproducing their validation/authorization logic. Real imports belong inside main after argument parsing so run_cli is independently testable.

Implement `/help`, `/status`, `/plan`, `/permissions`, `/folders`, `/config show|set|save`, and `/exit`. Preserve temporary-versus-saved semantics, explicit user-control routing, unavailable capabilities, and unverified connection state. Accept no arbitrary chat/commands, network requests, model loading, or task-file operations.

Test with contract-compatible fake config/policy services in test_cli.py. These simulate collaborators only; they are not substitutes to ship. Wire the production entry point to the real module names, and label combined execution unverified until A4. Do not wait for other workers' implementation or copy their unfinished files.

## Required behavior tests

- Startup passes the explicit config path/cwd to the injected service and handles configuration/policy errors with exit 2 and no save.
- Every command and subcommand works; malformed quotes, wrong argument counts, unknown commands, unsupported grants, and ordinary chat input leave state unchanged where appropriate.
- Policy changes call change_policy with the fixed `user_control` source. Generic `/config set` cannot bypass dedicated policy/folder controls.
- Ordinary settings use a candidate copy and authoritative validation before adoption. Validation failure preserves previous state.
- Folder changes reject unsupported Windows/backslash/tilde forms, join relative POSIX input against current task_root, and delegate normalization to the configuration service. No directory existence check, chdir, or task-file read.
- Status distinguishes missing configuration from unverified connection and shows no implemented tools. It must not claim connected/model-loaded/GPU-active. Never resolve or print the authentication environment-variable value.
- Explicit save receives the complete current settings, including policy/folder changes. Successful save updates the baseline; failed save leaves session changes unsaved. Reverting to the baseline clears dirty status.
- Exit/EOF return 0 and Ctrl+C returns 130 without implicit save. Unsaved changes are reported. Command errors do not end the loop.
- Escape/control characters from input or collaborator error messages remain inert in terminal output. No network or subprocess calls occur.

Avoid assertions tied to cosmetic whitespace. Check service calls, state transitions, output meaning, errors, and observable effects.

## Verification and completion

Run from your assigned worktree in Ubuntu:

```bash
python3 -m unittest discover -s tests -p 'test_cli*.py' -v
python3 -m py_compile local_harness/cli.py local_harness/__main__.py local_harness/__init__.py
git diff --check
```

Create `docs/tasks/A3.md` with the starting revision, decisions, checks/results, limitations, and status. Review the staged diff, commit only owned files, and stop at `review_ready`. Do not merge or push. Do not mark real-module integration or A4 complete based on fakes.

Return the report fields in [PLAN.md](PLAN.md), including the final commit, working-tree state, and the explicit limitation that combined A1/A2/A3 verification awaits the coordinator's audit.
