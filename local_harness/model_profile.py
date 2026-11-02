"""The native LM Studio preset expected by Qode, not per-load overrides."""

import math


def profile_mismatches(config, context_tokens):
    expected = {
        "contextLength": context_tokens, "autoFit": False, "flashAttention": True, "evalBatchSize": 2048,
        "offloadKVCacheToGpu": True, "llamaKCacheQuantizationType": "q8_0",
        "llamaVCacheQuantizationType": "q8_0", "maxParallelPredictions": 1,
        "speculativeDraftMtp": False, "speculativeDraftSimple": False,
    }
    mismatches = [key for key, value in expected.items() if config.get(key) != value]
    ratio = (config.get("gpu") or {}).get("ratio")
    if not isinstance(ratio, (int, float)) or not math.isclose(ratio, 0.22, abs_tol=1e-8):
        mismatches.append("gpu.ratio")
    return mismatches
