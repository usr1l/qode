# Deferred web development instructions

Measured 2026-11-07 with Qwen3.5-9B Q6_K, DeepSeek Harness 0.2.1-rc.5 and
actual Standard web sessions. Baseline `7c8d14e` was compared with isolated
candidate `79a211f`. Neither the user's running server nor its drafts were used.

The candidate replaces two exact, version-matched native development paragraphs
with short identity and safety guidance. The complete instructions become
available through `harness_development` discovery. Unrecognized sections remain
unchanged. Tool execution and native permissions retain their owners.

Both arms used logical context 16384, maximum output 2048, temperature 0.1 and
default reasoning. The same physical instance retained context 32768, one
checkpoint, GPU ratio 0.3, eight slots, unified Q8 KV and batches 512/128.
Each fresh private browser session first answered exact JSON, then inspected its
development instructions, then repeated the answer from the same conversation.
The strict grader checked the actual server origin, watcher command and two
development constraints. Timing waited for native turn completion, including
all model calls, rather than the first provider stop.

| Stage | Baseline seconds / requests | Candidate seconds / requests | Outcome |
| --- | ---: | ---: | --- |
| Exact greeting | 22.903 / 1 | 21.044 / 1 | Both passed |
| Development instructions | 39.093 / 1 | Unfinished / 7 started | Baseline passed; candidate interrupted |
| Repeat known answer | 19.987 / 1 | Not started | Baseline passed |

The candidate's greeting used 1879 input tokens instead of 2012, saving 133
tokens and 1.859 seconds in this single pair. Schema bytes increased from 2265
to 2287 because discovery gained a group. This small first-stage result does
not establish a general latency improvement.

The candidate successfully called `search_tools` and loaded the full instructions.
Every subsequent captured prompt contained the required procedure. It then
called a nonexistent skill and tried four unreadable or nonexistent document
paths. Root interrupted the observed discovery stall during the next model
request. This was an explicit owner stop, not a generation deadline, completed
wrong answer or resource-stop result. The incomplete duration is excluded from
completed-task comparisons. No third prompt or automatic retry was submitted.

Decision: reject `79a211f` and retain the existing web guidance. The candidate
did not complete the required development workflow; token savings alone do not
meet the retention gate. Only the first of three planned pairs was attempted;
the remaining four arms were not started after this stop. These observations
do not prove all forms of instruction deferral fail.

Both runs passed exact model-configuration and saved-byte cleanup checks. The
model was idle with no queued predictions or reservations. The owned native
servers exited on SIGTERM, and no owned browser or server remained. Earlier
controlled-provider checks passed both compositions of this browser fixture,
but scripted correctness did not predict the real model's discovery detour.

Private evidence: `~/outputs/qode-response-efficiency/harness_guidance_trials/`,
including `live32k-{baseline,candidate}-r1`, `live32k-review.json`,
`live32k-paired-order.json`, the candidate's explicit root-stop/cleanup records,
and `controlled-final-{baseline,candidate}-a`. Raw prompts and authenticated
browser URLs stay outside Git.
