# RUNTIME-PLAN: WSL harness with native Windows inference

Status: review_ready. Documentation checks passed; connection implementation remains pending.

Owner: coordinating agent. Branch: `feat/agent-roadmap`.
Base: `3aff547` (concurrent roadmap and living handoff).

## Scope and decision

The user selected a roadmap-only revision, keeping controls-first implementation order. Preserve the WSL repository and harness; use native Windows LM Studio for model loading and inference. No code, launcher behavior, runtime service, networking, firewall, or saved model configuration is changed by this task.

## Documentation changes

- A0 defines the environment boundary and startup ownership; A1 stores validated connection settings; A3 reports configured versus verified status without starting services.
- B1 owns the Windows connection, launcher correction, limited browser configuration changes, and actual inference/tool compatibility checks after A4. D4 later reuses that runtime path.
- Separate read-only preflight from configuration, model loading, and inference. Remove assumptions that WSL loopback reaches Windows or a benchmark alias remains loaded.
- Keep four-agent staffing and existing dependencies. Keep one owner for shared live resources; no extra parallel runtime operator.
- Add stable guidance separating harness startup from inference lifecycle and forbidding silent backend/model fallback.

## Evidence and checks

Read-only source, network mode/routes, Windows listener/process inventory, CLI help/version, and benchmark-script inspection completed. HANDOFF.md records observed state and limits. Primary Microsoft networking/filesystem and LM Studio server/authentication documentation were checked. No model service or generation was started.

- Passed `git diff --check` and relative-link/anchor, punctuation, whitespace, and task-reference checks across the six affected repository documents. The roadmap still contains 17 main tasks and three deferred capability areas.
- Independent review checked topology, ownership, and controls-first sequencing. Clarified that terminal compatibility can unblock C1 while browser migration awaits verified image support; an unsupported-image message does not count as preserving that feature.
- Runtime code and launchers are unchanged. Model inference, GPU use through the harness, browser cutover, and the live Windows connection remain unverified.

## Next work

A0 and optional parallel E0 remain the first assignments once their planning base is distributed. A1/A2/A3 and A4 still precede B1 implementation. A future B1 worker must recheck runtime state, select the actual model/profile, configure the intended connection explicitly, and verify real inference. No connection success is claimed here.
