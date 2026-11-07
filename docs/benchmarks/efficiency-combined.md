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
