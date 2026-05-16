from typing import Literal

import httpx
import redis.exceptions

from app.core.exceptions import FatalError, TransientError

TRANSIENT_EXCEPTIONS = (
    ConnectionError,
    TimeoutError,
    redis.exceptions.ConnectionError,
    redis.exceptions.TimeoutError,
    httpx.TimeoutException,
    httpx.ConnectError,
    TransientError,
)

FATAL_EXCEPTIONS = (
    ValueError,
    KeyError,
    PermissionError,
    FatalError,
)


def classify_error(exc: Exception) -> Literal["transient", "fatal"]:
    if isinstance(exc, TRANSIENT_EXCEPTIONS):
        return "transient"
    if isinstance(exc, FATAL_EXCEPTIONS):
        return "fatal"
    # Default: treat unknown errors as transient (safe to retry)
    return "transient"
