# Context, concurrency and agent controls

Status: in progress. This file records completed evidence, not a final capacity
recommendation. Starting release: `8c78df2`. The full accepted scope and resume
checklist are in [CONTEXT_CONCURRENCY_REVIEW.md](../CONTEXT_CONCURRENCY_REVIEW.md).

## Objective and measurement rules

Target 131072 through 262144 context tokens per active request, including output
reservation. Two genuinely active requests are the minimum target; four are
preferred. One-request runs under the same allocation are scaling references.
Open chats, submitted requests and server queue counts are separate quantities.
Exclude Qwen3.8 Q5 and embedding models. All six other local language-model
variants remain in scope. No benchmark configuration becomes a saved default.

Default verification uses temporary state and controlled providers. Only the
explicit operator benchmark performs real inference or model operations. Every
live cell uses the real shared coordinator, isolated diagnostic artifacts and the
sole explicitly loaded model. Floors are 2 GiB available host RAM and 512 MiB
available GPU memory. Cancellation and uncertain cleanup remain visible.

Actual final provider token usage owns occupancy claims. SDK tokenizer/template
counts shape the fixture but remain estimated until prediction usage agrees.
The chosen near-full fraction is 0.97 of context minus the output reservation;
preparation targets 0.98. Short requests prove no full-window capacity.

Backend occupied-slot traces certify instance-scoped overlap only when exact
loaded identity, complete capture, idle boundaries and no outside activity are
established. Task IDs are never paired with client requests by arrival order.
No public per-request backend phase correlation is available in these trials.
Client throughput uses summed provider output divided by client monotonic cell
duration. Backend overlap duration has its own clock. The clocks showed measurable
disagreement in early trials; never subtract or combine them to infer phase times.

## Implemented controls and acceptance

- New chats use Auto tool policy: everyday read/search/edit/command tools are
  present immediately, with optional groups discovered on demand. Legacy chats
  retain prior policy. Manual overrides are under Advanced, with native
  permissions unchanged. Controlled native scoped edits passed under Auto,
  General and Coding; live comparison remains pending.
- Reasoning controls describe the actual model's options. Model default does
  not imply adaptive selection. Budget presets follow total output and preserve
  answer/tool allowance. Supported, unsupported, resumed and changed-model
  cases passed controlled terminal and authenticated browser verification.
- Context presentation separates logical chat budget, configured shared context
  and prediction ceiling, unmeasured activity and unverified per-chat capacity.
  Native compaction owns history replacement, leases and cancellation.
- Diagnostics remain bounded numerical observations with explicit private
  exports. Client request intervals include waiting and processing; separate
  phases remain unknown without direct evidence.
- Explicit capacity evaluation is separate from serial native capability
  evaluation and quick verification. Planning is offline. Live execution never
  loads a model, changes a profile or retries failed predictions.
- Native skill listing preserves winning registry definitions, precedence and
  invocation controls. Prerequisites remain unchecked until an explicit check.
  Terminal and authenticated web paths passed controlled acceptance, including
  zero generated requests and no helper execution.

Fresh required default checks at checkpoint `ce9834b` passed: 554 discovered,
462 passed, 92 expected opt-in skips, zero failures/errors, 56.951 seconds.
Python compilation, Node model-service behavior, Bash syntax and whitespace
passed. Three affected native/browser skill checks passed in 10.687 seconds.
The subsequent fixture-v2 correction passed 32 focused offline capacity tests.
Final integration verification is still required after remaining work.

Native acceptance uses a fresh isolated pinned DeepSeek 0.2.1-rc.5 installation,
reproduced from the checked-in lock and reviewed guarded patches. The user's
installed runtime, running managed web service, drafts and histories remain
preserved. Native acceptance uses controlled providers and establishes no real
model quality result.

## Allocation screening

Saved unloaded baseline: 14.529 GiB available host RAM and 6.996 GiB GPU memory.
Host physical RAM is 31.715 GiB and GPU total memory is about 8 GiB. Free memory
varies with other host activity, so this baseline is no reservation.

Completed 576 read-only SDK estimates across six models, 128K/192K/256K,
two/four predictions, unified/separate KV, GPU/CPU KV and placement ratios.
These estimates are screening evidence. The Q6 estimate materially understated
actual GPU KV use; guardrail estimates establish neither fit nor failure.

Q6 128K/two with separate Q8 KV crossed the VRAM floor at GPU ratios 0.35 and
0.25. Normal cleanup confirmed both canceled instances absent. Ratio 0.16
loaded successfully and backend logs confirmed two 131072-token slots.
Original load minima were 3.42 GiB RAM and 1.52 GiB VRAM. The equivalent reload
after the log-date boundary also succeeded. This proves allocation only.

## Completed initial Q6 cells

All use Qwen3.5 9B Q6_K, physical context 131072, two configured predictions,
separate Q8 GPU KV, GPU ratio 0.16, Flash Attention, 512/512 batches and one
recurrent checkpoint. Temperature is 0.1. Logical request concurrency is two.

| Fixture | Reasoning | Input tokens | Output reservation | Client cell seconds | Result |
| --- | --- | --- | --- | --- | --- |
| v1 short initial | Provider default | 647 / 632 | 2048 | 377.461 | Both exhausted output entirely on reasoning; no final answer |
| v1 short | Off | 640 / 628 | 1024 | 32.574 | Complete JSON; citation representation was underspecified by the fixture |
| v2 short | Off | 645 / 640 | 1024 | 36.802 | Complete JSON; seven other fields correct, both citations added `Source ` prefix |
| v2 near-full | Off | 127440 / 127404 | 1024 | 771.123 | Complete JSON; all markers, corrections and constraints retained; citation prefix remained incorrect |

Each cell independently certified two occupied backend slots, empty final
reservations and unchanged saved configuration. The initial cell's minimum free
memory was 4.805 GiB RAM and 1.453 GiB VRAM. All three passed resource floors.
No foreign canaries appeared in completed answers. Empty answers in the first
cell leave isolation unverified rather than establish isolation.

Fixture v1 requested a numbered correction citation while requiring a
`filename:line` string in grading. Numeric line answers followed that incomplete
instruction. The original failed report remains unchanged. Fixture v2 explicitly
states the JSON string format without giving the answer line. Its extra `Source `
prefix failures remain strict failures; no fixture tuning follows those failures.
Reports retain bounded missing/incorrect field names separately from formatting,
completion, infrastructure and accounting.

The near-full pair passed final token accounting at about 0.98 of the available
input budget per request. Tokenizer preparation differed from reported usage by
two tokens in each request; this validates that tested length, not production
admission across every tool/reasoning/template composition. Backend slot overlap
was 605.013 seconds on its own clock. Raw slot progress also shows generation in
one slot interleaved with prefill in the other. Minimum free memory was
4368183296 bytes RAM (4.068 GiB) and 1516240896 bytes GPU (1.412 GiB). Neither
resource floor was crossed; idle, queue zero and no reservations were confirmed.
Both strict citation strings included the required filename and correct line
with an extra `Source ` prefix, matching the short-case defect rather than
establishing citation loss at long context. The overall strict case still failed.

The total client case duration includes approximately 254844 input tokens of
prefill and 383 output tokens. Its 0.497 output tokens/second end-to-end aggregate
is not decode throughput. In the operator wrapper the wall-clock duration was
810.075 seconds versus 781.647 monotonic seconds, including preparation/cleanup;
these observed clock differences limit precise cross-clock speed comparisons.

## Outstanding evidence

The next one-request follow-up hit the RAM floor at 723804160 bytes before any
answer. It is an infrastructure/cancellation failure, not a completed reference.
The uncertain reservation remained intact until SDK idle/queue zero established
safe normal reconciliation. Normal unload left no instances or reservations and
15934267392 bytes free RAM, with saved configuration unchanged.

The temporary Q6 options had omitted two explicit baseline settings. Actual SDK
settings used `keepModelInMemory=true` and disabled the custom `--cache-ram 0`
override. This makes the completed pair insufficient to accept repeated-use
stability. Cache growth is a hypothesis consistent with the memory jump; these
records do not isolate its cause. A corrected retention-off/cache0/checkpoint0
candidate is a distinct tuned configuration and requires fresh long-input checks.
The original failed reports remain unchanged.

Corrected Q6 loading is active. Sustained and
asymmetric work, remaining references, higher-context/four-request frontier searches, the five
other eligible models, live native policy comparison and citation retention,
final checks, exact baseline restoration and normal dev/main release remain
pending. No all-model capacity recommendation is established yet.

Private originals are under `.git/qode-maintenance/20261114T035005Z-context-concurrency`;
request artifacts remain in private diagnostic state. Raw prompts, native
histories, user settings and backend logs are excluded from Git.
