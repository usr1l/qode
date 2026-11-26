# Distill checkpoint comparison

Run the network-free regression with `node tests/test_checkpoint_evaluation.mjs`. To run the live comparison, load the 9B Distill instance in Qode and start the benchmark from the repository root.

```sh
PYTHONPATH=. python3 tests/measure_checkpoint_retention.py \
  --checkpoint-tokens 2048 --answer-tokens 384 --window 16384 \
  --replay --output /tmp/distill-checkpoints.jsonl
```

Choose a new ledger path. Qode's model relay verifies the loaded instance. Both arms use temperature 0.1 and reasoning off. The suite covers research, planning, writing and tool use, with three successive checkpoints and four withheld questions per case. For each round the compactor sees the current chunk and its own previous checkpoint. Grader data, future turns and probe answers stay outside its input.

The baseline uses the pinned native directive. The candidate uses Qode's instruction and quotation verification. The first-round evidence is byte-identical by default. Each later pair receives the same new turns. Add `--candidate-masking` in a separate trial to measure the complete candidate with repeated-read masking. Both arms receive the smaller of the specified generation cap and the space left by the larger estimated prompt. The complete framed checkpoint, including inherited evidence, must fit the common checkpoint cap. The pinned native meter estimates tokens. Raw provider usage is recorded when available.

Each checkpoint gets a verbatim phrase audit, then a fresh continuation scored by typed JSON fields. A second continuation allows automatic passages and up to two model-selected source reads in either arm. The ledger records source IDs, tool calls, provider calls, time to a correct answer, and per-call cache counters. `--replay` repeats each resume from identical initial input. Physical cache status remains unknown when the provider omits its counter.

The scores record groups attempted answers and exact scores by arm, retrieval setting, repeat and reported cache status. Report incomplete pairs and their omitted probes alongside these conditional scores. A final `end` record confirms that the post-run model identity matched. A changed or unverified identity invalidates the comparison. Transport failures preserve preceding entries.

Use `--fixtures PATH` with private held-out cases to test generalization. The included suite is public and synthetic. The comparison exercises the prompt, quotation validation and retrieval policy on fixed weights with synthetic session lineage. It does not exercise native journal replay or emergency archive recovery. [Fixture format](../../tests/fixtures/checkpoint_cases.json)
