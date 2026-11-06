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
retained. Further native phase/idle measurements and actual browser status checks
are recorded privately before acceptance. No user interface is stopped for this
experiment; no real model is loaded or queried.

The initializer and per-turn settings read remain separate. Reusing an old
initialization result can miss settings saved in another interface before a turn.
The previously accepted import-cost reduction is retained without broader caching
or a new persistent settings service.
