# Distill checkpoint comparison

Run the network-free regression with `node tests/test_checkpoint_evaluation.mjs`. To run the live comparison, load the 9B Distill instance in Qode and start the benchmark from the repository root.

```sh
PYTHONPATH=. python3 tests/measure_checkpoint_retention.py \
  --checkpoint-tokens 2048 --answer-tokens 384 --window 16384 \
  --replay --output /tmp/distill-checkpoints.jsonl
```

Choose a new ledger path. Qode's model relay verifies the loaded instance. Both arms use temperature 0.1 and reasoning off. The suite covers research, planning, writing and tool use, with three successive checkpoints and four withheld questions per case. For each round the compactor sees the current chunk and its own previous checkpoint. Grader data, future turns and probe answers stay outside its input.

The baseline uses the pinned native directive. The candidate asks Distill to select original sources or line ranges with `KEEP msg:N` before writing its narrative. The host verifies quotations, carries admitted corrections with their predecessors, and can select bounded user constraints and explicit corrections. Model and host selections have separate receipts. The first-round evidence is byte-identical by default. Each later pair receives the same new turns. Add `--candidate-masking` for the full candidate projection. With `--observation-fixtures` the synthetic transcript includes overlapping native read windows, an exact duplicate, and a successful content-addressed manifest check followed by another user turn. Both arms receive the smaller of the specified generation cap and the space left by the larger estimated prompt.

Both arms receive the full native checkpoint preamble and tags. The pinned native meter counts their blocks, the narrative, and any inherited evidence against the common checkpoint cap. The frame must also be strictly smaller than the estimated selected span before observation masking. Both arms use the tighter of the two shrink limits. The live driver also tokenizes each complete checkpoint with the loaded Distill instance and enforces the common cap on that count. Each admitted row records the native estimate and `physical_frame_tokens`; the network-free fixture can exercise admission with a controlled tokenizer. Production compaction prices the selected native messages and the complete replacement, including any existing archive locator. The live benchmark's additional tokenizer check applies to the comparison. [Admission and tokenizer](../../tests/measure_checkpoint_retention.mjs) [Native pricing regression](../../tests/test_checkpoint_pricing_native.py)

The candidate fits verified evidence within the resulting cap. Each checkpoint row reports the estimated size before packing and the admitted size. The packing receipt counts the records and boundaries kept or omitted. The selection receipt distinguishes the model's new selections from additional user evidence chosen by the host, before and after packing. It excludes simple carry-forward. An oversized baseline summary fails admission. Raw provider usage is recorded when available.

Use `--comparison masking --candidate-masking` to pair two candidate compactors with and without observation masking. Use `--comparison boundaries --candidate-masking` to keep masking in both arms and omit the extracted boundary block, boundary hint and model-selected boundary lookup from the control. `--case ID` runs one domain. The ledger records the messages actually abbreviated.

Each checkpoint gets a verbatim phrase audit, then a fresh continuation scored by typed JSON fields. Raw JSON earns strict format credit. A separate score measures typed fields in a single unambiguous raw or fenced JSON object and counts fields when the outer formatting fails the strict grade. A second continuation allows automatic passages and up to two model-selected source reads in either arm. The ledger records source IDs, tool calls, provider calls, time to a correct answer, the time to an answer with all requested fields correct, and per-call cache counters. Each request includes UTC start and finish timestamps in epoch milliseconds for correlation with provider diagnostics. `--replay` repeats each resume from identical initial input. Physical cache status remains unknown when the provider omits its counter.

The `scores` entry groups attempted answers and exact scores by arm, retrieval setting, repeat and reported cache status. Report incomplete pairs and their omitted probes alongside these conditional scores. A final `end` record confirms that the post-run model identity matched. A changed or unverified identity invalidates the comparison. Transport failures preserve preceding entries.

Use `--fixtures PATH` with private held-out cases to test generalization. The included suite is public and synthetic. The comparison exercises the prompt, quotation validation and retrieval policy on fixed weights with synthetic session lineage. Native terminal and Standard web tests separately exercise journal replay and recovery. [Fixture format](../../tests/fixtures/checkpoint_cases.json)

An experimental semantic fallback is available in ordinary Distill terminal and Standard web sessions. It requires the operator to start a separate CPU embedding worker. Start the worker with the installed CPU build of llama-server and Nomic Embed Text v1.5 Q4_K_M, then export the socket path in the process that starts Qode. The directory must be private to the current user.

```sh
embed_dir=$(mktemp -d)
export QODE_CHECKPOINT_EMBED_SOCKET="$embed_dir/nomic.sock"
llama-server -m /path/to/nomic-embed-text-v1.5.Q4_K_M.gguf \
  --alias qode-checkpoint-nomic-v1.5 --embedding --pooling mean \
  --device none -ngl 0 -t 1 -tb 1 -np 1 -c 512 \
  --host "$QODE_CHECKPOINT_EMBED_SOCKET"
```

The worker runs in the foreground. Set the same socket path in the terminal that launches Qode or the managed web process. Leave the variable unset to use exact and lexical lookup alone. Qode checks the worker's reported alias and model filename over the private Unix socket before sending the question and eligible public passages. The dedicated worker receives historical text. It should run under the user's control.

After lexical lookup abstains, the fallback compares the full eligible corpus in up to 96 passages of 640 characters, with a 160-character overlap. It requires cosine similarity of at least 0.70 and a lead of 0.06 over the next independent passage. The selected original retains its message ID, role and offset. Explicit references and filenames keep their exact lookup semantics. Oversized corpora, ambiguous matches, newer correction evidence, unavailable workers and a 30-second search deadline cause abstention. A per-session memory cache reuses vectors for identical visible text. Stop the dedicated worker with Ctrl+C when finished.

In an independent synthetic source-selection check, exact and lexical search recovered all four wording controls and none of six paraphrases. The fallback recovered three of those six paraphrases, selected the same four controls and attached no sources on six ambiguous or unrelated questions. Those counts measure source selection. They do not grade resumed model answers. The transport and failure-path regression runs with `node tests/test_checkpoint_semantic.mjs`.

## Verified measurements

These runs used the existing 9B Distill weights. Local receipt paths in this section are relative to `outputs/qode-distill-live-verification-2026-11-29` under the operator's home directory.

The physical reserve comparison on `a609527` covered four domains, three checkpoint rounds per domain and eight withheld questions. All 24 checkpoints fit the common native and loaded-tokenizer limits. On first attempts, checkpoint-only continuation recovered every requested typed field on 4/8 questions for the candidate and 0/8 for baseline, with 26/31 versus 12/31 individual fields correct. With retrieval the corresponding counts were 5/8 versus 0/8 and 27/31 versus 10/31. Neither arm produced strict raw JSON on these first attempts. Neither arm received an original passage or requested one on these eight questions. The candidate included host verification, retained user evidence and observation masking. This comparison measures their combined effect. See `heldout/reserve-live-results.md`, `heldout/reserve-live.jsonl` and `lane-exits.jsonl`.

Four additional withheld questions each received two fresh answers from the same actual checkpoint, with and without the verified source quotation block. Intact checkpoints scored 12/14 typed fields and 2/4 complete answers. Removing the block reduced this to 7/14 fields and 1/4 complete answers. See `heldout/reserve-records.jsonl`.

In the physical tool-use ablation the median time for three cold compaction requests was 29.233 seconds with observation masking and 52.122 seconds without it. The boundary ablation on two questions yielded one complete answer in either arm, with 5/7 fields recovered with the boundary block and 6/7 without it. These small trials do not establish a general speed or accuracy gain. See `heldout/masking-results.md` and `heldout/boundaries-results.md`.

A controlled headless trial on `28ae427` crossed the normal pressure threshold twice without a maintenance command. The native estimates fell from 7,313 to 4,438 tokens and from 7,513 to 4,646. Both generated replacements appeared in the next ordinary provider requests. Fresh processes recovered the corrected calendar and a previously omitted identifier from a shadowed original. The matching empty-summary control produced two archive-only replacements. These trials used a scripted provider. See `pressure-final-control-01/ledger.jsonl` and `pressure-final-archive-01/ledger.jsonl`. [Native continuation tests](../../tests/test_distill_checkpoint.py)
