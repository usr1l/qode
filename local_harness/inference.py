"""A shared inference reservation; uncertain cancellation blocks later inference."""

import threading


class InferenceGate:
    def __init__(self):
        self._lock = threading.Lock()
        self._failure = None

    def acquire(self, timeout=-1):
        if self._failure:
            raise OSError(self._failure)
        acquired = self._lock.acquire(timeout=timeout)
        if acquired and self._failure:
            self._lock.release()
            raise OSError(self._failure)
        return acquired

    def release(self):
        self._lock.release()

    def quarantine(self):
        self._failure = "OCR cancellation is unconfirmed. Verify that LM Studio is idle before restarting Qode."
