# Agent 1 assignment: A1 configuration

Implement this assignment, run its checks, commit locally, and stop for the user's later audit. You are Agent 1 only. Other agents implement permissions and terminal controls independently.

## Worktree and prerequisites

- Ubuntu worktree: `/home/tkny/projects/local-llm-harness-worktrees/a1-config`
- Windows path: `\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness-worktrees\a1-config`
- Branch: `feat/a1-config`
- Common base: the dispatch commit containing this brief and contract A0-1; the coordinator supplies its hash. Record your initial `git rev-parse HEAD` before editing.
- Read `AGENTS.md`, `docs/HANDOFF.md`, `agent-plans/phase-a/PLAN.md`, and `agent-plans/phase-a/INTERFACES.md` in this worktree. The explicit dispatch base takes precedence over the default of starting from dev. Do not create a replacement checkout from an older dev revision.

Inspect status/worktree registration first. If this path/branch is missing or already contains unexpected work, report it; do not reset, clean, or reuse the coordinator's checkout.

## Exclusive ownership

You may create or change only `local_harness/config.py`, `tests/test_config.py`, and `docs/tasks/A1.md`. Creating their parent directories is allowed. Agent 3 owns the package initializer. Do not add a test initializer, shared helpers, dependencies, README edits, or another agent's production/test files. Propose necessary scope changes to the coordinator before making them.

## Deliverable

Implement exactly the configuration API and schema in INTERFACES.md: ConfigError, default_config_path, default_settings, validate_settings, load_settings, and save_settings. Configuration must not import permissions or CLI. Use detached dictionaries. Preserve broad read preference and plan-mode defaults without adding stored permissions for unimplemented tools.

Keep endpoint/model unset by default. Loading or validating settings must not probe Windows, discover hosts/models, read token values, start services, or inspect task_root. Only explicit configuration loading/saving may access the selected settings file. Do not modify real personal settings during development or tests.

## Required behavior tests

- Fresh defaults are independent objects; missing file returns defaults and creates nothing.
- Default path respects an absolute XDG_CONFIG_HOME, fallback user location, and rejection of a nonempty relative XDG value; tests redirect environment/path safely.
- Validate all fields/types, unknown and missing keys, unsupported version, boolean-as-number rejection, nonfinite numbers, URL/auth-reference shapes, permission shape, and lexical task-root normalization.
- Reject damaged/invalid JSON, duplicate keys, invalid UTF-8, oversized settings, final-path symlinks/non-regular files, and read failures. Accept UTF-8 BOM. Never rewrite invalid input.
- Save/load round trip preserves the complete settings and does not mutate the caller's object. Cover explicit first save into a temporary location.
- Simulate validation/serialization/write/replacement failure. Verify the previous destination bytes remain intact and temporary files are cleaned up; do not rely only on mocked success return values.
- Errors identify the field/path where appropriate without echoing a token or the complete invalid document.

Use temporary fixtures. Failure injection should exercise observable preservation behavior, not duplicate the implementation inside tests.

## Verification and completion

Run from your assigned worktree in Ubuntu:

```bash
python3 -m unittest discover -s tests -p 'test_config*.py' -v
python3 -m py_compile local_harness/config.py
git diff --check
```

Create `docs/tasks/A1.md` with your starting revision, decisions, changed files, actual checks/results, limitations, and status. Review your staged diff, commit only owned files, and stop at `review_ready`. Do not merge or push. Do not change launchers, LM Studio, networking, user files, or the aggregate handoff.

Return the report fields in [PLAN.md](PLAN.md), including the final commit and whether your working tree is clean. Do not claim integration with the other agents or the controls milestone complete.
