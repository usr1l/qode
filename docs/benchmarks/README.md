# Benchmark data

| File | Purpose | Additions |
| --- | --- | --- |
| [../MODEL_TESTS.md](../MODEL_TESTS.md) | Readable comparison tables | Update the relevant table when adding reviewed results |
| [profiles.csv](profiles.csv) | Model identity, package size, hardware reference, load settings and batch memory observations | One row per model/context/settings/system combination; inventory-only models may have blank test fields |
| [runs.csv](runs.csv) | Individual inference cases, timings, tokens, grades and evidence | Append every attempt, including failures and assisted retries |
| [concurrency_batches.csv](concurrency_batches.csv) | Direct-SDK batch membership, slot settings, stream overlap, timing clocks and sampled memory | One row per attempted concurrent batch, including interrupted batches; individual requests remain in runs.csv |
| [context_attempts.csv](context_attempts.csv) | Successful, blocked and cancelled model loads | Append each attempt with its requested settings and outcome; distinguish verified loaded settings |
| [published_benchmarks.csv](published_benchmarks.csv) | Online checkpoint scores and quantization fidelity references | One metric per row with model, scope, source URL and checked date |
| [2026-10-29-notes.md](2026-10-29-notes.md) | Original detailed history and provenance | Retain as the dated record; its final model state is historical |
| [../EFFICIENCY_AUDIT.md](../EFFICIENCY_AUDIT.md) | November 6 Qode/Codex architecture comparison, measured efficiency and experiment plan | Separate controlled providers, live local probes and untested proposals |
| [latency-stages.md](latency-stages.md) | November 8 end-to-end stage attribution and accepted image-data cleanup | Baseline, CPU failures and paired full-roster results in latency-stages.csv, latency-cpu.csv and latency-retrieval.csv |
| [time-context.md](time-context.md) | November 8 clock diagnosis and shared native integration | All six live turns, including the rejected weekday result, in time-context.csv; correctness verification is not a matched latency comparison |
| [qwen38-27b-speed.md](qwen38-27b-speed.md) | November 9 single-chat batching, placement, bundled MTP and retrieval experiments | Current checkpoint-zero profile is separate from the earlier checkpoint-one matched pair; strict failures and qualified factual review remain distinct |
| [qwen38-27b-attempts.csv](qwen38-27b-attempts.csv) | All 205 exported 27B experiment records | Retains successful, failed, interrupted, unstarted and declared-plan records with relative evidence references; simulated native observations are not inference |
| [efficiency-combined.md](efficiency-combined.md) | Final combined held-out and lifecycle verification | Keep interim outcomes separate from release acceptance |
| [efficiency-models.md](efficiency-models.md) | Installed Q6/Q8 task comparison and larger-model load feasibility | Preserve feasible-profile differences, guarded stops and untested cases |
| [efficiency_requests.csv](efficiency_requests.csv) | November 6 provider-request usage, client timing and backend prompt evaluation | Keep logical input counts distinct from actually evaluated prompt tokens |
| [request_context.csv](request_context.csv) | Repeated controlled headless/web catalog and context measurements | Schema bytes and native estimated tokens are not actual model-token counts |

| Adding future data | Convention |
| --- | --- |
| Format | UTF-8, comma-delimited CSV with a header; readable by Python, Excel and other analysis tools. Keep numeric cells numeric and units in column names |
| Record identity | Unique stable IDs. Profiles use YYYYMMDD-model-quant-context; run IDs add task, assistance when applicable, and attempt number |
| Another model or context | Add a profile with the exact model key and weight path. Use a new profile ID when weights, system, context, cache, offload, load settings or runtime revision change |
| Another run | Append a run referencing its profile_id; retain the fixture ID, actual tokens and evidence location. Do not replace an earlier failed result with a retry. Direct-SDK concurrent requests are separate rows, linked to their batch through the recorded source case and evidence |
| New evaluation fixture | Assign a new fixture_id when the task or grading contract changes; store its script/prompt and grader in the evidence directory |
| Published measurements | Record the evaluated checkpoint or quantization exactly. Scope distinguishes official_checkpoint, independent_quant_fidelity and official_quant_fidelity |
| Unknown or inapplicable value | Leave the CSV cell empty; zero is a measurement. An absent benchmark score is not zero |
| Interrupted run | status=interrupted; strict_result=incomplete; content_result=not_evaluated. Keep final usage empty and available usage in partial_* columns |
| Assisted run | New run_id; record user_input_handler, operator_wait_seconds and assistance in notes. Keep the original attempt |
| Consistency | CSV rows hold structured measurements; update the Markdown overview from them in the same change. Rendering is manual; no generator or new dependency is required |
| Evidence storage | Raw prompts, native sessions, traces and model weights remain outside Git. Reference them through evidence_summary/evidence_path and source_case/artifact_prefix/session_id |
| Dates | batch_date records each test batch independently of its profile. Initial tests belong to 2026-10-29; inventory and online references were checked on 2026-10-30. The Q6 batch uses 2026-10-31 in America/New_York; its raw event timestamps are 2026-11-01 UTC. Set the new batch date when adding attempts and the checked date when refreshing sources |

| Field or unit | Meaning |
| --- | --- |
| system_id=legion-i9-14900hx-32gb-4070-8gb | Intel i9-14900HX; 32 GB system RAM; RTX 4070 Laptop with 8 GB VRAM; Windows LM Studio inference, Qode/Codex in WSL |
| New system_id | Add a hardware/environment row here before recording results from another machine |
| package_size_bytes | LM Studio inventory total, including supporting files where present; not isolated weight size or runtime memory usage |
| context_tokens / effective_context_tokens | Allocated model window / window reported by native Codex; neither is actual prompt size. Q6 direct-SDK context_tokens is per slot with unified KV disabled; effective_context_tokens stays blank because no Codex window was reported |
| input_tokens | October 29: native input usage including instructions, cumulative across provider requests in multi-request turns. Direct SDK: final per-request promptTokensCount. Prepared/admitted prompt sizes and partial processing progress do not establish completed input usage |
| output_tokens / reasoning_tokens | October 29: total native output, with reasoning as a subset; per-request caps can be smaller than cumulative turn output. Direct SDK: final predictedTokensCount; separate reasoning usage was not reported |
| *_seconds | October 29: seconds from native turn start unless otherwise named. Q6 request wall_seconds and first_model_delta_seconds use the client's monotonic clock relative to submission, as noted per row; batch-level client, controller wall and controller monotonic durations are separate fields |
| first_model_delta_seconds | First reasoning or answer delta in the native batch; direct-SDK rows use the first observed token fragment. first_answer_text_seconds stays blank when a separate first-text timestamp was not captured |
| approx_stream_output_tokens_per_second | Total output divided by the first-to-last native output-delta interval; client estimate. Invoice intervals contain tool/prefill gaps and assisted operator wait |
| output_tokens_per_wall_second | Derived total output / elapsed turn time, including initial waiting |
| *_free_ram_mib / *_free_vram_mib | Sampled whole-system free memory, not per-model consumption or hardware requirements |
| Profile memory minima | Aggregate across the recorded attempts for that exact profile, including interrupted attempts where sampled. Individual batch minima remain in concurrency_batches.csv. Original assisted BF16 retry: 3668.1 MiB RAM and 977 MiB VRAM, retained separately in assisted-summary.json and the overview |
| host_reserve_mib / load_ram_floor_mib | Extra host memory required by preflight / available-RAM threshold that cancels an active load |
| strict_result | pass, fail or incomplete. Fenced output can fail while its numbers remain correct. An interrupted or transport-uncertain request stays incomplete, even if its enclosing batch says cancelled |
| correct_retrieval_fields | Correct values with correct JSON types after inspecting any fenced body; does not override the strict format grade |
| deadline_policy / benchmark_deadline_seconds | External benchmark budget; none means no elapsed cutoff, with an empty numeric cell |
| user_input_handler | unsupported for original runs; enabled for the separately authorized BF16 retry. Browser question controls are not implemented |
| evidence_summary / evidence_path | Paths relative to the matching local evidence root below; raw summaries are not part of this repository |

## Direct-SDK concurrency data

The Q6 rows use `qode-concurrent-ledger-v1`: exact JSON with a thread identifier,
three widely separated markers and an arithmetic sum. `correct_retrieval_fields`
counts the three markers; the strict/content grade also checks identity and
arithmetic. Thinking is disabled. The SDK did not provide a separate reasoning
token count, so that field remains blank. There are no native question calls or
agent tools in this fixture. The evidence script and generated prompt hashes
remain with the local raw results.

| Concurrency fields / rule | Meaning |
| --- | --- |
| Batch membership | A batch references one profile and contains independently submitted requests. Completed, cancelled and transport-uncertain requests all remain in runs.csv |
| Configured slots / requested threads | Backend capacity and submitted request count; neither proves occupied context or concurrent execution |
| Prepared / completed input bounds | prepared_prompt_tokens_min/max count the prepared prompts before submission; completed_input_tokens_min/max contain only final SDK usage from completed requests. Admission counts and interrupted processing progress remain in notes and do not establish completed input usage |
| Stream overlap / fragment switches | Client-observed overlapping generation intervals and interleaved token fragments; not proof of simultaneous GPU execution |
| SDK rate bounds | Min/max SDK-reported tokensPerSecond across requests with a final metric. These are separate from the older native approx_stream_output_tokens_per_second field, which remains blank for new direct-SDK rows |
| Timing clocks | Retain client monotonic, controller wall and available controller monotonic durations independently. WSL monotonic clocks agree in the 128K runs but differ from wall/SDK time; the cause is unresolved |
| Interrupted usage | Keep final input/output usage empty when unavailable. Partial output means fragments observed by the client. Prompt-processing counts are recorded as progress, not substituted for final or partial usage |
| Memory / paging | Whole-host sampled headroom. Deduplicate Windows paging counters by their own timestamp and exclude samples predating request submission. Transient page activity cannot be attributed solely to the model |
| Cancellation | The external controller uses a 3 GiB RAM floor and a 192 MiB VRAM floor during Q6 loads/inference. These stops do not establish OOM or an absolute maximum context/concurrency |
| Load attempts | Include repeated successful restoration loads and cancelled loads in context_attempts.csv. A cancelled load has requested settings, not verified loaded settings |
| Source / version | The Q6 tests used checkout 440ac6b and SDK 2.0.0. The backend build was not captured. Raw evidence describes direct SDK/backend tests, not built-in Qode or Codex integration verification |

## Evidence roots

| Initial evidence | Location |
| --- | --- |
| Local evidence root | C:\Users\zheng\Documents\Codex |
| Q5 16K | 2026-10-29/qwen38-q5-16k/summary.json |
| Q4, Q8, BF16 comparison | 2026-10-29/codex-context-comparison/`<model-profile>`/summary.json |
| Assisted BF16 retry | 2026-10-29/codex-context-comparison/qwen35-bf16-32k/assisted-summary.json |
| Q5 source revision | b710ee6dab864bd529621f762ec99080e79399c8 |
| Other profiles' source revision | 2d71868ce5bbb4831529274e7e77cb522a92e529 |
| Assisted extension SHA-256 | 475f69bb3acffafa0b5ca04dcd1836db9bb3266ab72a17d8185b3d70f716d106 |
| Archived coverage | Older direct-server 8K checks and interrupted pilots remain in the dated notes; the October 29 rows in runs.csv cover the consolidated native Codex comparison |

| Q6 evidence, 2026-10-31 local date | Location relative to `${HOME}/outputs` in WSL |
| --- | --- |
| 64K batch | `qwen35-q6-concurrency-2026-10-31/` |
| 128K batch | `qwen35-q6-128k-2026-10-31/` |
| Requests and batch results | `<case>.json`, containing configuration, per-request timings, stats, grades and prompt hashes |
| Loads and resource sampling | `events.jsonl`, `commands.jsonl`, `telemetry.jsonl`; summaries in `comparison.csv` and `summary.json` |
| Fixture and external monitor | `bench.mjs`, `controller.py` and `summarize.py` in the 64K directory; the 128K batch reused those scripts |
| Last observed model state | `final_loaded_state.json` in each directory; historical snapshots, not current-state guarantees |

Keep these evidence directories, generated output, local endpoint details and
model files out of Git. The committed CSVs contain reviewed measurements and
relative evidence references only. Changes to this documentation do not rerun
inference or change saved model settings.

## Efficiency audit evidence, 2026-11-06

Private raw evidence and reproduction scripts are under
`${HOME}/outputs/qode-efficiency-audit-2026-11-06/`. `live/` contains direct
cache probes, native smoke tasks, thinking controls, settings fingerprints and
final-state verification. `qode-controlled-*-results.json` contains the simulated
native headless/web and scripted-tool trials. The adjacent notes describe exact
test commands, fixture differences and timing methodology. Generated private
paths and user-state identifiers are excluded from the reviewed CSVs.

All live requests used the same preloaded Q6_K instance; no load operation or
concurrency batch was attempted. Native smoke tests used a 16K logical chat
budget against 128K physical capacity. Intentional eight-token cache probes,
96/256-token truncated thinking attempts, the rejected `reasoning_effort=off`
request, and successful `none` requests are retained separately. A capped run
with no visible answer does not establish inability to solve the task.

WSL client monotonic timing and Windows backend timing are separate clocks;
their components do not always sum exactly. Memory values are before/after
snapshots, not sampled minima. No throughput, tail-latency, long-context,
checkpoint-on or hosted-Codex quality claim follows from these small probes.
