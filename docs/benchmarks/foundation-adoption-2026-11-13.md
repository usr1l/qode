# Foundation adoption: live Q8 trials, 2026-11-13

These are individual serialized trials, not repeated or randomized benchmarks.
They test the explicit evaluator and selected native context workflows. They do
not establish general model capability, backend phase timings or full-window
reliability. No saved model/profile, compaction policy or reasoning default changed.

## Runtime and allocation

The user selected `qwen3.5-9b@q8_k_xl`, served by Windows LM Studio from WSL2.
Trials used pinned DeepSeek 0.2.1-rc.5, Linux Node v22.20.0, lazy tool loading,
temperature 0.1 and 2048 output tokens. The actual shared physical allocation was
32768 tokens, 16% GPU offload, unified KV cache, Q8 K/V on GPU, flash attention,
1024 evaluation and physical batches, one recurrent checkpoint, one prediction
slot, mmap disabled and `--cache-ram 0`. Full SDK identity, template and load settings
are retained in the private reports. Runtime patch SHA-256:
`3ef156b400d620bb84c81a3818813103c4a4327bc9be69c731c9e037941dc08d`.
Runtime lock SHA-256:
`ad25034ebf3e8ef43a1cb80516d197898269ff265ad700880a2ce3616b9a084e`.

The original 128K allocation was explicitly loaded, then unloaded after confirmed
backend idleness when memory headroom proved insufficient. Initial free VRAM was
about 88 MiB, and later free host RAM fell below 2 GiB. A temporary 32K allocation
provided headroom for subsequent trials. The saved 128K profile remains unchanged.
All recorded 32K runs stayed above the execution-only floors of 2 GiB free host RAM
and 512 MiB free VRAM; none stopped on the memory guard. No concurrent inference
was launched. Diagnostic native histories/workspaces remained isolated while the
real model coordinator and reservations remained active.

## Core and single-chat comparisons

Auto and Off each attempted all seven core cases, with an explicit ceiling of
eight admitted model requests per case, including all turns and compaction.
Off was a process/session override; the wire carried `reasoning_effort: none` and
the provider reported zero reasoning tokens. The model instance, allocation and
other profile values matched. Native workspaces were fresh for each trial.

- Instruction filtering: Auto passed in 21.525 s; Off failed the required exact
  response in 13.151 s. Off included an explanation containing the right names.
- JSON extraction: Auto 36.243 s, Off 9.549 s. Both returned the correct data in a
  code fence and failed the requested raw JSON format.
- Arithmetic: Auto 36.982 s, Off 7.997 s. Both contained the correct value, 92,
  with extra text. Suite 3 extracted Auto's unambiguous marked integer; Off's
  equation-only answer lies outside the bounded extractor and retains a failed
  automated correctness grade. Manual observation does not promote that grade.
- Two-file evidence: Auto 55.043 s, Off 24.603 s. Both retained the expected values
  and citations inside fenced JSON, failing exact formatting.
- Scoped parser edit: Auto 358.532 s, Off 95.471 s. Both exhausted eight admitted
  requests and blocked the ninth before completion. Correctness remained untested.
- Missing-file recovery: both passed, Auto 46.171 s and Off 22.640 s.
- Latest correction: Auto 46.112 s, Off 16.759 s. Both retained corrected values
  in fenced JSON and failed exact formatting.

Auto passed 2/7 overall; Off passed 1/7. All seven infrastructure dimensions passed
in each run. Parent elapsed time was 603.820 s for Auto and 193.629 s for Off.
These totals include an incomplete capped coding task and differing output lengths.
The observed shorter Off run trades away exact compliance and provides no general
speedup estimate. Defaults remain unchanged. First visible output is client
observed; no backend prefill/decode time is inferred from it.

Auto originally ran under grader suite 1. A separate suite 3 derived report reads
the preserved native answers, retaining original timestamps and source hashes.
All six completed Auto cases pass semantic review under its bounded extractors;
four still fail formatting. Original reports were never rewritten. Off ran on
suite 3 directly. The post-compaction prompt change does not affect core cases.

A separate Auto trial changed only the session's General catalog to Coding for
the same parser case. It changed only the permitted parser file but exhausted
eight requests in 247.537 s, before completing the workflow. A later independent
assessment copied the artifact into an isolated workspace and passed all four
frozen tests under the existing network-isolated bwrap grader. The unchanged
General/Auto and General/Off parser failed that control. This establishes finite
artifact correctness after an incomplete workflow; the original overall and
completion failures remain unchanged. It provides no completed coding performance
claim and causes no default catalog change.

## Actual context workflows

A separate conversation used a 16384-token logical chat budget within the shared
32768-token allocation. Corrected task facts were seeded once, followed by filler
turns without restating them. Native durable history showed two distinct automatic
compactions, each with start, summary, surface replacement and end records.
Native estimates fell from 14258 to 4130 and 13765 to 4178 tokens. Threshold
crossings support pressure as the trigger; native persistence records automatic
ownership without distinguishing pressure from overflow. Token accounting remains
estimated, without validated final tokenizer/template admission.

After 21 turns, strict retention failed on fenced output and two canonical labels.
Eight of ten fields matched exactly. The other values were `integer-cent` for
`integer cents` and `pending` for `unverified`. Review found those wording variants
consistent with the seeded facts. The original automated result stays failed;
the evidence does not establish factual loss in this trial. Parent elapsed time
was 674.591 s, with no memory-guard stop or remaining inference reservation.

The extended continuation reused the original core observations with explicit
provenance and ran its three additional cases with a 16-request ceiling each.
Actual native interruption/resume passed with two requests in 43.553 s. The image
case was not tested because the terminal attachment path is unsupported, despite
the model advertising image input.

The manual-compaction retention case completed eight requests in 378.533 s.
Native context estimates fell from 21709 to 1481 tokens. The final answer retained
eight of ten canonical fields but replaced source citation `ledger.txt:2` with
tool evidence ID `read_ledger_31`, and omitted the separate evidence ID field.
Read-only native history inspection found the source literal absent from both
the persisted summary and the reconstructed final request surface, while the tool
ID survived. This is a real citation-retention failure. The final JSON fence also
failed formatting. It does not justify claiming reliable compaction retention.

SDK estimates passed guardrails at 128K and failed at 256K for this configuration.
Smaller batch estimates modestly reduced allocation; disabling checkpoints did
not change the estimates. No alternative 128K allocation or 256K real quality
trial ran. Earlier controlled-provider checks at 8K, 128K and 256K establish native
lifecycle plumbing, not full-window real-model quality. Larger live windows,
image support and concurrency remain unverified. Current compaction defaults,
estimated accounting and disabled automatic expiry remain unchanged.

## Verification and evidence

Final source changes passed 493 default tests (409 passed, 84 opt-in skips) in
46.656 s, plus Python compilation, Node model-service checks, Bash syntax and
whitespace. Four selected installed-native evaluator checks passed after merging
the budget, semantic grading and cancellation fixes; the affected manual-compaction
case passed again after removing final-question answer hints. Earlier adoption
checks covered 17 terminal/web native/browser cases and explicit diagnostic
view/export/Details controls with controlled providers. These are separate from
the real-model trials above. The pre-existing clock-test edit was excluded from
the release and does not affect default discovery because its native test skips.

Raw reports and histories remain private under the local maintenance directory
`.git/qode-maintenance/20261113T081349Z-foundation-adoption/` and owned native
evaluation state. These SHA-256 values identify selected evidence files without
publishing histories, templates or machine configuration:

- `core32-auto-regraded-v3-capability-report.json`:
  `081ffb800239a405d39c78d0a7594188c05fd3f2a3734b4c63113d3eb7071462`
- `core32-off-capability-report.json`:
  `44427fb6be4cee325dc61d2770035636761f5408c9c119130348c9ebab1a77e5`
- `extended32-auto-capability-report.json`:
  `9b6963d33c15e099a7e99717677c69f52600ae3a77f3e989701511dca28590a0`
- `coding32-auto-capability-report.json`:
  `482a8bc5b5b9f197d56f254238ef2ef86ca852d3432517c579e77698f06163a1`
- `pressure16-auto-pressure-report.json`:
  `ec63b41cbe4d22ef7895855510019eb4d77b00cdae43d5aa97314eb4c6a1d828`
