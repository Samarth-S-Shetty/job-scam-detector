class ScamCheckError(Exception):
    """A failure whose message is safe and useful to show to the user."""

    status_code = 502


class NotConfiguredError(ScamCheckError):
    status_code = 503


class BusyError(ScamCheckError):
    status_code = 503


class RateLimitedError(ScamCheckError):
    status_code = 429

    def __init__(self, message: str, retry_after: float):
        super().__init__(message)
        self.retry_after = max(1, int(retry_after))
