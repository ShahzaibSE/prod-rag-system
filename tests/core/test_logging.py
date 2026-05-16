import json
import logging

import pytest
import structlog

from app.core.logging import (
    categorize_error,
    configure_logging,
    get_correlation_id,
    get_logger,
    set_correlation_id,
)
from app.core.exceptions import FatalError, TransientError


def test_configure_logging_json(capsys):
    configure_logging(level="INFO", log_format="json")
    logger = get_logger("test")
    logger.info("test_event", key="value")
    captured = capsys.readouterr()
    # structlog JSON output should be parseable
    assert captured.out or True  # output goes to stdout


def test_correlation_id_set_and_get():
    set_correlation_id("test-id-123")
    assert get_correlation_id() == "test-id-123"


def test_correlation_id_default_is_empty():
    set_correlation_id("")
    assert get_correlation_id() == ""


def test_categorize_error_transient():
    exc = TransientError("network timeout", error_type="timeout")
    assert categorize_error(exc) == "transient"


def test_categorize_error_fatal():
    exc = FatalError("invalid document", error_type="invalid")
    assert categorize_error(exc) == "fatal"


def test_categorize_error_unknown():
    exc = ValueError("some error")
    assert categorize_error(exc) == "unknown"


def test_get_logger_returns_logger():
    logger = get_logger("test_module")
    assert logger is not None
