# Agent 2 assignment: A2 permissions

Implement this assignment, run its checks, commit locally, and stop for the user's later audit. You are Agent 2 only. Other agents implement configuration and terminal controls independently.

## Worktree and prerequisites

- Ubuntu worktree: `/home/tkny/projects/local-llm-harness-worktrees/a2-permissions`
- Windows path: `\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness-worktrees\a2-permissions`
- Branch: `feat/a2-permissions`
- Common base: the dispatch commit containing this brief and contract A0-1; the coordinator supplies its hash. Record your initial `git rev-parse HEAD` before editing.
- Read `AGENTS.md`, `docs/HANDOFF.md`, `agent-plans/phase-a/PLAN.md`, and `agent-plans/phase-a/INTERFACES.md` in this worktree. The explicit dispatch base takes precedence over the default of starting from dev. Do not branch from an older dev snapshot.

Inspect status/worktree registration first. Report missing or unexpectedly changed state without resetting or replacing someone else's work.

## Exclusive ownership

You may create or change only `local_harness/permissions.py`, `tests/test_permissions.py`, and `docs/tasks/A2.md`. Creating parent directories is allowed. Agent 3 owns the package initializer. Do not add another worker's modules, shared fixtures, test initializers, dependencies, or aggregate documentation edits.

## Deliverable

Implement Policy, Decision, PolicyError, policy_from_saved, policy_to_saved, change_policy, and decide exactly as INTERFACES.md specifies. Keep policy values immutable. This module must not import configuration or CLI or perform filesystem, environment, subprocess, or network operations.

Reading preference, plan mode, implemented capabilities, and allowed operations are distinct. The selected broad read scope is not a project allowlist. An empty implemented set makes all tools unavailable. Disabling plan mode does not grant write/delete/execute/transmit permissions. There are no role hierarchies or new permission categories to design in this task.

Only the trusted user-control route can change policy. The source marker is an internal contract, not a claim of OS isolation or protection if untrusted callers can forge it. Do not add model-call parsing or an execution dispatcher.

## Required behavior tests

- Valid policy serialization round trip; missing/extra keys and nonboolean policy values fail explicitly.
- Policies and returned mappings do not share mutable state. Successful and failed changes leave the original policy unchanged.
- Each supported field can change through `user_control`; model/task/repository/unknown sources cannot change it.
- Invalid fields and nonboolean changes fail with the specified codes, including attempts to introduce future grants.
- Exercise every known operation with the empty implemented set, read enabled/disabled, and plan mode on/off.
- With synthetic implemented operations, read allows only when enabled, plan mode denies mutations, and unsupported grants remain denied even with plan mode off.
- Unknown operation names and malformed input/capability sets deny with the exact reason codes and precedence specified in the contract.

Tests may synthesize availability to evaluate decisions. They must not implement or run actual file/command/network operations.

## Verification and completion

Run from your assigned worktree in Ubuntu:

```bash
python3 -m unittest discover -s tests -p 'test_permissions*.py' -v
python3 -m py_compile local_harness/permissions.py
git diff --check
```

Create `docs/tasks/A2.md` with the starting revision, decisions, actual checks/results, limitations, and status. Review the staged diff, commit only owned files, and stop at `review_ready`. Do not merge, push, edit shared contracts, or mark the overall milestone complete.

Return the report fields in [PLAN.md](PLAN.md), including the final commit and working-tree state. Report any exact contract ambiguity rather than inventing an incompatible API.
