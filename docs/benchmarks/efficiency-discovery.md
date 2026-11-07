# Discovery instructions and ranking

Measured 2026-11-06 using DeepSeek Harness 0.2.1-rc.5 and Qwen3.5-9B Q6_K.
Private evidence remains under `~/outputs/qode-response-efficiency/`.

## E06: minimal action guidance, retained

Baseline `3e3f955` and candidate `bc65425` differ only in two discovery sentences
plus their direct policy assertions. The sentences tell the agent to discover
missing editing tools with the query `edit files`, and missing shell capability
with `bash`. Tool schemas, admission, permissions, model settings and native
execution remain the same. This influences the model's action selection; it
does not control its internal reasoning or guarantee compliance.

The fresh read/edit/test comparison used three alternating-order pairs. Every
turn had logical context 16384, output allowance 2048, temperature 0.1 and default
reasoning. The shared model retained physical context 32768, one checkpoint,
GPU ratio 0.3, eight slots, unified Q8 KV and evaluation/physical batches 512/128.
Each task had to read both supplied files, fix only `calc.py`, run the real test
command and preserve the supplied test file. Independent assertions, native
tool-result evidence and the added file-scope audit determined success.

| Pair | Order | Baseline seconds / outcome / model requests | Guidance seconds / outcome / model requests |
| ---: | --- | --- | --- |
| 1 | Baseline, Guidance | 152.724 / native retrieval guard stopped / 6 | 136.996 / passed / 5 |
| 2 | Guidance, Baseline | 156.744 / passed / 6 | 150.695 / passed / 7 |
| 3 | Baseline, Guidance | 157.970 / passed / 7 | 143.706 / passed / 5 |

All three guidance turns passed. The two completed passing pairs saved 6.049 s
and 14.264 s, respectively, or 3.9% and 9.0%. The stopped baseline repeated a web
retrieval three times without editing; its duration is excluded from these
ratios. Root checked cleanup and explicitly continued the next planned arm.
No stopped turn was retried.

These gains fall below the preferred 20% task-time target. Retain the two
sentences as a small prompt clarification with measured savings on both completed
pairs, passing task checks and no new execution mechanism. This is modest evidence
from one repeated task, not a broad accuracy guarantee, a tail percentile or
proof that every turn becomes faster. Earlier exploratory guidance timings were
confounded by concurrent controlled checks and are not pooled with this block.
E24 must still check the combined behavior, including the explicit Coding preset.

Minimum sampled free RAM/VRAM were 3.750/1.923 GiB for baseline and 3.506/1.923 GiB
for guidance. Host activity was not isolated. No resource guard stopped a turn.
Cleanup verified the unchanged instance idle, zero queue/reservations and the
original saved-configuration hash. These were temporary loaded settings, not
new saved machine defaults.

Verification on the integration composition passed fourteen discovery checks
(thirteen native and one policy check), including actual terminal request
guidance, eager-mode exclusion, admission, resume/model changes and independent
chats. The actual Standard-web fixture also passed and checked the instructions
in its captured model request while retaining its settings/draft checks.
Default discovery found 384 tests: 294 passed and 90 were explicitly skipped.
Model-service behavior, Python compilation, Bash syntax and whitespace checks
passed. These use controlled providers; the table above contains real inference.

The retained source commit is `a3dad65`, an isolated cherry-pick of `bc65425`;
composition assertions are `a4578de`. Both are on the integration branch.
Evidence: `discovery_trials/guidance-read-edit-gpu03-{a,b}`,
`guidance-read-edit-gpu03-review.json`, and
`guidance-{native-controls,web-controls,default-suite}-a.log`.

## E07: aliases and typo correction, not retained

The ranking candidate `b67ca22` adds aliases and conservative unambiguous
single-name typo correction. Its parent `92ff703` already contains the separate
empty-skill filtering change. Comparing those two revisions isolates ranking;
comparing `b67ca22` directly with `3e3f955` would mix two changes.

A controlled native eager assembly captured the real registered schemas.
Removing the test-only echo tool and the empty skill loader yielded the 25-tool
inventory used by these lazy search implementations. A deterministic replay
then evaluated every executed `search_tools` query from the completed or
explicitly stopped synthetic catalog/discovery tasks, excluding the rejected
compact group layout. Seventeen executed searches used four distinct queries.
All baseline replay results matched their original native results, including
loaded groups and full match metadata. Candidate results were also identical
for all seventeen searches. Thus this ranking change would not remove a
discovery round from those recorded tasks.

The curated corpus does show better vocabulary coverage:

| Corpus | Existing lexical search | Aliases/typo candidate |
| --- | ---: | ---: |
| Development queries | 24/32 | 32/32 |
| Validation queries | 13/25 | 22/25 |
| Exact registered names | 25/25 | 25/25 |

Each development/validation set contains eight negative cases. Both algorithms
had zero development false positives and one validation false positive.
Validation cases were consulted during development, so this is not untouched
held-out evidence. Curated recall improvement does not establish faster real
tasks. The recorded failures instead involved selecting web/skill tools or
delaying discovery, before the search matcher could help.

Decision: do not retain the ranking candidate for the measured workload. The
actual query replay supplies no task-level improvement, and additional live
repetitions with identical deterministic search results would mainly measure
generation variation. This does not establish that aliases never help broader
queries. No BM25 runtime was added; the observed searches already found their
intended groups. The empty-skill change remains a separate E06 experiment.

Evidence: `discovery_trials/ranking-replay/`, including `capture.json`,
`native-catalog.json`, `observed-queries.json`, `results.json`,
`native-result-equivalence.json` and `curated-corpus.json`. Source hashes and
the original trial references are retained. No real inference, user history
access, model load or saved-setting mutation was needed for this replay.
