# PLAN: roadmap and handoff consolidation

Status: review_ready. Documentation checks passed; this checkpoint has not been promoted to `dev`.

Owner: coordinating agent. Branch: `feat/agent-roadmap`.
Base: `d4f0e3272595135bd729e561bcace7f855027b59` from `dev`.

## Scope

Create a dependency-based roadmap for concurrent coding agents, a canonical tracked handoff, and durable maintenance instructions. Replace the external review handoff with an entry point. Reconcile obsolete status and sequencing in the feature plan and README. Preserve previously selected policy and current browser behavior.

Owned tracked files: AGENTS.md, README.md, docs/ROADMAP.md, docs/HANDOFF.md, docs/FILE_ACCESS_PLAN.md, and this note. The original Windows handoff is an external entry point and is not part of the Git commit.

## Changes

- Separated stable guidance, feature specification, scheduling, aggregate status, and per-task evidence.
- Defined parallel controls work, parallel model/file work, serial integration gates, later session/browser/model work, and deferred capabilities.
- Required distinct worktrees, explicit ownership, and exclusive use of shared live-model/browser resources.
- Moved minimum context management into the first tool loop; included evaluation of factual, format, tool, and budget failures.
- Removed copied AGENTS candidate text, settled review questions, and obsolete uncommitted-file claims from the active external entry point.

## Verification

- Passed `git diff --check` after the documentation changes.
- Verified relative links across all six changed/added repository documents and all four canonical links in the external handoff.
- Verified 17 unique main task IDs, three deferred capability areas, no dangling task references, no trailing whitespace, and no em dashes in the changed repository documents.
- Two independent read-only reviews checked dependencies, ownership, and maintenance. Corrections added early safe terminal rendering, frozen evaluation acceptance rules, diagnosis after failed model evaluation, and combined verification before promotion to `dev`.
- Compared baseline claims with current source, Git state, and the saved benchmark report/result. Preserved the selected broad read policy and controls-first sequence.
- Application tests and live inference were not run because this checkpoint changes only documentation. No model or browser service was started.

## Remaining work

No runtime feature tasks were started. A0 and E0 are the next planning/evaluation assignments, subject to distributing the required planning baseline. The coordinator must arrange any needed integration into `dev` under the applicable authorization before starting dependent implementation there.

The final commit containing this note identifies the documentation checkpoint. Do not add its own hash here in a follow-up commit.
