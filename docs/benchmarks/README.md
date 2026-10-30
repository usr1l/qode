# Benchmark data

| File | Purpose | Additions |
| --- | --- | --- |
| [../MODEL_TESTS.md](../MODEL_TESTS.md) | Readable comparison tables | Update the relevant table when adding reviewed results |
| [profiles.csv](profiles.csv) | Model identity, package size, hardware reference, load settings and batch memory observations | One row per model/context/settings/system combination; inventory-only models may have blank test fields |
| [runs.csv](runs.csv) | Individual inference cases, timings, tokens, grades and evidence | Append every attempt, including failures and assisted retries |
| [context_attempts.csv](context_attempts.csv) | Successful, blocked and cancelled model loads | Append each attempt with its requested context and actual settings |
| [published_benchmarks.csv](published_benchmarks.csv) | Online checkpoint scores and quantization fidelity references | One metric per row with model, scope, source URL and checked date |
| [2026-10-29-notes.md](2026-10-29-notes.md) | Original detailed history and provenance | Retain as the dated record; its final model state is historical |

| Adding future data | Convention |
| --- | --- |
| Format | UTF-8, comma-delimited CSV with a header; readable by Python, Excel and other analysis tools. Keep numeric cells numeric and units in column names |
| Record identity | Unique stable IDs. Profiles use YYYYMMDD-model-quant-context; run IDs add task, assistance when applicable, and attempt number |
| Another model or context | Add a profile with the exact model key and weight path. Use a new profile ID when weights, system, context, cache, offload, load settings or runtime revision change |
| Another run | Append a run referencing its profile_id; retain the fixture ID, actual tokens and evidence location. Do not replace an earlier failed result with a retry |
| New evaluation fixture | Assign a new fixture_id when the task or grading contract changes; store its script/prompt and grader in the evidence directory |
| Published measurements | Record the evaluated checkpoint or quantization exactly. Scope distinguishes official_checkpoint, independent_quant_fidelity and official_quant_fidelity |
| Unknown or inapplicable value | Leave the CSV cell empty; zero is a measurement. An absent benchmark score is not zero |
| Interrupted run | status=interrupted; strict_result=incomplete; content_result=not_evaluated. Keep final usage empty and available usage in partial_* columns |
| Assisted run | New run_id; record user_input_handler, operator_wait_seconds and assistance in notes. Keep the original attempt |
| Consistency | CSV rows hold structured measurements; update the Markdown overview from them in the same change. Rendering is manual; no generator or new dependency is required |
| Evidence storage | Raw prompts, native sessions, traces and model weights remain outside Git. Reference them through evidence_summary/evidence_path and source_case/artifact_prefix/session_id |
| Dates | batch_date records each test batch independently of its profile. Initial tests belong to 2026-10-29; inventory and online references were checked on 2026-10-30. Set the new batch date when adding attempts and the checked date when refreshing sources |

| Field or unit | Meaning |
| --- | --- |
| system_id=legion-i9-14900hx-32gb-4070-8gb | Intel i9-14900HX; 32 GB system RAM; RTX 4070 Laptop with 8 GB VRAM; Windows LM Studio inference, Qode/Codex in WSL |
| New system_id | Add a hardware/environment row here before recording results from another machine |
| package_size_bytes | LM Studio inventory total, including supporting files where present; not isolated weight size or runtime memory usage |
| context_tokens / effective_context_tokens | Allocated model window / window reported by native Codex; neither is actual prompt size |
| input_tokens | Native input usage including instructions; cumulative across provider requests in multi-request turns |
| output_tokens / reasoning_tokens | Total native output, with reasoning as a subset. Per-request caps can be smaller than cumulative turn output |
| *_seconds | Seconds from native turn start unless otherwise named; wall time includes all waits |
| first_model_delta_seconds | First reasoning or answer delta; distinct from first_answer_text_seconds |
| approx_stream_output_tokens_per_second | Total output divided by the first-to-last native output-delta interval; client estimate. Invoice intervals contain tool/prefill gaps and assisted operator wait |
| output_tokens_per_wall_second | Derived total output / elapsed turn time, including initial waiting |
| *_free_ram_mib / *_free_vram_mib | Sampled whole-system free memory, not per-model consumption or hardware requirements |
| Profile memory minima | Original batch aggregate. Assisted BF16 retry: 3668.1 MiB RAM and 977 MiB VRAM, retained separately in assisted-summary.json and the overview |
| host_reserve_mib / load_ram_floor_mib | Extra host memory required by preflight / available-RAM threshold that cancels an active load |
| strict_result | pass, fail or incomplete. Fenced output can fail while its numbers remain correct |
| correct_retrieval_fields | Correct values with correct JSON types after inspecting any fenced body; does not override the strict format grade |
| deadline_policy / benchmark_deadline_seconds | External benchmark budget; none means no elapsed cutoff, with an empty numeric cell |
| user_input_handler | unsupported for original runs; enabled for the separately authorized BF16 retry. Browser question controls are not implemented |
| evidence_summary / evidence_path | Paths relative to the local evidence root below; raw summaries are not part of this repository |

| Initial evidence | Location |
| --- | --- |
| Local evidence root | C:\Users\zheng\Documents\Codex |
| Q5 16K | 2026-10-29/qwen38-q5-16k/summary.json |
| Q4, Q8, BF16 comparison | 2026-10-29/codex-context-comparison/`<model-profile>`/summary.json |
| Assisted BF16 retry | 2026-10-29/codex-context-comparison/qwen35-bf16-32k/assisted-summary.json |
| Q5 source revision | b710ee6dab864bd529621f762ec99080e79399c8 |
| Other profiles' source revision | 2d71868ce5bbb4831529274e7e77cb522a92e529 |
| Assisted extension SHA-256 | 475f69bb3acffafa0b5ca04dcd1836db9bb3266ab72a17d8185b3d70f716d106 |
| Archived coverage | Older direct-server 8K checks and interrupted pilots remain in the dated notes; runs.csv covers the consolidated native Codex comparison |
