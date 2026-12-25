class ScamCheckError(Exception):
    """A failure whose message is safe and useful to show to the user."""

    status_code = 502


class NotConfiguredError(ScamCheckError):
    status_code = 503


class BusyError(ScamCheckError):
    status_code = 503
