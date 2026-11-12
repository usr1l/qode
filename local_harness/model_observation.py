"""Scope explicit verification observations to newly created model clients."""

from contextlib import contextmanager
from contextvars import ContextVar

_observer = ContextVar("qode_model_observer", default=None)


def current_observer():
    return _observer.get()


@contextmanager
def observe_requests(observer):
    token = _observer.set(observer)
    try:
        yield
    finally:
        _observer.reset(token)
