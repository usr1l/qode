# Context, concurrency and agent controls: accepted work checklist

Accepted in chat on 2026-11-14. Starting release: 8c78df2.

## Resume contract

Before and after every context compaction, return to the user messages that set
this goal and review this complete checklist. Preserve its scope. Record actual
evidence, completed commits and outstanding work here; do not equate a passing
subset with completion. The final deliverable is a detailed report covering every
recommendation, every eligible model, rejected configurations and remaining limits.

User objective: "return to and review these points in the chat every time you
need to compact context, so you don't forget. we will go with your reasoned
recommendations, test each one, commit when acceptabe, and return to me with the
finals results, give me deatiled report".

## Requirements and evidence gates

1. Ordinary tool policy: one normal agent experience with read/search/edit/command
   tools available immediately, optional groups discovered on demand, explicit
   advanced overrides and unchanged native permissions. Preserve existing chats
   and explicit selections. Compare against the previous General/Coding behavior
   on mixed tasks, including tool error recovery and real scoped coding tests.
   Automatic tool selection must not switch models or grant permissions.
2. Reasoning controls: expose actual model capabilities, distinguish provider
   default from adaptive task selection, keep reasoning independent from tools,
   delegation and concurrency. Explain model-specific caps and total output room.
   Preserve per-chat and per-model settings, validation and both interfaces.
   Verify supported, unsupported, resumed and changed-model behavior.
3. Context/concurrency presentation: distinguish shared physical allocation,
   per-chat logical budget, active predictions and queued requests. Display only
   observed/verified capacity as such; do not infer full per-chat context from a
   single configured number. Preserve native compaction, writer leases, pending
   calls, cancellation and history ownership. Investigate exact citation loss.
4. Diagnostics: keep numerical collection bounded and ordinarily collapsed.
   Distinguish client timing, waiting and processing only where direct evidence
   supports it; never infer backend prefill/decode or processing from arrival order.
   Show unknown accounting honestly. Retain explicit private exports and parity.
5. Evaluation: retain independent dimensions for correctness, formatting,
   permissions, completion and infrastructure. Add a dedicated capacity-testing
   layer with allocation screening, actual overlap verification, long-input
   quality/isolation checks and versioned private records. Keep ordinary quick
   verification and explicit capability evaluation intact. No automatic model
   load/profile change in ordinary agent or evaluator use.
6. Skill preflight: retain read-only prerequisite checks, native registry rules,
   explicit coverage and limits. Verify discovery communicates prerequisite
   results without turning a check into execution or a permission grant.
7. Test all six requested language-model descriptors/presets, excluding Qwen3.8
   Q5 and the embedding model. Fresh metadata confirms five base-weight variants:
   both 27B Q4 names reference the same GGUF. Refresh inventory before execution:
   - qwen3.5-9b@bf16
   - qwen3.5-9b@q6_k
   - qwen3.5-9b@q8_k_xl
   - qwen3.8-9b-distill
   - qwen3.8-27b@q4_k_m
   - harnessbench20261023/qwen38-27b-ud-q4-medium
8. Target usable 131072 to 262144 context tokens per active chat, including output
   reservations, with at least two active predictions and four preferred. Find
   the useful context frontier separately for two and four requests; one request
   is a reference. Test intermediate windows where necessary. 32768 is below the
   user's production target; report lower limits rather than silently substituting.
9. A load or short prompt does not establish full-window capacity. For viable
   allocations test near-full distinct concurrent inputs, sustained generation,
   mixed short/long work, corrected facts/citations and cross-chat isolation.
   Require backend active-slot/per-request evidence for genuine overlap; submitted
   requests and queue counts alone do not prove it. Keep fixed-configuration
   scaling separate from independently tuned best configurations.
10. Record actual model/runtime/settings, token accounting basis, memory minima,
    per-request latency and total throughput, correctness and cancellation or
    failure causes. Use deterministic fixtures and independent graders. Preserve
    failed reports. Default tests stay offline and use temporary state/providers.
11. Operator model switches for this explicitly authorized benchmark are allowed;
    ordinary product behavior remains explicit. Only root runs real inference or
    changes loaded models. Separate model trials, allowing concurrency solely
    within the intentionally measured cell. Maintain 2 GiB free host RAM and
    512 MiB free VRAM floors; confirm uncertain outcomes before another trial.
    Preserve saved configuration and restore the initial loaded settings safely.
12. Use isolated feature worktrees, one owner for shared integration, focused
    commits after verification, required repository checks and applicable native
    terminal/web/browser checks. Preserve unrelated edits, dependency symlinks,
    paused scripts, user runtime, interfaces, drafts, histories and weights.
    Previous authorization permits dev/main release by normal merge and PR;
    verify actual remote reachability and report commits/PRs separately from tests.

## Final finite campaign cutoff, 2026-11-14

All twelve requirements were reviewed against code and completed checks. The
[final report](benchmarks/context-concurrency-final-2026-11-14.md) and
[published ledger](benchmarks/context-concurrency-2026-11-14-attempts.csv) supersede
older pending-trial notes below. Remaining target-window, four-request, quality
and supported-image limits are explicit measured failures or unverified safety
omissions, not absolute hardware maxima. No further automatic sweep is queued.

Q6/distill completed physical 256K/two and Q8 128K/two; strict citations still
failed and no complete four-request suite qualified. Standard 27B and Medium
passed strict 128K/one short work; standard near-full preparation hit RAM before
any model admission. BF16's final 128K/one load hit RAM before inference. Normal
recovery settled every current operation; historical unknown reports stay intact.
Q6 native pressure at 32K/128K/256K completed durable compaction with original
quality failures and unchanged policy defaults. The saved Coding edit regrade
passed independent tests, giving Coding 2/3 versus Auto/General 1/3 in one sample.

Required checks at 3db985a: 605 discovered, 512 active passes, 93 opt-in skips,
60.725 seconds; compilation/Node/Bash/whitespace passed. Both affected native
scoped-edit regressions passed in 5.068 seconds. Unchanged composition coverage
remains 43 native and 3 browser checks at its recorded checkpoint. The original
Q8 physical 32K/one was restored with all 30 SDK fields equal, idle/queue zero,
no reservations and original preservation
hashes. No benchmark profile was saved. Normal dev-to-main release preserves
existing history; actual release and merge identity are recorded in its PR.

The following entries preserve intermediate evidence and checkpoint-specific
verification; references to pending work describe their original checkpoint.

## Ownership and current state

- Root owns this checklist, shared CLI/launch/context/diagnostics integration,
  live model coordination, final report and release.
- Tool-policy agent owns its catalog/settings projection and tests in a separate
  worktree. Reasoning agent owns capability-aware presentation and tests in its
  worktree. Capacity agent owns the dedicated capacity runner, records and tests.
- Primary checkout stays on main with its existing clock-test edit and paused
  scripts/dev_runtime excluded. Existing linked worktrees remain untouched.
- Baseline captured privately: Qwen3.5 9B Q8_K_XL, physical 32768, one slot,
  idle and no reservations. Exact SDK load configuration and saved configuration
  bytes are backed up for final restoration.
- Reasoning changes committed as 39791ec and integrated: 36 focused unit checks,
  two controlled native wire/resume/model-change checks, one authenticated browser
  flow passed. Dynamic budget limits preserve answer/tool output allowance.
- Auto changes committed as 9a51659 and integrated: 18 focused units, 18 controlled
  native discovery cases, a scoped edit with frozen tests under all three policies,
  and the authenticated browser fixture passed. Legacy chat migration is covered.
- Root terminal/web integration adds Advanced overrides, authenticated read-only
  tool status and safe reset, explicit configured capacity versus unmeasured
  activity, and honest waiting/processing coverage. Terminal inspection and the
  combined native browser flow passed (browser 25.365 seconds), plus focused unit
  checks. One initial test invocation used a nonexistent class name; the correct
  browser test was then run and passed. This was an invocation error, not a product
  failure, and the original log remains preserved.
- Operator allocation screen completed 576 read-only estimates. Q6 128K/two with
  separate caches crossed the VRAM floor at GPU ratios .35 and .25; normal cleanup
  confirmed both instances absent. GPU ratio .16 loaded and verified, with minima
  3.42 GiB host RAM and 1.52 GiB VRAM. Disk backend logs explicitly confirm two
  131072-token slots. This proves allocation only; concurrent long inputs have not
  run. Native pipeline tests use an isolated freshly reproduced pinned runtime.
- Native scoped tests exposed a grader defect: clean bash exit zero omits the
  exit-zero marker the evaluator expected. Correction 88b1de3 is integrated;
  focused regressions and a real controlled native scoped edit with independent
  frozen tests passed. Grader suite is now 4; old reports remain unchanged.
- Capacity layer 04d6e13 and explicit reasoning selection 7e01075 are integrated.
  Twenty-nine offline capacity checks passed on the latter. The CLI exposes
  explicit planning/live execution and reasoning selection without model loading.
- Skill discovery 76b5e2f is integrated with terminal CLI/native command wiring.
  Controlled native and browser checks passed before two review fixes: declare
  command service readiness and clear stale web check results on discovery.
  Affected checks are being repeated after those fixes.
- First Q6 128K/two short trial completed with HTTP 200 on both requests, empty
  reservations and unchanged saved configuration. Both used all 2048 output
  tokens for reasoning, with no final answer: completion/correctness/formatting
  failed. Inputs were only 647/632 tokens. Backend evidence certified two active
  slots, 391.848 backend seconds of overlap and no external activity. Memory
  minima were 4.805 GiB RAM and 1.453 GiB VRAM. Client and backend clocks disagree;
  their durations remain separate. This is no full-context quality result.
- Initial full default discovery exposed four stale Auto/Advanced expectations;
  updated expectations passed fresh discovery: 554 tests, 462 passes, 92 opt-in
  skips, zero failures/errors, 56.951 seconds. Required compile/Node/Bash/whitespace
  checks passed. Root integration checkpoint ce9834b records skill wiring/docs;
  subsequent fixture-v2 fix c72001b passed 32 capacity units and is integrated.
- First Q6 near-full/two trial completed: 127440/127404 reported prompt tokens,
  two backend occupied slots with actual generation/prefill interleaving,
  605.013 backend seconds overlap and 771.123 client seconds case duration.
  All markers, corrections, test/authorization constraints and source locator
  content survived; citations added the same incorrect `Source ` prefix observed
  in the short v2 case. Strict correctness failed; all other dimensions passed.
  Minima: 4.068 GiB RAM, 1.412 GiB VRAM. Idle/queue zero/reservations empty and
  saved configuration/source preservation were verified. This confirms physical
  near-full 128K/two execution, not a strict task pass or native-agent quality.
- Same-allocation one-request follow-up crossed the RAM floor at 723804160 bytes
  after a completed pair. The guard canceled; backend idle/queue zero then allowed
  normal ModelOperations reconciliation of its dead owner's unknown reservation
  and unload. Free RAM recovered to 15934267392 bytes, no loaded instances or
  reservations, saved configuration unchanged. The original temporary options
  omitted baseline keepModelInMemory=false/cache-ram0, so SDK defaults had
  retention true and cache override disabled. The old allocation is not a stable
  accepted profile. A corrected explicit cache0/retention-off/checkpoint0 candidate
  is loading; repeated long-input stability and references must be rerun.
- Corrected cache0/retention-off/checkpoint0 Q6 completed a one-request reference
  (127406 input, 354.245 client seconds) and a two-request near-full pair
  (127432/127441 inputs, 736.419 client seconds), with safe resource minima and
  normal idle/empty-reservation cleanup. The citation prefix remains the sole
  strict incorrect field; physical coverage is separate from that task failure.
- Review fixes committed 27d0222 and 32a4bae are integrated: verified reports need
  numerical overlap/memory consistency, exact fixture-index coverage and no
  unsafe outcome flags. Callback errors preserve completed evidence, checkpoint
  instrumentation failure and stop later workloads. Latest focused suite: 37
  tests passed. Controlled native compaction baseline/candidate round trips and
  an altered-instruction fail-closed check passed; no real native comparison yet.
- The user freed host resources during screening. The new unloaded baseline was
  19.219 GiB RAM and 7.295 GiB VRAM, versus the original 14.529/6.996 GiB.
  The earlier batch was explicitly superseded; its results remain separate.
  The new requested-label short screen finished. Q6 and distill completed short
  pairs; initial Q8, BF16 and Medium-27B placements crossed a reactive memory
  floor. Both requested 27B labels resolved to the same Medium descriptor.
  These rejected placements do not establish model capacity limits. Normal
  cancellation/recovery state was checked before each explicit advancement.
  Screening is not full occupancy; reactive cancellation can overshoot a floor.
- A balanced BF16 256K/two allocation was rejected by the unchanged backend
  resource guardrail before inference (estimated 36.76 GB). This is distinct from
  an observed allocation or full-window failure. Additional balanced placement
  tests remain pending. Saved configuration bytes still match the baseline.
- Controlled native warm-session composition passed with two isolated sessions,
  generated assistant replay and follow-ups, using simulated provider responses.
  An initial test-waiter race was corrected only in the private test. No real
  cache-reuse performance claim follows. Historical matched checkpoint0/1 trials
  support using checkpoint1 for balanced candidates and labeling checkpoint0 as
  a memory rescue.
- BF16 .75 hybrid/CPU q4 KV/CPU projector/32 CPU FFNs at 128K/two fitted with
  mmap disabled. Native cold/follow-up comparison at 128/128 batches passed all
  eight turns across checkpoint0/1; only the four follow-ups graded the retention
  fields, while cold turns checked the archive-status response. Checkpoint1
  follow-ups took 24.059/23.804 client seconds versus checkpoint0's
  159.068/224.571; direct backend prompt work was 200/196 versus 12632/12634
  tokens. Samples are about 12.6K, not full-window proof.
- Q6 and distill CPU25 completed all seven 256K/two physical stages: short,
  near-full, sustained, asymmetric and three same-allocation one-request
  references. Near-full inputs were 254872/254860 and 254868/254872 respectively.
  Strict citation failures remain; distill sustained also failed formatting.
  No observed foreign markers appeared. These are not native-agent quality passes.
- Q8 256K/two remains unverified after a streaming error and resource-floor
  rejections. Exact-instance idle/queue-zero reconciliation and normal unload
  preserved uncertain outcomes and restored resources before another trial.
- The 27B 256K/two load crossed RAM severely. Its requested standard descriptor
  actually resolved UD-Q4-Medium through a saved preset. The audit found seven
  redirected load attempts, none with inference. Both Q4 descriptors share one
  base-weight file, confirmed by fresh SDK metadata and the native preset base.
  Earlier exact-standard-descriptor coverage remained absent. Private benchmark-only
  exact-key guards correct this without changing
  ordinary presets or saved configuration. Original artifacts remain immutable.
- The interrupted balanced-frontier-1 is explicitly superseded after verified
  SDK/REST absence, no reservations and recovered floors. Remaining heavy models
  start at 128K/two with smaller batches; expansion requires actual headroom.
  Four requests and higher one-slot frontiers remain pending.
- Integration ea61efb merged GPU alias verification, provider error detection and
  truthful unverified-isolation aggregation. Fresh default discovery passed 573
  tests (481 active, 92 opt-in skips), 60.994 seconds. The first run's setup-cancel
  timeout and successful isolated/full reruns remain recorded. Required compile,
  Node, Bash syntax and whitespace passed. Fresh controlled acceptance passed 43
  native checks in 209.269 seconds and three browser checks in 34.847 seconds.
- The conservative heavy128-1 follow-up is explicitly superseded after recovery:
  BF16 .75 short work hit RAM; .8125 short passed but near-full admission blocked
  at its resource preflight. Q8 CPU16/CPU25 short pairs passed physical checks;
  both near-full pairs hit provider errors with resources safe. Exact standard
  27B CPU25 loaded, then short work crossed RAM at 2042187776 bytes. All uncertain
  pairs were reconciled only after exact-instance idle/queue-zero, then normally
  unloaded. Source/settings preservation and final absence were verified. Unrun
  CPU-heavier/duplicate-base candidates are omissions, not measured failures.
- Q8 GPU16/GPU q4 KV, 512/512 batches and checkpoint1 completed all seven 128K/two
  physical stages and 11 exchanges. Near-full inputs were 126432/126420; pair time
  819.369 client seconds versus 401.877 for the single long reference. Strict
  citations failed. All-cell minima were 4650016768 RAM/2034237440 GPU bytes.
- Standard 27B GPU28 hit RAM during short work; GPU30 completed short work
  physically, with one strict citation failure, but its near-full pair hit a
  provider streaming error with resources safe. Medium's
  identical GPU28 load configuration was verified, then a measurement guard refused
  its descriptor path before generation. The superseded batch left no loaded model
  or reservations. A hash-pinned registered-base capture fix passed 18 targeted and
  57 private checks; fresh actual preset capture remains pending.
- Q6 128K/four completed short work, but its near-full case hit an engine-protocol
  fetch error after 303.718 seconds with floors intact. Exact-idle reconciliation
  cleared four dead-owner unknowns before normal unload. The batch is superseded;
  split clock data in its short capture remains unverified.
- Distill 128K/four completed seven scheduled workloads and 19 exchanges.
  Near-full inputs 126441/126401/126445/126419 completed in 1564.275 seconds with
  verified four-slot overlap. Six physical cells qualified; the sustained cell
  retained an outside-reservation flag. Strict citations failed throughout.
  Overall seven-stage qualification remains incomplete. The retained allocation
  subsequently supplied the native continuation below, then was normally unloaded.
- Reservation race fix 621b85c is merged locally as 2caef78. Fourteen focused
  checks passed; lstat-confirmed disappearance no longer invents an unknown row.
  Existing uncertainty stays protected. This does not prove the historical
  outside-reservation flag's cause. Private latency export now subtracts offsets
  only within the same relay observer; documentation timing is corrected.
- Fresh required checks at 2caef78 passed 581 tests (489 active, 92 expected
  opt-in skips), 60.938 seconds, plus compilation, Node model-service behavior,
  Bash syntax and whitespace. Post-fix controlled native/browser acceptance and
  the remaining real-model work remain required.
- Real distill native four-session continuation completed eight turns at f651173
  with about 12.4K to 13.2K inputs. All four follow-ups retained six fields;
  strict JSON passed three. Cold response-contract failures keep overall
  qualification false. Eight Task1 snapshots matched explicit scopes/usage,
  generated assistant replay passed for all four sessions, both phases certified
  four backend slots, and cleanup/source/configuration checks passed. This
  establishes modest native-history coverage, not full-window occupancy.
- Real Q6 baseline/candidate pressure comparisons at source 344b8ee completed
  two durable automatic replacements per arm at each logical window 32K/128K/256K.
  Explicit native identities, matching summary/wire hashes and fresh-launch
  replay prove durable replacement; context accounting remains estimated.
  Baseline/candidate exact query scores were 10/13 versus 11/13 at 32K;
  11/13 then 10/13 versus 11/13 then 9/13 at 128K; and 11/13 versus 10/13 at
  256K. Original wording/formatting failures remain. Both 128K second-query
  citation errors occurred despite correct locators in summaries/admitted
  requests; all four 256K citations were correct. The candidate remains unadopted.
- All 88 main requests across those comparisons explicitly used Off and reported
  zero reasoning; auxiliary summaries retained native defaults and positive
  reported reasoning. The 256K guard evicted 3651 individual samples while
  retaining all-time minima and sticky errors; no probe errors occurred.
- Grader confinement 481f972 is integrated as 91fc; bounded fresh completion
  receipts 558b39b are integrated as 12f33a8. Nineteen focused sandbox checks passed.
  Host-private paths/network remain unavailable to independent test execution;
  OS exit zero alone is insufficient. No deliberate interpreter/unittest
  monkeypatching resistance is claimed. Native permission controls remain intact.
- At 91fc, 596 default tests passed (504 active/92 skips), 61.766 seconds,
  following a preserved setup failure and successful isolated 0.078-second rerun.
  Controlled native 43 checks passed in 228.905 seconds; browser three passed
  in 37.633 seconds. At 12f33a8, fresh 600 discovery passed (508 active/92 skips),
  61.677 seconds, and the affected native edit/receipt flow passed in 3.168 seconds.
  Root temporarily unloaded models for controlled checks, then normally reloaded
  the matched Q6 256K/two configuration for the queued policy comparison, with
  saved settings unchanged. Latest private ledger v6 has 116 rows: 59 load
  operations (58 started/one reuse) and 57 cells.
- Remaining all-model coverage, higher/other-model four-request frontiers,
  real native tool-policy comparison and remaining model quality, final report,
  exact original-Q8 restoration and normal
  dev/main release remain required. No benchmark allocation was saved as a default.
  See docs/benchmarks/context-concurrency-2026-11-14.md for completed evidence.
