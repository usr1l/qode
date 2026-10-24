"""Explicit internet policy; local model connections remain separate."""
import socket
import threading
import time


def internet_probe():
    """A short TCP reachability check. Sends no prompts or application data."""
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=1.5):
            return True
    except OSError:
        return False


class NetworkPolicy:
    def __init__(self, mode="auto", probe=internet_probe, clock=time.monotonic):
        self._lock = threading.Lock()
        self._probe = probe
        self._clock = clock
        self._checked = None
        self._available = False
        self.set_mode(mode)

    def set_mode(self, mode):
        if mode not in {"auto", "offline"}:
            raise ValueError("Network mode must be auto or offline.")
        with self._lock:
            self.mode = mode
            self._checked = None
            self._available = False

    def status(self, refresh=False):
        with self._lock:
            if self.mode == "offline":
                return {"mode": "offline", "effective": "offline", "available": None,
                        "reason": "Internet features disabled by your setting."}
            now = self._clock()
            if refresh and (self._checked is None or now - self._checked >= 30):
                self._available = bool(self._probe())
                self._checked = self._clock()
            effective = "online" if self._available else "offline"
            reason = ("Internet reachability check passed." if self._available else
                      "Internet check failed or has not run; local operation remains available.")
            return {"mode": "auto", "effective": effective, "available": self._available,
                    "reason": reason}
