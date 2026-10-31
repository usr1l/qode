"""Shared Qode configuration; Codex is an optional integration."""

from .config import RuntimeConfig
from .errors import HarnessError

__all__ = ["HarnessError", "Runtime", "RuntimeConfig"]


def __getattr__(name):
    if name == "Runtime":
        from .runtime import Runtime
        return Runtime
    raise AttributeError(name)
