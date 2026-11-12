# Native concurrency and slot-count comparison

Decision as of 2026-11-07: retain the compatibility-lock correction; do not change
the slot default from this screen. Both four and eight slots completed the
predetermined one/two/four-chat batches. The measured differences were small and
mixed, with one ordered block per setting. Cache-placement and final resume/model-
switch gates remain open. The later 128K physical allocation completed the calibrated
16K-input one/two/four-chat block described below; format failures remain separate
from operational capacity.

## Fixed settings and scope

Both blocks used Qwen3.5 9B Q6_K, physical context 32768, GPU ratio 0.4, one
recurrent checkpoint, unified Q8 K/V, flash attention and evaluation/physical
batches 512/128. Exact SDK comparison found only maxParallelPredictions changed
between four and eight. Both used measurement revision 7a84fda, logical context
32768, output limit 2048, temperature 0.1 and default reasoning. Fresh private
native terminal sessions shared the normal model coordinator.

Read-only calibration targeted short and approximately 4096-token inputs. Actual
short inputs ranged from 1446 to 1451 tokens; padded inputs ranged from 4088 to
4108. Corresponding eight-slot inputs were one token shorter because private
workspace paths differed. Output counts also varied. There was no model retry,
generation deadline, saved-setting change or concurrent second model.

## Completed batch times

These are native batch completion times, not successful-task latency claims.
Every answer contained its own four expected values, but every original strict
JSON grade failed because the model added Markdown fences. The independent field
diagnostic does not replace those failures.

| Input | Simultaneous chats | Four slots, seconds | Eight slots, seconds |
| --- | ---: | ---: | ---: |
| Short | 1 | 40.826 | 41.157 |
| Short | 2 | 60.689 | 56.379 |
| Short | 4 | 99.256 | 102.379 |
| About 4K | 1 | 64.828 | 62.587 |
| About 4K | 2 | 81.578 | 75.509 |
| About 4K | 4 | 161.908 | 165.230 |

All 28 answers retained their own expected identity and three values, with no
foreign chat identity. Every batch completed operationally with the intended
one/two/four overlapping admitted requests, no forced cleanup and no resource
stop. Overlap includes prefill and server queue time; it is not proof that every
stream decoded simultaneously. Eight-slot differences ranged from 7.4% faster to
3.1% slower. One load block per setting, fixed order, output variation and shared
host activity prevent attributing these differences to slot count.

Sampled free RAM/VRAM minima were 4.412/1.990 GiB with four slots and 4.572/1.918
GiB with eight. The higher free RAM in the later eight-slot block illustrates
why host snapshots cannot establish incremental slot memory. Both cleanups
confirmed the exact same model for that block, idle status, zero queued work,
no unresolved reservations and unchanged saved configuration bytes.

Unified 32768 is one shared KV pool. These short/4K batches do not establish four
independent full 32K contexts, four 16K contexts plus output reserve, or a hardware
maximum. The long-input block below uses a larger verified physical pool.

## Long inputs at a 128K physical allocation

The later block changed physical context to 131072, with the other eight-slot
GPU-0.4 control settings unchanged. Exact SDK verification passed without
warnings. Backend initialization reported eight slots, n_ctx_slot 131072 and
unified cache enabled. Read-only native calibration measured 16478 input tokens;
four calibrated inputs plus their 2048-token output allowances fit the shared
pool at 74104 tokens. Each chat kept a logical budget of 32768.

| Simultaneous chats | Batch seconds | Minimum free RAM / VRAM, GiB | Operational completion |
| --- | ---: | ---: | --- |
| 1 | 126.574 | 5.889 / 0.667 | Yes |
| 2 | 257.563 | 5.703 / 0.667 | Yes |
| 4 | 497.630 | 4.941 / 0.667 | Yes |

All seven answers contained their own four expected values. All seven failed
the original strict JSON grade because of fences. Each used one provider
request; actual inputs ranged from 16467 to 16488 tokens as workspace and chat
identifiers varied. Peak overlapping admitted requests were one/two/four; this
includes queue and prefill time and does not establish simultaneous decoding.
Throughput remained near one answer per two minutes. This one ordered block
does not establish a throughput improvement from more concurrent long chats.

There were no resource stops, operational errors or forced cleanups. Backend
release metadata for all seven requests reported truncated=0. Final cleanup
confirmed the exact instance idle, zero queued work, zero reservations and
unchanged saved bytes. This demonstrates bounded four-chat capacity under the
observed host conditions, not four full 128K contexts or a reliability guarantee.
The narrow VRAM reserve remains a constraint. Cancellation and cache-placement
gates remain separate.

Evidence: e19/128k-long-input-plan.json, gpu04-128k-long-calibration-a and
gpu04-128k-long-live-a, including review.json, root-cleanup.json and the bounded
backend-capacity-final.json metadata excerpt.

The separate short four-chat cancellation block gpu04-128k-cancel-live-a
completed its operational checks in 84.287 seconds. Worker zero received an
explicit cancellation 4.697 seconds into the batch, two seconds after all four
requests were admitted. It exited 130. The other three completed with their own
four expected values and the same strict-format failures. No extra generation
retry, forced cleanup or resource stop occurred. Minimum free RAM/VRAM were
4.003/0.667 GiB. Final cleanup confirmed the exact instance idle, zero queued
predictions, zero reservations and unchanged saved bytes. Missing usage or an
absent final answer for the deliberately cancelled worker is not an accuracy
failure. Resume after cancellation remains an independent final integration gate.

## Unified versus separate cache

The separate-cache screen used the same Q6, GPU 0.4, physical context 32768,
four slots, one checkpoint, Q8 GPU cache, flash attention and 512/128 batches
as the earlier four-slot unified control. Only useUnifiedKvCache changed.
The load passed exact verification without warnings. Backend initialization
reported four slots, n_ctx_slot 32768 and kv_unified=false. Separate cache
therefore reserves per-slot capacity differently from the shared unified pool;
equal configured context values do not imply equal total cache allocation.

| Input | Chats | Unified seconds | Separate seconds |
| --- | ---: | ---: | ---: |
| Short | 1 | 40.826 | 37.196 |
| Short | 2 | 60.689 | 55.648 |
| Short | 4 | 99.256 | 122.949 |
| About 4K | 1 | 64.828 | 46.977 |
| About 4K | 2 | 81.578 | 107.124 |
| About 4K | 4 | 161.908 | 148.632 |

All fourteen separate-cache answers contained their own four fields, and all
failed strict JSON due to fences. All batches completed operationally with no
resource stop or forced cleanup. Sampled free RAM/VRAM minima were 4.963/0.892
GiB, versus 4.412/1.990 GiB in the earlier unified block. Host activity confounds
RAM differences; the separate allocation consistently left less VRAM.

These ordered blocks show mixed latency changes, including regressions at
short width four and 4K width two. Keep unified cache for the tested shared-pool
workload; no separate-cache default is accepted. This is not a claim that unified
cache is always faster or that the separate allocation cannot serve longer chats.
Final cleanup verified idle, zero queue/reservations and unchanged saved bytes.
Evidence: gpu04-separate4-calibration-a, gpu04-separate4-live-a, its review.json
and root-cleanup.json; hardware_trials/gpu04-separate4-load-a.

## Discovered admission race

An earlier four-slot block stopped before the second of two clients forwarded
its prompt. Both current clients briefly requested an exclusive compatibility
probe on an existing .frontend.lock file; one mistook the other for a legacy
interface. The incomplete two-client block is excluded from the table.

Fix 28fc915, merged into integration as 22f4476, changes only that probe to shared
locking. A real legacy owner's exclusive lock still rejects admission, and the
separate model-access lock still prevents mutations during inference. A
deterministic cross-process regression failed before and passed after the fix.
All six coordination checks and twelve installed native lifecycle checks passed.
Default discovery passed 295 tests with 90 optional skips on a serial rerun; an
initial unrelated setup cancellation timeout also passed in isolation. Native
checks covered headless streaming/resume/cancellation/denial and web startup.
The fresh real-model blocks above verify normal concurrent admission afterward.

## Evidence

Private root: ~/outputs/qode-response-efficiency/e19. Preserve
gpu04-slots4-live-a for the failed pre-fix attempt, gpu04-slots4-fixed-live-a and
gpu04-slots8-fixed-live-a for completed blocks, their calibration directories,
per-worker native metrics, original grades, review.json and root-cleanup.json.
gpu04-slot-comparison.json records the ordered comparison. The corresponding
load evidence is in hardware_trials/gpu04-four-slots-load-a and
hardware_trials/gpu04-eight-slots-fixed-load-a. Earlier GPU-0.3 measurements stay
separate in the experiment ledger; they are not pooled into this comparison.

## Final combined verification

The revised combined candidate subsequently completed four short and four
approximately 16K-input chats at the original GPU0.3/128K/eight-slot profile with
one temporary checkpoint. Batch times were 106.538 and 537.933 seconds. All eight
answers retained their own four fields without foreign chat identities; all
failed strict JSON through Markdown fences. No resource stop, coordination error
or forced cleanup occurred. Minimum sampled free RAM/VRAM was 4.014/1.223 GiB.
These are separate capacity observations, not a matched speed comparison with
the GPU0.4 blocks. The original zero-checkpoint profile was restored afterward.
See [the combined report](efficiency-combined.md) for calibrated inputs, limits,
restoration and evidence under e24/final-concurrency-a.
