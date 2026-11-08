# Qode latency stages, 2026-11-08

This investigation profiles complete tasks on the existing local model. It does
not benchmark hosted Codex or establish a general accuracy rate. The previous
E00-E24 work is recorded separately in [efficiency-combined.md](efficiency-combined.md).

## Baseline and measurement boundaries

Baseline source: `ea2d69f3e26f2638f7e3038e3ddc7a7386647c4d`. Qwen 3.5 9B Q6_K
remained loaded at physical context 131072, GPU ratio 0.3, eight slots, zero
checkpoints, unified Q8 GPU KV cache, flash attention and 512/128 batches. Each
synthetic chat used logical context 16384, maximum output 2048 and temperature
0.1. Repairs explicitly selected Coding tools; other tasks used General.
No model was loaded, unloaded, switched or reconfigured during this investigation.

Terminal elapsed time includes native task preparation and cleanup. Browser
elapsed time runs from Enter through observed completion, with up to approximately
200 ms of completion polling. Browser startup and the worker's entire server
lifetime are excluded. Relay first text is not proof of UI rendering; browser
first-visible time remains unmeasured. Approximately 0.14 seconds of terminal
preparation belongs to experiment-only model identity/idle checks.

Native hooks, the existing [request observer](../../local_harness/request_metrics.py)
and bounded backend log windows measured separate stages. Backend attribution
requires matching serial request counts and exact output-token counts while Qode
is otherwise idle. Node and Python timestamps are not subtracted. Overlapping
tool intervals use their union. Nested provider, transport and model times must
not be added. Reasoning tokens are a subset of output tokens. Logical input
usage differs from prompt tokens actually evaluated after cache reuse.

## End-to-end baseline

Each row is one sample, except recall which contains two turns. These results
locate costs; they are not paired improvement estimates or an interface ranking.
Machine-readable measurements and relative evidence references are in
[latency-stages.csv](latency-stages.csv).

| Task | Interface | Total s | Calls / tools | Prefill s | Generation s | Tool s | Grade |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Exact answer | terminal | 17.379 | 1 / 0 | 9.67 | 6.078 | 0.0 | Pass |
| Arithmetic | terminal | 34.493 | 1 / 0 | 10.052 | 23.041 | 0.0 | Pass |
| Structured extraction | terminal | 36.155 | 1 / 0 | 10.262 | 24.473 | 0.0 | Pass |
| File evidence | terminal | 40.172 | 2 / 1 | 11.062 | 27.51 | 0.013 | Fail: JSON fences |
| Two-file repair + tests | terminal | 208.046 | 7 / 6 | 31.764 | 172.516 | 0.338 | Pass |
| Primary-source fetch | terminal | 50.822 | 2 / 1 | 16.579 | 32.08 | 0.412 | Fail: JSON fences |
| Recall, two turns | terminal | 41.917 | 2 / 0 | 19.34 | 19.427 | 0.0 | Pass |
| Exact answer | web | 20.868 | 1 / 0 | 14.378 | 6.087 | 0.0 | Pass |
| Two-file repair + tests | web | 221.308 | 7 / 6 | 36.474 | 182.83 | 0.361 | Pass |
| Primary-source fetch | web | 56.781 | 2 / 1 | 21.768 | 34.009 | 0.328 | Fail: JSON fences |
| Structured extraction | web | 32.921 | 1 / 0 | 15.374 | 17.094 | 0.0 | Pass |

Eight of eleven cases passed the complete grade. The other three returned the
correct requested fields but wrapped required raw JSON in Markdown fences. Those
remain failures. Both repair cases passed independent assertions and three native
tests without changing the original test file. All eleven completed with verified
cleanup, unchanged physical load settings and unchanged saved configuration.

The terminal exact answer spent 9.670 seconds processing 1388 prompt tokens and
6.078 seconds generating 58 output tokens, including 51 reasoning tokens.
First answer text reached the relay at 16.767 seconds. Preparation was 1.259
seconds, and final cleanup/process tail was 0.135 seconds. The comparable web
request carried 2054 logical input tokens, 666 more than terminal; it spent
14.378 seconds processing input. This is one composition comparison, not proof
that removing all additional web instructions preserves behavior.

The terminal repair made seven model calls for three reads, two edits and one
test command. Its tools took 0.338 seconds together; generation took 172.516
seconds. Native parallel-safe tool execution already exists, but this model
chose serial calls. More tool threads alone would not remove those model rounds.

The two-turn recall passed in 18.538 and 23.378 seconds. The second turn evaluated
all 1404 logical input tokens, taking 9.366 seconds before generation. This
cross-turn observation differs from the within-turn reuse below; caching is not
globally broken. Earlier checkpoint experiments remain separate evidence.

## Observed NBA request

The user authorized inspection of this specific turn. It took 283.248 seconds:
89.732 seconds processing input, 190.829 generating output, 1.583 executing one
search and three fetches, and 1.103 seconds of timing residual. Model computation
accounted for approximately 99% of the turn. Removing every measured network/tool
wait would save only about 1.6 seconds.

The final model step alone took 163.820 seconds. First final-answer text arrived
200.249 seconds after submission. Native stream intervals included approximately
52.860 seconds of final-step reasoning and 82.843 seconds of visible answer text.
These stream intervals are not token counts and exclude small phase gaps.

Logical inputs grew through 1355, 2277, 5801, 9219 and 13157 tokens. Actual prompt
evaluation was 1355, 816, 3445, 3266 and 3840 tokens. Within-turn cache reuse was
already working. The three truncated page previews contained 23583 characters,
including 3352 characters of embedded image URLs. Four of eight search results
were unrelated. No identical retrieval loop was observed.

The answer used a November 5 game without resolving the requested November 7
night. Correct-event/date coverage is therefore unresolved. The native record
preserves rendered previews but not canonical HTML for these fetches; whether
those actual pages meet the candidate's conservative code-page guard is unknown.
No retrospective image-cleanup speedup is claimed for this user turn.

## CPU-thread screen

The existing server reported 12 default CPU threads. A direct-SDK screen compared
omitted/default, 8, default, 16, default and 24 threads in that order. Each request
used the same arithmetic prompt, temperature 0.1, default reasoning and a
512-token output cap. The server returned the requested thread configuration;
actual kernel scheduling was not independently observed. This is a serving
screen, not Qode end-to-end testing. See the supported prediction option in
[LM Studio's SDK reference](https://lmstudio.ai/docs/typescript/api-reference/llm-prediction-config-input).

| Arm | Threads | Server s | Output tokens | Tokens/s | Grade |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 12 | 56.386 | 416 | 7.508 | Pass |
| 2 | 8 | 69.612 | 512 | 7.433 | Fail: output cap |
| 3 | 12 | 65.701 | 512 | 7.902 | Fail: output cap |
| 4 | 16 | 65.576 | 512 | 7.922 | Fail: output cap |
| 5 | 12 | 66.024 | 512 | 7.869 | Fail: output cap |
| 6 | 24 | 65.012 | 512 | 7.989 | Fail: output cap |

Only the first default trial completed with the correct integer. Five exhausted
the cap without a passing answer. They remain failed tasks, not latency wins or
proof of mathematical inability. Sixteen and 24 threads showed no material
decoding-rate improvement over adjacent default controls in this small screen.
No CPU setting was adopted. All arms are retained in
[latency-cpu.csv](latency-cpu.csv). Repeated prompts, fixed order and differing output
lengths prevent a completed-task speed comparison.

The fifth arm generated its final packet and disposed the SDK, then encountered
a coordination-lock error during cleanup verification. A later normal check
confirmed idle, zero queued predictions/reservations, identical load settings and
unchanged saved bytes. The lock holder was not established. No reservation was
blindly cleared and no generation was retried.

## Retrieval candidate

The shared retrieval plugin now removes complete inline base64 image payloads
from accepted, successful HTML fetch previews, preserving alt/title text and
source URLs. It runs after native spill retention: canonical HTML and the full
spill remain unchanged. It excludes code-bearing HTML, malformed/clipped image
destinations, non-HTML, errors, denied results and custom nested execution.
Native permissions, tool schemas and the agent loop remain unchanged.

The paired fixture supplied a fixed HTML box score through native `web_fetch`
formatting/spill, with real local-model inference. It required every one of 24
players, exact PTS/REB/AST, date, source and exactly one fetch. The order was
terminal baseline then candidate, followed by web candidate then baseline.
This synthetic source does not measure Internet speed or establish performance
on arbitrary sports pages. Both arms use the same fixture provider.

Controlled model-facing preview bytes fell from 8124 to 3567; read-only SDK
tokenization measured 4084 to 1389 tokens, a 66.0% tool-text reduction. These
counts cover that tool text, not the full chat template. Independent controlled
terminal/web checks preserved canonical HTML, full spill bytes and all table
facts. The four live arms also retained identical canonical values and schema
hashes and passed every answer row/date/source check.

| Interface | Variant | Total s | Prefill s | Generation s | Evaluated prompt tokens | Output (reasoning subset) | Grade |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| terminal | baseline | 222.075 | 39.053 | 180.155 | 5550 | 1249 (761) | All 24 rows pass |
| terminal | candidate | 126.640 | 19.390 | 105.361 | 2861 | 773 (208) | All 24 rows pass |
| web | candidate | 113.350 | 25.804 | 86.819 | 3524 | 677 (163) | All 24 rows pass |
| web | baseline | 150.061 | 44.858 | 104.584 | 6215 | 759 (199) | All 24 rows pass |

This is one pair per interface. Output and reasoning lengths also changed, so the
whole elapsed difference cannot be attributed solely to shorter prefill. Warm
cache effects, sampling and changing host conditions remain limitations. Adopt
the narrow data projection for its measured token reduction, exact source
preservation and passing quality checks; do not promise a universal latency gain.
It cannot recover rows already omitted by native head/tail truncation. The actual
NBA page's eligibility was not established. See [latency-retrieval.csv](latency-retrieval.csv)
for measured rows and [runtime behavior](../DEEPSEEK_RUNTIME.md) for boundaries.

## Next experiments and quality requirements

1. Resolve the exact game/date before collecting statistics. Independently compare
   source rows, model-visible rows and answer rows, including DNP status and both
   teams when requested. A larger model cannot recover evidence omitted from its
   input. Add full-table extraction or targeted spill reads with completeness tests.
2. Distinguish generated formatting from terminal rendering. Test readable numeric
   columns at narrow and wide terminal widths and in native web. Preserve every
   requested player; short incomplete answers must fail. Raw-JSON fences remain
   a separate observed instruction-following defect.
3. Test narrowly scoped guidance for batching independent file reads, using the
   existing native scheduler. Measure saved model rounds and held-out correctness.
   Earlier generic action guidance regressed quality, so do not enable it globally.
4. Test concise answers where the user requests brevity, with unchanged required
   facts. Visible output alone took about 83 seconds in the NBA turn. Globally
   disabling reasoning previously harmed correctness and remains rejected.
5. Revisit cross-turn cache reuse using the prior measured checkpoint option,
   memory reserves and matched settings. More concurrent local model requests
   establish throughput/capacity questions, not automatic single-task speed gains.

These follow-ups are recorded, not implemented by this investigation. Hardware
configuration is not proven exhausted. The current evidence supports reducing
unnecessary prompt/output tokens and avoidable model rounds before adding more
concurrent reasoning agents. An apparent 30-to-20-second improvement from unlike
prompts is not a controlled speedup measurement.

## Verification and evidence

The required default suite ran 393 tests: 340 passed and 53 expected opt-in
checks skipped. All 19 focused installed-runtime checks passed without skips,
covering both native surfaces, image/code/source guards, full spill retention,
approval/denial scope, cancellation, streaming, resume and model switching with
controlled providers. Compilation, model-service behavior, Bash syntax and
whitespace checks passed. This was targeted native verification, not a new full
opt-in suite run; the earlier unrelated full-suite intermittent failures remain
recorded in the previous combined report.

Tested versions: Python 3.13.1, Linux Node 22.20.0, private DeepSeek 0.2.1-rc.5
and LM Studio SDK 2.0.0 on WSL2 with Windows-hosted inference. Live trials used
sampled reserve floors of 3.5 GiB RAM and 0.5 GiB VRAM; no resource stop occurred.
Controlled tests do not establish real-inference quality; the separate live
trials above supply that evidence for their specific tasks.

The final live check confirmed the same loaded instance/configuration, idle with
zero queued predictions and zero reservations, and byte-identical saved
configuration. Existing user interfaces, drafts, histories and model weights
were preserved. Temporary test dependency links were removed. Existing web
processes need a normal restart after saving drafts to load the changed plugin.

Private evidence stays under `${HOME}/outputs/qode-latency-2026-11-08/`: the
`analysis-plan.json` and `hygiene-plan.json` plans, baseline case directories,
`measurement/*-summary.json`, `cpu-threads/`, and `hygiene-*/` comparison outputs.
Sources, graders and helper hashes are retained there. Reports exclude user
session identifiers, raw reasoning, credentials and endpoint details. Raw
synthetic tool captures and private replay sources are not committed.
