# Combined efficiency verification, 2026-11-07

Retain explicit per-chat Coding tools, the measured preparation/polling/context
work reductions, the concurrent-admission lock fix and opt-in measurements.
Withdraw generic action guidance. General remains the default; the original
loaded model profile and saved configuration were preserved. Coding passed six
repetitions of one held-out repair, with 46.6% and 29.4% savings in the two fully
passing terminal pairs. No browser or overall-agent speedup is claimed.

The original comparison used dev e58bcf1 against withdrawn candidate 846fc06.
Revised live checks used 90dafb5. Final repository verification used be1f1ef,
whose runtime code is identical; it corrects only a stale test readiness literal
and adds reports. Software comparisons used Q6 at physical 131072, GPU0.3, eight
slots, one checkpoint, unified Q8 GPU cache, flash attention and 512/128 batches.
Logical context was 16384, output limit 2048, temperature 0.1 and native default
reasoning, except the separately documented concurrency budget. The sections
below retain historical attempts and failures alongside final decisions.

The original held-out graders and private file scope remain unchanged. Three
baseline/candidate pairs are planned per case and interface, with AB/BA/AB order
in terminal and BA/AB/BA in Standard web. The candidate remains fixed after a
failed result; explicit continuation advances to the next predeclared trial and
never retries that failed case. Only fully passing pairs receive speed credit.

## Completed terminal pairs

| Case | Baseline passes | Candidate passes | Candidate savings in fully passing pairs |
| --- | ---: | ---: | --- |
| Exact JSON | 3/3 | 2/3 | -18.2%, -17.0% |
| Held-out arithmetic | 3/3 | 3/3 | 20.9%, 9.0%, -7.6% |

The first candidate JSON answer added Markdown fences; it remains a strict
failure. The normalized initial wire payloads differed only in the two added
discovery-guidance sentences. This identifies the content difference but does
not establish a deterministic causal explanation for one sampled output.
The smaller preparation changes do not compensate for a failed quality grade.
Decision: withdraw the two general action-guidance sentences under the conservative
retention gate. Preserve their earlier repair gains as historical observations.
No output parser, prompt rewrite or grader relaxation is added. Explicit Coding
is a separate candidate. Root stopped only the old matrix controller before its
next submission; the current child completed normally and cleanup verified. Remaining fixed-candidate
cases are superseded by verification of the revised candidate.

The first baseline repair completed in 222.771 seconds and nine requests. The
independent file assertions passed, but its invalid skill lookup violated the
unchanged private scope, so the full task failed. It repeated reads, looked for
an editing skill, then discovered the tool bundle. Preserve the successful code
assertions separately from the failed full-task grade. The candidate's first repair passed in 236.388 seconds and seven requests. The
second repair pair passed both arms: baseline 208.717 seconds and candidate
167.857 seconds, each seven requests, a 19.6% candidate gain. The withdrawn
candidate therefore has both favorable repair evidence and an unfavorable JSON
gate. The old matrix stopped after trial 16; its third repair pair and web cases
were not run. They are not reported as passes or failures.

## Lifecycle and permission gates

One private native terminal session preserved its identity and original recall
code through admitted cancellation, resume, a checkpoint reload, Q6-to-Q8 model
switching and return to Q6. Completed recalls all passed; the interrupted worker
exited 130 with no forced cleanup. Final return recall was 42.800 seconds.
These different-profile lifecycle timings are not a matched speed comparison.
Cleanup verified idle status, zero queue/reservations and unchanged saved bytes.

A controlled real-browser check exercised native Standard web approvals in
General and Coding modes. Each read-only session denied an ordinary write,
allowed the exact escalated first write once, then required and rejected a
separate second approval. Only approved.txt existed afterward, with its exact
expected contents. The displayed policy stayed Read Only; the private scope
created no denial and did not replace native approval. Both catalog subcases
passed in 12.519 seconds total. They use a simulated provider, not LM Studio.

The first browser verification attempt failed closed: its selector expected a
filename in the approval panel, while the fixture supplied a generic reason.
No write was approved. The corrected fixture uses an explicit target in that
reason and independently checks the pending tool arguments before clicking.
This changed only the private verifier. Preserve the failed logs and original
scripts; no production approval behavior or live quality prompt changed.

## Private evidence

Root: ~/outputs/qode-response-efficiency/e24. combined-manifest-a.json pins both
checkouts. predeclared-plan.json and final-verification-plan.json retain the
protocol. combined-general-a/b/c contain ordered attempts, original grades,
wire payloads, native events, model signatures, memory samples and cleanup.
root-review-002.json and root-review-013.json explain explicit continuations.
review_matrix.py reads existing grades without redefining them.

native-lifecycle-a retains the six shared-session steps. web-approvals-a/b and
their logs retain both browser verification attempts. The private browser
scripts query only the isolated controlled service and owned synthetic files.
User browser servers, drafts, histories, weights and saved profiles are preserved.
Later sections record the remaining comparisons, concurrency, restoration and
final checks. Git remains authoritative for the merged and published revision.

## Revised candidate after guidance withdrawal

Commit 90dafb5 reverts only the additional generic guidance and its specific
assertions. Fourteen affected native discovery checks passed in 46.579 seconds.
The retained Coding choice and overhead/coordination changes remain independent.
The frozen revised worktree and combined-manifest-b.json pin this candidate.

Controlled actual compositions executed the same read/search/edit/read sequence
against original dev and the revised candidate. All five terminal request payloads
matched exactly, without normalization. Each native edit succeeded. All five web
payloads differed only in their private server origin and sampled wall-clock time;
every other field and character matched. Preserve the initial raw-equality failure
and the narrow environment-difference review. This is request-equivalence evidence,
not a model quality or latency benchmark. Evidence: general-wire-equivalence-a.

The revised General regression block used the original held-out cases once per
surface, unchanged scope and graders, the same model instance and no hardware
change. It makes no new General speedup claim.

| Surface | Case | Seconds | Requests | Original answer/file grade | Full grade |
| --- | --- | ---: | ---: | --- | --- |
| Terminal | Exact JSON | 24.705 | 1 | pass | pass |
| Terminal | Arithmetic | 56.584 | 1 | pass | pass |
| Terminal | Repair | 190.244 | 6 | pass | fail: invalid skill lookup |
| Standard web | Exact JSON | 25.117 | 1 | pass | pass |
| Standard web | Arithmetic | 51.876 | 1 | pass | pass |
| Standard web | Repair | 242.221 | 7 | pass | pass |

The terminal repair reproduces the baseline's invalid skill lookup; it remains a
failed full task despite correct code. Default model inputs have been restored,
not tuned to this fixture. All six valid attempts completed and verified identical
load settings, idle/zero queue/reservations and unchanged saved configuration.

The first live web attempt was invalid as a benchmark: Puppeteer type treated
newlines as Enter keys and submitted the intended prompt as two separate messages.
Neither captured request contained the full prompt. Its first answer was valid
JSON, but the driver's timing-boundary check stopped the extra turn. Preserve it
as incomplete verification, without task-time or model-quality credit. The private
driver now uses pinned Puppeteer 25.16.0 sendCharacter (Input.insertText), checks
complete composer text, and presses Enter exactly once. The initial attempted
API name was unsupported; its controlled failures occurred before submission.
The corrected controlled native web test verified the exact multiline prompt in
one turn plus scope behavior in 6.693 seconds. No production code or quality
prompt changed. Earlier E09 live web prompts were single-line and unaffected.

Evidence: revised-general-live-a/b/c, root-review-003.json, root-review-004.json,
controlled-web-multiline-a/b/c.log and archived private driver revisions. The
corrected case is a separately recorded explicit verification attempt, not an
automatic provider retry. Subsequent sections record the secondary Coding
comparison, combined concurrency and final serial checks.

## Revised Coding comparison

All twelve planned attempts ran against the fixed revisions and model above.
Each interface repeated the same held-out repair three times, with the original
counterbalanced order, independent file assertions and unchanged private scope.
Coding passed all six attempts. These are six repetitions of one task, not six
distinct repairs or a general accuracy guarantee.

| Surface / repetition | General baseline seconds / requests | Baseline outcome | Coding seconds / requests | Passing-pair savings |
| --- | --- | --- | --- | --- |
| Terminal 1 | 235.815 / 7 | pass | 125.895 / 5 | 46.6% |
| Terminal 2 | unavailable / 12 | owner-stopped repetition | 119.848 / 5 | unavailable |
| Terminal 3 | 148.027 / 5 | pass | 104.521 / 4 | 29.4% |
| Standard web 1 | unavailable / 8 | owner-stopped denied web attempts | 97.150 / 4 | unavailable |
| Standard web 2 | unavailable / 6 | owner-stopped repeated reads | 108.218 / 4 | unavailable |
| Standard web 3 | 222.672 / 7 | file assertions pass; invalid skill lookup fails scope | 95.663 / 4 | unavailable |

The three stopped baselines retain incomplete grades and no completion time.
Root interrupted only the exact owned trial controller after observing nine
unchanged reads plus an out-of-scope web attempt in terminal, repeated denied web
access in the first browser baseline, and five unchanged reads in the second.
These were explicit behavioral stops, not elapsed deadlines or automatic retries.
Each continuation advanced to the next predeclared attempt. The last browser
baseline completed normally; its correct file does not erase its scope violation.
There is no fully passing browser pair and therefore no browser speedup claim.

All twelve attempts verified unchanged physical settings and saved configuration,
idle/zero queue/reservations and no forced cleanup or resource stop. Minimum sampled
free RAM/VRAM across the comparison were 4.708/1.225 GiB. Host RAM varied between
attempts; identical settings do not imply identical machine load. The two passing
terminal pairs saved 109.920 and 43.505 seconds. Their summed provider input/output
tokens were 22892/1414 versus 18855/723, and 16435/812 versus 15098/585. These are
reported logical token totals, not newly evaluated or cached-token measurements.

Retain E05 as the explicit per-chat Coding option, with General unchanged as the
default. The separate controlled terminal/web checks cover persistence, drafts,
discovery and native permissions. Do not extrapolate these repair timings to
other tasks, different hardware profiles or hosted Codex.

Evidence: e24/revised-coding-live-a/b/c/d and revised-coding-review.json. Original
grades, interrupted outputs, owner-stop/review records and cleanup observations
remain private alongside the fixed baseline and candidate worktrees.

## Final four-chat capacity check

Frozen revised candidate 90dafb5 used the same physical profile, General catalog,
native default reasoning and temperature 0.1. Each chat had a separate native
session, logical context 32768 and output limit 2048. Read-only native capture and
SDK tokenization calibrated short/long inputs to 1425/16467 tokens before execution.
The unchanged fixtures contain a unique chat ID and values near the beginning,
middle and end. The live monitor retained a 3.5 GiB RAM and 0.5 GiB VRAM reserve.

| Four simultaneous chats | Actual input tokens per chat | Batch seconds | All four values correct in each chat | Strict JSON passes | Minimum free RAM / VRAM GiB |
| --- | --- | ---: | --- | ---: | --- |
| Short | 1436-1440 | 106.538 | 4/4 chats | 0/4 | 4.256 / 1.223 |
| Approximately 16K | 16454-16475 | 537.933 | 4/4 chats | 0/4 | 4.014 / 1.223 |

Both batches completed operationally with four overlapping admitted requests,
no foreign chat identity, resource stop, coordination error or forced cleanup.
Each response contained its own four correct values but added Markdown fences;
the original strict JSON grades therefore remain failures. This reproduces the
earlier model-format limitation and does not justify changing the grader.

Final SDK state was idle with zero queue/reservations, identical load settings
and unchanged saved configuration. The shared physical pool is 131072 tokens;
these inputs do not prove four independently full 128K windows, arbitrary-output
capacity, native web concurrency, or a latency gain over another hardware profile.
Reactive sampled reserves are not allocation guarantees. Evidence:
e24/final-concurrency-calibration-a and final-concurrency-a, including review.json.

## Original model restoration

The final original restoration changed only contextCheckpoints from one back to
zero. After explicit unload, the original Q6 profile passed preflight without
warnings and loaded through normal exclusive coordination. Exact SDK comparison
against e01/original.json found no differences. Saved configuration bytes remained
unchanged. No experimental machine default was adopted.

A subsequent native terminal exact-output fixture passed in one request, 19.674
seconds, with the original profile and verified idle/zero queue/reservations after
cleanup. It is a post-restoration generation check, not another paired speed trial.
Evidence: e24/final-original-restoration-a and final-restoration-smoke-a.

## Final regression checks

The first serial run passed Python compilation, default discovery (388 tests,
50 expected opt-in skips), model-service JavaScript behavior, both shell syntax
checks and whitespace. Full native/browser discovery ran 388 tests in 251.155
seconds with two failures: an intermittent setup-cancellation timeout and an
outdated full-screen readiness assertion. All other 386 checks passed. Preserve
the failed full-suite log rather than replacing it with later results.

Both targeted tests were then run on original dev and the revised candidate.
Setup cancellation passed in each. Readiness failed identically because the
test expected "Browser interface ready." while unchanged production code displays
"Web interface ready." A private diagnostic captured the ready service state,
live terminal and actual displayed text before normal owned cleanup. Correcting
only that test literal made both focused checks pass in 2.703 seconds. No timeout,
production behavior, model fixture or quality grader changed. Evidence:
final-checks-a, final-targeted-a/b and readiness-diagnosis-a.

The final full native/browser run on be1f1ef ran 388 tests in 223.461 seconds;
386 passed and two errored. Readiness now passed. The remaining errors were the
same setup-cancellation timeout and a browser snapshot taken during navigation
that received a JavaScript-world mismatch from Chrome. Both paths and their tests
are byte-identical to original dev. A fixed five repetitions of both checks per
revision then reproduced each error in baseline: eight of ten baseline checks
passed, versus ten of ten candidate checks. Every result is retained in
final-checks-b and final-isolation-a. These checks use controlled providers and
temporary browser profiles, not LM Studio. Both final-suite runners removed only
their owned dependency links afterward.

Tested environment: Python 3.13.1, Linux Node 22.20.0, private DeepSeek
0.2.1-rc.5, LM Studio SDK 2.0.0 and Puppeteer 25.16.0. Live inference ran on
Windows LM Studio from WSL2; these results do not establish native Linux GPU support.

## Release decision and remaining limits

Close E24 with the retained subset above. All change-specific controlled and live
Coding gates passed; baseline General instructions and the original physical
profile remain intact. The full repository suite is not green: the two confirmed
pre-existing intermittent setup/browser errors remain follow-up work. Do not
convert their isolated passes into a claim that either full run passed. The
stale readiness assertion is the only final verification correction.

General can still choose invalid tools or repeat reads. Exact JSON formatting
remains unreliable in the concurrent extraction fixture. Six repetitions of one
repair and small earlier task sets establish limited measured gains, not universal
accuracy, tail latency, four full context windows, or equivalence to hosted Codex.
No rejected runtime prototype or experimental machine default is enabled.
