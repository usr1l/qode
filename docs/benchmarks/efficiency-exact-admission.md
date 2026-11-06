# E15: isolated exact-admission experiment

This candidate is not accepted for ordinary Qode launches. It adds an opt-in
counter and admission hook, without installing or patching a runtime. Tests copy
the pinned DeepSeek 0.2.1-rc.5 pi-ai adapter into private temporary state and use
an exact-source-checked resolver hook. The native request object retains its
identity, which the agent-request predicate requires.

The final serialized request is counted through an authenticated loopback route.
A dedicated SDK adapter holds shared model access until its read-only operation
drains. It cannot load, select or generate with a model. Cancellation closes only
that operation's SDK client; a stale identity/template/capacity fails visibly.
Unsupported projections, unavailable counting, missing adapter hooks and changed
output caps explicitly use the original native admission policy. Payloads and
private SDK error details never appear in route responses.

Projection is limited to the verified Qwen template fingerprint and observed
text/tool/reasoning serialization. Images, unknown fields/templates and reasoning
tag collisions remain unsupported. There is no general tokenizer approximation,
silent output-cap reduction or request rewriting. The earlier 29-request
read-only corpus matched provider input-token counts, but the new adapter action
still needs its own live overhead and expanded-corpus check.

Exact pressure uses DeepSeek's native balanced-tail selection, tool-result
pruning and durable compaction. Each changed surface is serialized and counted
again. Summary requests bypass agent admission, and retries require native
durable progress. Review removed a prototype rule that retained every step since
the newest user message: long tool traces could make that retain budget exceed
the compaction threshold. Native pruning now reduces completed tool results
while retaining the latest paired evidence.

Controlled verification on 2026-11-06:

- Six route/count-policy checks cover authentication, malformed/oversized input,
  shared-access release, timeout cancellation, SDK failures and operation drain.
  Cancellation checks cover every awaited SDK boundary. The real stdio service
  test uses a controlled SDK, verifies disposal before completion, and preserves
  an unrelated status operation.
- Ten installed-native checks passed without skips, including unchanged final
  payloads across tool continuation and follow-up; exact-fit/overflow boundaries;
  missing-hook, unsupported-count and output-clamp fallbacks; native
  summary/rebuild; long tool-trace pruning and call/result pairing; actual
  Standard web forwarding; and native pending approval/denial.
- Default discovery passed 396 tests with 97 explicit skips. Model-service
  behavior and guarded wire-projection checks passed separately. Default skips
  remain platform/opt-in gates, not inferred passes.

The first long-trace test incorrectly expected a summary. Native pruning already
reduced the surface before summarization, so the test now requires reduced
payload size, native pruning evidence, the latest evidence marker and balanced
tool pairs. The failed fixture assertion is retained privately. This changes no
live quality grader or native policy.

Private evidence is under `~/outputs/qode-response-efficiency/e15/`, including
`exact-runtime-resume-a.log`, `exact-runtime-resume-b.log`,
`exact-tool-trace-a.log`, `exact-tool-trace-b.log` and
`exact-default-suite-a.log`. These checks use controlled providers/counts, not
actual inference. Live counting overhead, boundary quality and completed-task
latency remain acceptance gates. No saved settings or installed runtime changed.
