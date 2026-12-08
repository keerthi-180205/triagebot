"""Errors shared by the GitHub and Gemini clients, so the worker can decide what to retry."""

# Rate limit and server-side failures: the same request may work a little later.
TEMPORARY_STATUS_CODES = {429, 500, 502, 503, 504}


class TransientError(Exception):
    """A temporary problem. The worker retries the job."""


def is_temporary(exc: Exception) -> bool:
    """Return True if an API error carries a status code worth retrying."""
    return getattr(exc, "code", None) in TEMPORARY_STATUS_CODES
