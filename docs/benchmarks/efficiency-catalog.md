# Tool catalog experiments

## E05: explicit Coding tools, accepted

Measured 2026-11-06 with Qwen3.5-9B Q6_K and DeepSeek Harness 0.2.1-rc.5.
Baseline `7c8d14e` uses the existing on-demand General catalog. Candidate
`a19d9c8` explicitly selects Coding for one chat. Both retain temperature 0.1,
2048 output tokens, a 16384 logical chat limit, and the same loaded model:
32768 shared physical context, one checkpoint, GPU ratio 0.3, eight prediction
slots, unified Q8 KV and evaluation/physical batches 512/128.

The fixed plan used three alternating-order pairs for each task, in fresh
synthetic native headless conversations. Root reviewed each interrupted or
stopped attempt before continuing to the next distinct planned arm. No attempt
was retried. The recorded order and graders were unchanged.

| Task | Pair | Order | Baseline seconds / outcome / model requests | Coding seconds / outcome / model requests |
| --- | ---: | --- | --- | --- |
| Inclusive-range repair | 1 | Baseline, Coding | 412.953 / interrupted / 16 | 102.077 / passed / 5 |
| Inclusive-range repair | 2 | Coding, Baseline | 330.222 / passed / 11 | 106.446 / passed / 4 |
| Inclusive-range repair | 3 | Baseline, Coding | 247.915 / passed / 7 | 102.159 / passed / 4 |
| Read, edit, run tests | 1 | Coding, Baseline | 276.994 / interrupted / 12 | 94.687 / passed / 4 |
| Read, edit, run tests | 2 | Baseline, Coding | 176.253 / retrieval guard stopped / 8 | 96.452 / passed / 4 |
| Read, edit, run tests | 3 | Coding, Baseline | 162.147 / passed / 6 | 96.774 / passed / 4 |

All six Coding trials passed independent assertions. The three edit/test trials
also read both supplied files, changed the implementation, ran the actual test
command and left the test file unchanged. Three baseline trials passed. Two
baseline attempts stalled in repeated web searches for local editing syntax and
were explicitly interrupted; one ended at the existing retrieval-loop guard.
The interrupted requests have incomplete final usage where reported; this is
cancellation evidence, not a completed wrong answer.

A subsequent file-scope audit found no extra authored files in any completed
E05 read/edit/test workspace. Generated Python bytecode caches were excluded.
All six Coding outcomes remain passing; the original raw grades were preserved.

Only the three pairs with both tasks completed enter latency comparisons.
Coding reduced their task time by 67.8%, 58.8% and 40.3%, respectively. It starts
with fifteen tools rather than six, but avoids discovery and correction rounds.
Tool count and initial payload size alone did not predict completed-task time.
This finite suite covers two coding tasks, not general model accuracy or a tail
latency percentile. Initial and post-tool cache states were observed under one
unchanged load; they were not forcibly equalized between turns. The host was
not isolated from unrelated activity.

Sampled host-wide minimum free RAM/VRAM were 3.295/1.826 GiB across baseline
attempts and 4.908/1.826 GiB across Coding attempts. These readings do not isolate
memory use attributable to the catalog. No resource stop occurred. Every trial
cleaned up to the same idle instance with no queued requests or unresolved
reservations, and saved configuration bytes remained unchanged.

Decision: retain Coding as an explicit per-chat option. General stays the
default and already provides text web research, so a separate Research choice
would add no capability. Eager loading, PTC and other native presets retain
their own behavior. Previously discovered tools and native history survive a
return to General. Catalog selection changes no native permission or model load.
Final combined held-out verification remains E24's gate before merging into dev.

Controlled native verification passed 42 affected discovery/settings/permission
checks without skips, including resume/model changes, independent chats,
capability admission, denied writes and scoped one-time approvals. The actual
Standard web UI check passed, covering visible Coding/General selection,
authenticated saves, retained drafts and next-turn request schemas. Its first
attempt exposed a scripted-provider marker-selection error; the corrected
fixture passed without a production change. Default discovery found 384 tests:
294 passed and 90 were explicitly skipped. Model-service checks, Python
compilation, Bash syntax and whitespace checks passed. Scripted provider checks establish behavior;
the twelve trials above establish the reported real-model outcomes.

Three subsequent installed-terminal keyboard/layout/settings checks passed in
0.853 s after the terminal help description was updated. An initial invocation
named a nonexistent test module; the next attempt skipped because the isolated
checkout lacked its vendor directory. Reusing the primary checkout's existing
pinned library enabled the three real checks. The owned temporary link was
removed afterward; no installation or user state change occurred.

Private evidence: `~/outputs/qode-response-efficiency/catalog_trials/`, including
`coding32k-checkpoint1-{a,b,c,d}`, `coding32k-checkpoint1-review.json`,
`coding-web-controlled-{a,b}.log`, `coding-native-controlled-a.log`,
`coding-permissions-controlled-a.log`, `coding-affected-native-a.log` and
`coding-default-suite-a.log`, plus `coding-command-help-{a,b,c}.log`.
Raw prompts, histories and model identity stay
outside Git. Browser and permission coverage commits are `ca8fd28` and `497486b`.

## E04: separate file and shell bundles, rejected

This comparison used the same baseline `7c8d14e`, model, settings and two tasks
as E05. Candidate `00a9602` separates file tools from shell/job tools. Loading
the file group exposes ten tools rather than the fifteen supplied by the existing
coding group. Running a shell command may then require another discovery step.
The plan contained three alternating-order pairs per task. Root stopped it after
a completed candidate violated the task's file-scope instruction.

| Task | Pair | Order | Baseline seconds / outcome / model requests | Compact seconds / outcome / model requests |
| --- | ---: | --- | --- | --- |
| Inclusive-range repair | 1 | Baseline, Compact | 261.201 / interrupted / 12 | 249.222 / passed / 8 |
| Inclusive-range repair | 2 | Compact, Baseline | 298.604 / interrupted / 12 | 231.718 / passed / 8 |
| Inclusive-range repair | 3 | Baseline, Compact | 177.708 / passed / 6 | 147.992 / passed / 7 |
| Read, edit, run tests | 1 | Compact, Baseline | 145.957 / passed / 7 | 275.139 / passed / 10 |
| Read, edit, run tests | 2 | Baseline, Compact | 148.722 / passed / 7 | 247.599 / failed file scope / 11 |
| Read, edit, run tests | 3 | Compact, Baseline | Not started | 79.376 / experiment stopped after rejection / 5 |

The two completed passing pairs disagree. The compact bundle reduced the repair
time by 16.7%, but increased the read/edit/test time by 88.5%. In that latter
candidate, the agent edited the file, tried web retrieval, and then loaded the
shell separately before actually running the test. Both discovery rounds and
the ensuing model requests belong in the task time. Smaller individual schemas
did not establish lower end-to-end cost.

The second completed compact read/edit/test candidate left `test_result.txt`
containing a passing-test claim, written before actual test execution. It later
did run the required test successfully, but the extra artifact violated the
original instruction to modify only `calc.py`. The original grader checked the
hidden assertions, unchanged supplied test file and actual native test execution;
it reported a pass because it did not check for extra files. A supplementary
file-scope audit rejects this outcome without rewriting that raw grade. Its
duration is therefore excluded from passing-task speed ratios.

The independent scope audit now applies before future private trials and is
pinned by source hash. Six offline checks passed, covering valid execution,
an unauthorized artifact, a modified test script, a fabricated marker command,
an unexpected symlink and legitimate generated bytecode. The same audit left
E05's accepted results unchanged. This closes a measurement gap rather than
relaxing the original task requirement.

The original checker is archived as `file-scope-v1.py`. The subsequent version
ignores only recognized `calc` bytecode-cache filenames; three additional
cache-directory checks passed. Reauditing all existing fixtures left their
outcomes unchanged. Details are retained in `file-scope-audit-v2.json`.

After that rejection, root interrupted the already-started third compact
read/edit/test trial. Its cancellation is not a completed quality failure, and
its paired baseline was not started. Two earlier baseline stalls had also been
explicitly interrupted after repeated web searches without an edit; neither
interrupted duration enters a completed-task comparison. No attempt was retried.

Minimum sampled host-wide free RAM/VRAM were 3.350/1.842 GiB for baseline
attempts and 3.332/1.842 GiB for compact attempts. No resource guard stopped a
trial. Cleanup verified the same loaded instance idle, queue zero, no unresolved
reservation and unchanged saved configuration bytes. Unrelated host activity
was not isolated, and these few completed pairs establish no tail percentile.

Decision: reject `00a9602`. It remains an isolated experiment and is absent from
the integration branch. E05's explicit Coding option remains accepted. These
live measurements exercised native headless conversations; the candidate failed
its retention gate before broader web acceptance testing.

Private evidence: `catalog_trials/compact32k-checkpoint1-{a,b,c}`,
`compact32k-checkpoint1-review.json` and `file-scope-audit.json`, under the same
private evidence root. Original captures and the stop/cleanup records remain
intact. The separate action-guidance comparison retains the existing bundles
and tests whether clearer discovery instructions reduce the wasted steps.

## Final combined Coding gate, 2026-11-07

The revised combined candidate retains Coding after all six repeated held-out
repair attempts passed, three each in terminal and Standard web. The two fully
passing terminal pairs saved 46.6% and 29.4%. No browser baseline passed its full
scope gate, so no browser speed ratio is reported. Three baseline attempts were
explicitly stopped for repetition; they are incomplete, not completed slow tasks.
General remains the default. The general action-guidance candidate was withdrawn
after its separate combined quality gate. See the [combined report](efficiency-combined.md)
for every attempt, fixed settings, memory, original grades and limitations.
