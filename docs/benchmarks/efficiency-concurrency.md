# Native concurrency and slot-count comparison

Decision as of 2026-11-07: retain the compatibility-lock correction; do not change
the slot default from this screen. Both four and eight slots completed the
predetermined one/two/four-chat batches. The measured differences were small and
mixed, with one ordered block per setting. Longer-context capacity and lifecycle
gates remain open.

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
maximum. The remaining long-input test requires a larger verified physical pool.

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
