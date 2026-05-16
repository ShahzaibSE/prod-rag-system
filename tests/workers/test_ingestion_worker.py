import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.workers.failure_classifier import classify_error
from app.core.exceptions import FatalError, TransientError


def test_classify_transient_connection_error():
    exc = ConnectionError("network issue")
    assert classify_error(exc) == "transient"


def test_classify_transient_timeout_error():
    exc = TimeoutError("timed out")
    assert classify_error(exc) == "transient"


def test_classify_transient_custom_error():
    exc = TransientError("retryable", error_type="transient")
    assert classify_error(exc) == "transient"


def test_classify_fatal_value_error():
    exc = ValueError("invalid input")
    assert classify_error(exc) == "fatal"


def test_classify_fatal_key_error():
    exc = KeyError("missing key")
    assert classify_error(exc) == "fatal"


def test_classify_fatal_custom_error():
    exc = FatalError("unrecoverable", error_type="fatal")
    assert classify_error(exc) == "fatal"


def test_classify_unknown_defaults_to_transient():
    exc = RuntimeError("some runtime error")
    assert classify_error(exc) == "transient"
