"""Application errors shared by model management and optional runtimes."""


class HarnessError(RuntimeError):
    status_code = 502

    def __init__(self, message, *, session_id=None, status_code=None):
        super().__init__(message)
        self.session_id = session_id
        if status_code is not None:
            self.status_code = status_code
        self.http_status = self.status_code


class ConfigurationError(HarnessError):
    status_code = 503


class BusyError(HarnessError):
    status_code = 409


class CancelledError(HarnessError):
    status_code = 409

    def __init__(self, message, *, session_id=None, partial_text="", interruption="cancelled"):
        super().__init__(message, session_id=session_id)
        self.partial_text = partial_text
        self.interruption = interruption
