# Explicit response measurements

`local_harness.request_metrics.RequestMetrics` implements the existing relay
observer protocol. It is inactive during normal launches, has no environment or
configuration switch, stores only in memory and never writes a file. Enable it
explicitly around construction of a model relay or native launch:

```python
from local_harness.model_observation import observe_requests
from local_harness.request_metrics import RequestMetrics
from local_harness.deepseek_launch import launch

metrics = RequestMetrics()
with observe_requests(metrics):
    exit_code = launch(config, web=False, prompt=synthetic_prompt, workspace=str(workspace))
result = metrics.snapshot()
```

Use a synthetic temporary workspace and the existing model coordination. The
observer does not load a model, change permissions, retry inference or modify the
payload. It caps retained requests at 1,024 by default and reports dropped rows.
Snapshots contain no prompts, output, reasoning, names, paths, IDs or error bodies.
Persist reviewed results privately; this helper does not authorize saving raw
provider captures or user history.

Request timestamps are milliseconds from observer creation on the client's
monotonic clock. `started_ms` occurs after model admission, immediately before
connection setup. First event can be empty role/metadata; `first_text_ms` requires
nonempty output text, while `first_reasoning_ms` is separate. Subtract started_ms
to obtain latency from relay start. `finished_ms` follows relay worker cleanup;
`cleanup_ms` starts at the observed protocol completion event. A provider that
only ends with `[DONE]` may omit a parseable completion reason; unavailable
measurements remain null. Chat Completions and Responses SSE are recognized.

Input/output/cached/reasoning/total tokens are whitelisted provider usage fields.
They remain null when the provider does not report them. Reasoning tokens are
usually a subset of output tokens, not another value to add. UTF-8 message and
tool-schema sizes use compact JSON; these are neither tokens nor rendered model
template size. No measurement claims server queue, prefill, decode or cache-hit
timing. Use backend evidence for those stages.

The opt-in `tests/fixtures/efficiency_metrics.mjs` observes native turn, provider
purpose and tool durations. It adds no tools, prompts or provider options. Its
timestamps use Node's monotonic clock and must not be subtracted from Python
timestamps. Within one serial turn, provider request order supports correlation;
there is no cross-process request ID injected into the payload or arbitrary
concurrent-session correlation. Numeric session labels are local to that fixture
process. Native tools and cleanup remain owned by DeepSeek and the relay.

Run the controlled, actual native terminal and Standard web comparison with:

```bash
PYTHONPATH=tests:. python3 tests/measure_efficiency.py --web --repetitions 3 --output /private/new-result.json
```

This requires already installed pinned DeepSeek, Puppeteer and Chrome. It creates
temporary state and a dedicated headless Chrome profile, uses a localhost fake
provider, executes a real native read followed by a final reply, and removes its
temporary state. It does not use LM Studio, user interfaces or model weights.
Output is created exclusively with mode 0600. Each surface counterbalances
instrumentation off/on order. Three repetitions screen overhead, not tail
latency. Terminal timing includes process preparation and cleanup; web timing
runs from Enter to the visible completed state. They are separate comparisons.

`tests/efficiency_fixtures.py` supplies eleven portable quality tasks. Select with
`fixture(name)`, call `prepare(workspace)`, submit `prompt` through the native
harness, then call `grade(final_visible_text, workspace)`. Grading never uses
reasoning text. Exact/JSON checks reject extra prose; repair checks exercise
independent edge cases in a bounded subprocess. Three cases are marked held_out
for combined verification rather than tuning. Native approval, cancellation,
resume and compaction regression tests remain necessary alongside this small
task suite. No finite suite guarantees universal quality preservation.

The first three-pair controlled run completed all twelve tasks with two provider
requests each. Off/on terminal medians were 1548.44/1509.94 ms; web medians were
340.47/344.06 ms. Instrumented web had a retained 839.38 ms outlier, with its other
two observations 344.06 and 340.00 ms. This shared-host run establishes no speed
benefit or tail equivalence. An isolated collector loop cost 0.344 ms median per
request with 25 synthetic schemas and 100 events, over three sets of 100 requests.
The observer remains explicit test support, with no ordinary-launch overhead.
Private evidence: `~/outputs/qode-response-efficiency/e00-observation-first.json`.
