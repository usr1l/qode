# Local LLM harness: current agent handoff

Updated: 2026-10-23. This is the canonical handoff in each checkout. Verify Git state and source before relying on dated observations. A task branch may contain work not yet integrated into `dev`.

## Start here

Read [../AGENTS.md](../AGENTS.md), [ROADMAP.md](ROADMAP.md), and the relevant sections of [FILE_ACCESS_PLAN.md](FILE_ACCESS_PLAN.md). Use the roadmap's task ID, dependency, ownership, and acceptance criteria when assigning work. The original external AGENTS review handoff now points here; do not maintain another copy of the active instructions or roadmap there.

The user requested an actionable concurrent roadmap, then selected a WSL harness with native Windows LM Studio and controls-first implementation. The current request is a concrete plan to give to three separate agents, followed by a later audit. The user explicitly wants the delivery files in a folder under the Ubuntu project root. The packet is [agent-plans/phase-a/](../agent-plans/phase-a/PLAN.md). This checkpoint freezes the controls contract and worker briefs; it does not implement their runtime code.

## Verified baseline and provenance

- Repository: `/home/tkny/projects/local-llm-harness` in Ubuntu WSL.
- Windows path: `\\wsl.localhost\Ubuntu\home\tkny\projects\local-llm-harness`.
- Baseline before this documentation checkpoint: `dev` and `feat/file-access` at `d4f0e32`, clean working tree; `main` at `9d059c3`. These are historical observations, not permanent branch pointers.
- This planning work uses `feat/agent-roadmap`, created from that `dev` baseline. It does not merge itself into `dev` or set up a remote. Use Git for the resulting checkpoint hash and current cleanliness.
- No remote was configured during this inspection. Local checkpoint commits are authorized. Merge/push authorization remains separate.
- Guidance adoption is complete: `6f1994b` moved milestone detail into the plan; `b50d0d0` installed the reviewed AGENTS.md; `d4f0e32` committed the remaining README edit. The old instructions saying adoption is unauthorized or the files remain uncommitted are superseded.
- `3aff547` added the concurrent roadmap and canonical handoff. This runtime-boundary revision builds on it on the same planning branch; neither planning checkpoint is claimed as promoted to `dev`.

Relevant state commands, run in the repository:

```bash
git status --short --branch
git log -6 --oneline --decorate
git worktree list
git remote -v
```

## What exists and what does not

`flight_chat.py` is a Python standard-library browser chat app with selected-image support through LM Studio. It uses fixed alias `qwen`, `/api/v1/chat`, the latest six messages encoded as a text transcript, a 1,024-token output cap, reasoning off, and a 600-second upstream timeout. Browser history lives in memory and can be exported; import/resume is not implemented.

The launcher loads Qwen3.5-9B on CPU with a 65,536-token context when alias `qwen` is absent. An already loaded alias retains its existing settings. It may reuse another helper on port 8765 based on page content, which does not identify the serving checkout. No claim about a currently running helper is made here.

There is no terminal agent, general file-tool set, tool execution loop, editing/command tool, durable session implementation, tracked test suite, or `local_harness/` package in this baseline. Planned paths in the roadmap are not existing modules. Existing source and README remain authoritative for the browser's supported behavior.

## Decisions to retain

- Keep the repository, harness, tools, and browser helper in Ubuntu WSL. Use native Windows LM Studio for model loading and inference. Separate harness startup from runtime/model lifecycle; B1 removes the existing automatic Linux CPU startup path after A4. Native Windows harness execution is a later optional entry point.
- Controls first: `/plan`, `/permissions`, `/folders`, `/status`, `/help`, `/exit`, configuration persistence, and deterministic checks precede model/file integration.
- Broad read scope: mounted locations readable by the OS account. `/folders` controls task/search location; it does not silently narrow permission to a project allowlist. No automatic all-drive crawl.
- Reading, writing, deleting, executing, and remote transmission are distinct operations. Task content and model output cannot grant authority. Runtime code enforces policy, including plan mode.
- Terminal and browser share application logic; model adapters, file operations, policy, and configuration have focused responsibilities. Start with small modules and existing dependencies; no speculative framework.
- Preserve current browser behavior and unsaved conversations. Verify the serving checkout before browser checks. Required local connections remain available during isolated offline tests.
- Keep stable development rules in AGENTS.md, feature detail in FILE_ACCESS_PLAN.md, scheduling in ROADMAP.md, current status here, and worker dispatch contracts/briefs in agent-plans/. Do not reinsert a full candidate AGENTS copy or resolved review questions.

## Current assignments and next eligible work

The user will give the three assignment files to separate agents. This coordinating task prepares their common base and isolated worktrees; it does not start their implementation. Review the [dispatch plan](../agent-plans/phase-a/PLAN.md) before starting a worker.

The roadmap/handoff consolidation is review-ready; see [the PLAN task note](tasks/PLAN.md). The latest runtime-boundary revision is recorded in [RUNTIME-PLAN](tasks/RUNTIME-PLAN.md). Neither task implements the connection or promotes changes to `dev`.

- A0, controls contract: frozen as A0-1 in the Phase A packet. The [A0 task note](tasks/A0.md) records review and checks. Future model/tool/event contracts remain to be scoped before their waves.
- A1: Agent 1, configuration, branch `feat/a1-config`, worktree `/home/tkny/projects/local-llm-harness-worktrees/a1-config`.
- A2: Agent 2, permissions, branch `feat/a2-permissions`, worktree `/home/tkny/projects/local-llm-harness-worktrees/a2-permissions`.
- A3: Agent 3, terminal, branch `feat/a3-terminal`, worktree `/home/tkny/projects/local-llm-harness-worktrees/a3-terminal`.
- A1/A2/A3 are prepared for user dispatch from the same plan commit. Each worker creates its own task note, implements only owned files, commits locally, and stops review-ready. Use `git worktree list` and the coordinator's dispatch message to verify preparation and the exact shared base.
- E0 is not assigned in this three-worker batch. A4 waits for the three reports and the user's audit request; later packages still wait for their roadmap dependencies.
- B1 now owns the Windows connection, legacy-launcher correction, narrowly scoped browser configuration changes, adapter tests, and live compatibility check. It can run beside file-tool work after A4. It uses one of the existing worker slots and the exclusive live-service reservation. Record terminal compatibility and browser migration separately; an image-capability failure blocks browser cutover without blocking a separately verified terminal adapter.
- F1/F2/F3: deferred extension areas requiring a concrete task scope before implementation.

This dispatch explicitly uses the completed shared plan commit on `feat/agent-roadmap` instead of the older `dev` snapshot. Each worker records its initial HEAD before editing. Do not merge planning or worker branches into `dev` automatically. The coordinator prepares the listed worktrees after committing the packet; no live-model reservation is needed for this batch.

Use separate worktrees for concurrent code changes. Workers update their own `docs/tasks/<ID>.md`; only the coordinator edits aggregate status here. Test assembled changes in an integration worktree before their authorized promotion to `dev`. One owner at a time may run live model/browser/offline checks on this laptop. Passing a worker's tests means review-ready, not integrated.

## Recent model evidence and its limits

External local evidence, retained outside Git:

- [Comparison and settings](/C:/Users/zheng/Documents/Codex/2026-10-23/qwen38-27b-q4-context-test/report.txt).
- [Long-input result](/C:/Users/zheng/Documents/Codex/2026-10-23/qwen38-27b-q4-context-test/long/long-result.json).
- Sibling `comparison.json` and run scripts provide individual answers/settings. The paths are machine-local references; a worker must verify availability before using them.

The saved report establishes that the 27B Q8 and Q4 variants have loaded and been benchmarked. All three configurations answered 4/6 basic content cases correctly; format compliance differed. The long run used 119,934 input tokens, returned valid JSON with 3/4 requested values correct, and took about 957 seconds. The wrong value belonged to a different record. Thinking follow-ups that exhausted their output budget without a final answer were incomplete, not demonstrated reasoning errors.

These direct API tests bypassed this browser harness. They do not prove the harness caused the errors, that quantization caused a quality difference, or that more context/computing guarantees correct answers. This small sample motivates E0 and D2: separate factual correctness, format, tool reliability, incomplete outputs, and latency; compare controlled retrieval/calculation/validation changes on varied cases. Tool-call and image compatibility still require checks for each selected model/runtime.

Do not reproduce large-context loads as part of routine software tests. Use small fixtures first, record settings and repeated results, and reserve the model service for one operator. New benchmark evidence updates this summary only when it changes a decision or limitation.

## Runtime preflight observed on 2026-10-23

Read-only inspection confirmed `wslinfo --networking-mode` reports `nat`. The Windows host route was `172.17.240.1` and the WSL guest address was `172.17.240.8`; these are dated observations, not configuration defaults. `.wslconfig` contains a memory setting and no networking-mode override. No Windows listener was observed on TCP 1234 or 8765. From WSL, the host-address TCP probe timed out and the loopback probe was refused. These observations do not diagnose a firewall fault or establish a working connection.

The benchmark script invokes `C:\Users\zheng\.lmstudio\bin\lms.exe` and a Windows-loopback API, confirming the benchmark's Windows execution path. That CLI exists; `--version` reported commit `69d945a`, and its local help supports `server start --bind`. The active inference-engine version, loaded model settings, API authentication, and WSL-to-Windows inference remain unverified because no server/model was started. The saved benchmark aliases are historical identifiers, not evidence that an instance is currently loaded.

The `.cmd` still calls Ubuntu `start-flight.sh`, which starts Linux `lms`, loads Qwen3.5-9B on CPU if needed, and starts the Linux API. `flight_chat.py` still targets WSL loopback with the fixed `qwen` alias. This is the legacy behavior B1 must replace. The detailed target and sources are in [the runtime boundary](FILE_ACCESS_PLAN.md#selected-runtime-boundary).

## Checks and remaining limits

The planning checkpoint is documentation-only. Link, task-reference, consistency, and whitespace checks passed; independent review corrections are recorded in [the PLAN task note](tasks/PLAN.md). No application tests, browser replacement, model startup, or live inference were run for these documentation edits.

The existing syntax/whitespace commands remain in AGENTS.md. They do not prove new functionality works. Each future task must report its actual checks, failures, skipped checks, and unverified behavior in `docs/tasks/<ID>.md`; use Git history to identify the commit containing that evidence.

## Maintenance

Review handoff impact before each checkpoint commit. Workers update their task note in that same commit when behavior, checks, status, interfaces, blockers, or dependencies change. The coordinator reconciles those notes here during integration or reassignment. Update ROADMAP.md when task boundaries or dependencies change and FILE_ACCESS_PLAN.md when feature behavior changes.

Keep current actions and unresolved limitations; remove superseded status and completed review discussion. Keep a short decision/provenance trail, not a duplicate Git log. The containing commit identifies this document's revision, so do not make follow-up commits merely to add its own hash. The external handoff stays a pointer and needs updating only if these canonical locations or entry instructions change.
