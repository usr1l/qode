# Phase A: three-agent implementation dispatch

Prepared 2026-10-23. Give each agent its own assignment file below. The shared [INTERFACES.md](INTERFACES.md) contract A0-1 is frozen for this dispatch. The workers implement A1, A2, and A3 concurrently; the user will return for an independent A4 audit afterward.

## Starting point and scope

The repository currently contains the original browser implementation and planning documents. This dispatch adds no runtime implementation. The first deliverable is a terminal for settings and permissions. It does not load models, connect to Windows LM Studio, read task files, run shell commands, or alter the old browser launcher. Windows connection/startup migration remains B1 after controls pass.

Settings, command grammar, pure-policy behavior, module APIs, errors, and persistence are specified in INTERFACES.md. `/config show|set|save` is the additional control needed to edit ordinary settings and explicitly persist the whole state. All changes remain temporary until `/config save`. Native Windows inference remains the selected later backend; configuration starts with no assumed endpoint or model alias.

## Shared base and worktrees

This batch deliberately starts from the completed dispatch commit on `feat/agent-roadmap`, which contains the planning prerequisites absent from `dev`. This is the named shared-prerequisite exception to the normal dev-based workflow. `dev` stays unchanged until separately authorized integration. Do not merge the planning branch into `dev` or move branch pointers merely to satisfy a default workflow rule.

The coordinator prepares these three branches/worktrees from the same dispatch commit:

- A1: branch `feat/a1-config`; `/home/tkny/projects/local-llm-harness-worktrees/a1-config`.
- A2: branch `feat/a2-permissions`; `/home/tkny/projects/local-llm-harness-worktrees/a2-permissions`.
- A3: branch `feat/a3-terminal`; `/home/tkny/projects/local-llm-harness-worktrees/a3-terminal`.

Windows tools can access them under `\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness-worktrees\...`. Run code and tests through Ubuntu WSL. Never edit the coordinator's primary checkout while executing a worker assignment.

Before editing, each worker runs `git status --short --branch`, `git rev-parse HEAD`, and `git worktree list` from its assigned directory, then records that initial HEAD in its own task note. The coordinator's dispatch message supplies the common hash after the plan commit exists. The commit containing these documents defines the base; the file does not try to contain its own future commit hash. If an assigned branch/worktree already has additional work, inspect and report it rather than reset or recreate it.

## The three agents

### Agent 1: A1 configuration

Give it [AGENT_1_CONFIG.md](AGENT_1_CONFIG.md). It owns only:

- `local_harness/config.py`
- `tests/test_config.py`
- `docs/tasks/A1.md`

It implements strict settings/default validation, explicit configuration path selection, bounded loading, and safe explicit saving. It must run independently of permissions and terminal code.

### Agent 2: A2 permissions

Give it [AGENT_2_PERMISSIONS.md](AGENT_2_PERMISSIONS.md). It owns only:

- `local_harness/permissions.py`
- `tests/test_permissions.py`
- `docs/tasks/A2.md`

It implements immutable policy values, user-control changes, and pure operation decisions. It has no configuration I/O or tool execution.

### Agent 3: A3 terminal controls

Give it [AGENT_3_TERMINAL.md](AGENT_3_TERMINAL.md). It owns only:

- `local_harness/cli.py`
- `local_harness/__main__.py`
- `local_harness/__init__.py`
- `tests/test_cli.py`
- `docs/tasks/A3.md`

It implements the command loop against injected configuration/policy services. It may use fakes only in its test file. The real entry point imports the actual modules when available; integration with A1/A2 is left for the audit. It does not fill another agent's missing module with a stub.

## Shared rules for all workers

Read the assignment, repository [AGENTS.md](../../AGENTS.md), [HANDOFF.md](../../docs/HANDOFF.md), and [INTERFACES.md](INTERFACES.md) before coding. File ownership is exclusive. The coordinator owns the shared contract, this plan, roadmap, aggregate handoff, README, existing browser/launchers, and integration tests. Do not create shared fixture/configuration files or edit another worker's note. If a contract defect blocks work, record the exact mismatch and report it; do not silently change the API. Continue independent parts that remain valid.

Use Python 3.10+ standard-library code and unittest. No dependency installation, new framework, model download, LM Studio operation, firewall/network change, browser refresh, or native Windows port belongs in these assignments. Tests use temporary directories and simulated services. Preserve unrelated work and inspect staged files before each local checkpoint.

Each worker creates its own task note with objective, starting revision, owned files, decisions, exact checks/results, limitations, and status. Update it in the same commit when relevant work changes. Commit locally on the assigned branch. Do not merge, push, rebase other work, rewrite history, clean another worktree, or change `dev`.

## Required return from each agent

Stop at `review_ready` after the implementation and focused checks, or report a concrete blocker with completed independent work. Return:

```text
Task ID:
Worktree and branch:
Starting revision:
Final commit:
Files changed:
Behavior implemented:
Exact test commands and outcomes, including counts/failures/skips:
Unverified behavior and contract questions:
Task-note path:
Working-tree status:
```

Passing focused tests is not permission to claim A4 complete. In particular, A3 must label combined operation with real A1/A2 modules unverified until the audit.

## Audit after all three return

The user brings the three reports back to the coordinator. The coordinator inspects actual branch diffs and task notes, confirms matching starting revisions and exclusive ownership, and reruns the focused checks. It then assembles the reviewed commits in a separate audit worktree and tests the actual components together without changing `dev` or the worker branches.

The combined checks cover first launch with absent configuration, editing settings, temporary versus saved state, restart/reload, invalid configuration, failed saves, denied policy changes, folder scope, every command, EOF/interruption, and no network/model/subprocess effects. Any conflict or integration failure returns to the owner whose contract or implementation needs correction. Do not mark the batch accepted based solely on three separate passing reports.

Only after that audit should promotion to `dev` be considered under the applicable authorization. Update the aggregate handoff with accepted revisions, failed/remaining checks, and next eligible tasks. E0 evaluation preparation and all B/D/F tasks remain outside these three assignments.
