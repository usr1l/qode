# E13: model status polling candidate

This isolated candidate removes the shared native plugin's two-second timer.
Browser composers retain their two-second status requests; terminal interfaces
retain ModelMonitor. Native startup, prompt assembly and request admission still
refresh the loaded model. The 200 ms freshness window, concurrent request
coalescing, relay identity checks and model-operation permissions are unchanged.
No UI needs a background inventory poll when it has no viewer. The next assembly
or request refreshes model state after a long-running tool.

Controlled service-clock checks against the pinned runtime's actual volatile API
cover initial state, model changes at assembly and admission, concurrent callers,
unavailable state, recovery and disposal. An out-of-phase composer produced ten
backend fetches in ten simulated seconds before this change and five after it.
With no composer, the corresponding count was five versus zero. This establishes
request counts, not model latency or CPU savings.

The first actual native web comparison with a synthetic inventory produced five
backend requests and 0.11 seconds aggregate native-process CPU in each ten-second
arm. The existing cache coalesced the polls in that phase. This no-benefit pair is
retained. Two subsequent actual native web pairs used AB/BA order and deliberately kept
composer calls outside the 200 ms coalescing window. Both baseline samples made
ten inventory requests per ten seconds; both candidate samples made five.
During a separate 4.2-second no-viewer interval, counts were two versus zero.
Aggregate Python/native Node CPU was 0.22 versus 0.21 seconds for the first pair
and 0.27 versus 0.20 seconds for the second. Measurements use 10 ms process ticks;
the small sample and small differences do not establish a practical CPU benefit.
Median composer response time was 5.71 versus 5.94 ms, providing no latency gain.
Settings helper launches were zero in both polling windows. Opening an actual
browser conversation afterward launched its one normal initialization helper.

All native samples passed authenticated status access, model switching, unload
and recovery. A bounded actual Standard web browser check also verified that its
visible model selector adopted the changed model, unloaded state and recovery.
The six focused shared-model checks passed, including controlled request and
assembly freshness, failure/recovery, concurrent refresh and cleanup. Every owned
server and browser was closed after testing. Existing user interfaces were left
running. No real model was loaded or queried.

The demonstrated benefit is fewer redundant inventory requests, with zero idle
requests from an unattended native plugin. No completed-task or model-generation
speedup is established. Private artifacts are under
`~/outputs/qode-response-efficiency/e13-polling/`, including the retained original
no-benefit pair, both counterbalanced pairs, raw CPU/request samples and browser
result. Source changes remain a separate candidate until integration review.

The initializer and per-turn settings read remain separate. Reusing an old
initialization result can miss settings saved in another interface before a turn.
The previously accepted import-cost reduction is retained without broader caching
or a new persistent settings service.
