# E05: explicit Coding tools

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
