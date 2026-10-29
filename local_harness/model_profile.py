"""The native LM Studio preset expected by Qode, not per-load overrides."""

import math


def native_load_fields(context_tokens=32768):
    values = {
        "llm.load.contextLength": context_tokens,
        "llm.load.llama.autoFit": False,
        "llm.load.llama.acceleration.offloadRatio": 0.22,
        "llm.load.llama.flashAttention": True,
        "llm.load.llama.evalBatchSize": 2048,
        "llm.load.offloadKVCacheToGpu": True,
        "llm.load.llama.kCacheQuantizationType": {"checked": True, "value": "q8_0"},
        "llm.load.llama.vCacheQuantizationType": {"checked": True, "value": "q8_0"},
        "llm.load.numParallelSessions": 1,
        "llm.load.llama.speculativeDecoding.draftMtp": False,
        "llm.load.llama.speculativeDecoding.draftSimple": False,
        "llm.load.llama.speculativeDecoding.draftDflashSidecar": False,
        "llm.load.llama.speculativeDecoding.draftDsparkSidecar": False,
        "llm.load.llama.speculativeDecoding.draftMtpSidecar": False,
    }
    return [{"key": key, "value": value} for key, value in values.items()]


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
