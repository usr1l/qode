# Combined efficiency verification, in progress

The frozen software comparison uses original dev e58bcf1 against integration
846fc06, with Q6 at physical 131072, GPU0.3, eight slots, one checkpoint,
unified Q8 GPU cache, flash attention and 512/128 batches. Logical context is
16384, output limit 2048, temperature 0.1 and native default reasoning. Saved
configuration bytes remain unchanged. These are interim results, not release
acceptance or a measured overall speedup.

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
Combined concurrency, remaining held-out pairs, required final checks, release
decision, dev merge and push are still outstanding.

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
automatic provider retry. Remaining work is the predeclared secondary Coding
comparison, combined concurrency, final serial checks and release decision.
