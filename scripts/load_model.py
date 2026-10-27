#!/usr/bin/env python3
"""Explicitly load the tested laptop profile; never start a server or unload models.

This helper pins lmstudio 1.5.0 because three required load fields are not exposed
by its public configuration schema. The private conversion override and raw
configuration read live at the SDK boundary below. No inference is performed.
"""

import argparse
from contextlib import contextmanager
from importlib import metadata
import json
import math
from pathlib import Path
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_harness.config import RuntimeConfig


SDK_VERSION = "1.5.0"
EXTRA_FIELDS = {
    "llm.load.numParallelSessions": 1,
    "llm.load.llama.speculativeDecoding.draftMtp": False,
    "llm.load.llama.speculativeDecoding.draftSimple": False,
}


class LoaderError(RuntimeError):
    pass


@contextmanager
def extra_load_fields(json_api, stack_type):
    """Temporarily supply the three missing fields in exactly SDK 1.5.0."""
    original = json_api.load_config_to_kv_config_stack

    def convert(config, config_type):
        raw = original(config, config_type).to_dict()
        fields = raw["layers"][-1]["config"]["fields"]
        fields[:] = [field for field in fields if field["key"] not in EXTRA_FIELDS]
        fields.extend({"key": key, "value": value} for key, value in EXTRA_FIELDS.items())
        return stack_type._from_any_dict(raw)

    json_api.load_config_to_kv_config_stack = convert
    try:
        yield
    finally:
        json_api.load_config_to_kv_config_stack = original


class SdkBackend:
    """Small, injectable SDK boundary for discovery, loading, and verification."""
    def __init__(self, client, json_api, stack_type):
        self.client = client
        self.json_api = json_api
        self.stack_type = stack_type

    def list_loaded(self):
        return [(model, model.get_info().to_dict()) for model in self.client.llm.list_loaded()]

    def load(self, model_key, alias, config, ttl):
        with extra_load_fields(self.json_api, self.stack_type):
            return self.client.llm.load_new_instance(model_key, alias, config=config, ttl=ttl)

    def snapshot(self, model):
        # The public converter drops unknown fields, including EXTRA_FIELDS.
        # Read the same getLoadConfig RPC directly to verify those three fields.
        session = model._session
        params = session._API_TYPES.REQUEST_LOAD_CONFIG._from_api_dict({
            "specifier": {"type": "query", "query": {"identifier": model.identifier}},
        })
        raw = session.remote_call("getLoadConfig", params)
        extra = {field["key"]: field.get("value") for field in raw.get("fields", [])
                 if field["key"] in EXTRA_FIELDS}
        return model.get_info().to_dict(), model.get_load_config().to_dict(), extra


@contextmanager
def connect_sdk(api_host):
    try:
        version = metadata.version("lmstudio")
    except metadata.PackageNotFoundError as exc:
        raise LoaderError("Install the optional loader dependency: python -m pip install -r requirements-model-loader.txt") from exc
    if version != SDK_VERSION:
        raise LoaderError(f"This helper requires lmstudio=={SDK_VERSION}; found {version}. Use the optional loader environment.")
    import lmstudio as lms
    import lmstudio.json_api as json_api
    from lmstudio._sdk_models import KvConfigStack

    with lms.Client(api_host=api_host) as client:
        yield SdkBackend(client, json_api, KvConfigStack)


def api_host_for(settings):
    endpoint = urlsplit(settings.endpoint)
    if endpoint.scheme != "http" or endpoint.path != "/v1":
        raise LoaderError("The loader requires an http://local-host:port/v1 endpoint; HTTPS and alternate API paths are not supported.")
    host = endpoint.hostname
    if ":" in host:
        host = f"[{host}]"
    return f"{host}:{endpoint.port or 80}"


def profile(settings, gpu_ratio):
    if not isinstance(gpu_ratio, (int, float)) or isinstance(gpu_ratio, bool) or not math.isfinite(gpu_ratio) or not 0 <= gpu_ratio <= 1:
        raise LoaderError("GPU ratio must be a finite number from 0 through 1")
    return {
        "contextLength": settings.context_tokens, "gpu": {"ratio": gpu_ratio},
        "flashAttention": True, "evalBatchSize": 2048, "offloadKVCacheToGpu": True,
        "llamaKCacheQuantizationType": "q8_0", "llamaVCacheQuantizationType": "q8_0",
    }


def verify(backend, model, model_key, alias, expected):
    info, actual, extra = backend.snapshot(model)
    mismatches = []
    if info.get("identifier") != alias:
        mismatches.append("model alias")
    if info.get("modelKey") != model_key:
        mismatches.append("model key")
    for key, value in expected.items():
        observed = actual.get(key)
        if key == "gpu":
            observed = observed.get("ratio") if isinstance(observed, dict) else None
            value = value["ratio"]
        if observed != value:
            mismatches.append(key)
    for key, value in EXTRA_FIELDS.items():
        if key not in extra or extra[key] != value:
            mismatches.append(key)
    if mismatches:
        raise LoaderError("Loaded model settings do not match or cannot be verified: " + ", ".join(mismatches)
                          + ". No model was unloaded. Inspect the instance in LM Studio and explicitly unload it before retrying.")
    return {"alias": alias, "model_key": model_key, "config": actual, "extra_load_fields": extra}


def load_model(settings, model_key, *, gpu_ratio=0.22, ttl=0, backend_factory=connect_sdk, emit=print):
    """Reuse an exact matching instance, or perform one explicit model load."""
    if not isinstance(model_key, str) or not model_key.strip() or len(model_key) > 512 or any(char in model_key for char in "\r\n\x00"):
        raise LoaderError("--model-key must name the exact downloaded model or descriptor")
    if isinstance(ttl, bool) or not isinstance(ttl, int) or not 0 <= ttl <= 604800:
        raise LoaderError("TTL must be an integer from 0 through 604800 seconds; 0 disables idle unloading")
    # The pinned SDK defaults to one hour unless None is explicitly supplied.
    # Do not send numeric zero to LM Studio as an expiry interval.
    idle_ttl = ttl or None
    expected = profile(settings, gpu_ratio)
    api_host = api_host_for(settings)
    with backend_factory(api_host) as backend:
        loaded = backend.list_loaded()
        same_alias = [(model, info) for model, info in loaded if info.get("identifier") == settings.model]
        if len(same_alias) > 1:
            raise LoaderError("More than one instance uses the configured alias. Resolve the conflict in LM Studio; nothing was loaded or unloaded.")
        if same_alias:
            emit(f"Checking loaded instance {settings.model}...", flush=True)
            result = verify(backend, same_alias[0][0], model_key, settings.model, expected)
            emit(f"Reusing {settings.model}; settings match. Existing idle TTL is unchanged; unload and reload to change it.", flush=True)
            return {"status": "reused", **result, "ttl_applied": False}
        if loaded:
            aliases = ", ".join(str(info.get("identifier", "unknown")) for _, info in loaded)
            raise LoaderError(f"Other LLM instances are already loaded: {aliases}. This helper will not add another copy. Explicitly unload unneeded models in LM Studio, then retry.")
        emit(f"Loading {model_key} as {settings.model} ({settings.context_tokens} context, GPU ratio {gpu_ratio})...", flush=True)
        model = backend.load(model_key, settings.model, expected, idle_ttl)
        result = verify(backend, model, model_key, settings.model, expected)
        idle_message = f"idle unload after {idle_ttl} seconds" if idle_ttl is not None else "idle unloading disabled"
        emit(f"Loaded and verified {settings.model}; {idle_message}.", flush=True)
        return {"status": "loaded", **result, "ttl_seconds": idle_ttl,
                "idle_unload_enabled": idle_ttl is not None, "ttl_applied": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-key", required=True, help="Exact downloaded model key or medium-reasoning descriptor; never inferred")
    parser.add_argument("--config", help="Application JSON config; otherwise use RuntimeConfig's usual file/environment defaults")
    parser.add_argument("--gpu-ratio", type=float, default=0.22, help="GPU offload ratio, default 0.22")
    parser.add_argument("--ttl", type=int, default=0, help="Idle unload seconds for a new load; default 0 disables idle unloading. Reuse does not change TTL")
    args = parser.parse_args(argv)
    try:
        result = load_model(RuntimeConfig.from_env(args.config), args.model_key, gpu_ratio=args.gpu_ratio, ttl=args.ttl)
    except Exception as exc:
        print(f"Model loader: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
