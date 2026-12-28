from __future__ import annotations

import io
import json
import logging
from datetime import datetime

import pytest

from app import observe


def test_log_event_emits_json_with_required_fields(caplog):
    caplog.set_level(logging.INFO, logger=observe.LOGGER_NAME)
    payload = observe.log_event(
        "reconciliation.completed",
        trace_id="trace-abc",
        duration_ms=12.5,
        accepted_count=3,
        rejected_count=1,
    )
    assert payload["event"] == "reconciliation.completed"
    assert payload["trace_id"] == "trace-abc"
    assert payload["duration_ms"] == 12.5
    assert payload["accepted_count"] == 3
    assert payload["rejected_count"] == 1

    records = [r for r in caplog.records if r.name == observe.LOGGER_NAME]
    assert len(records) == 1
    raw_line = records[0].getMessage()
    message = json.loads(raw_line)
    assert raw_line == json.dumps(message, sort_keys=True, ensure_ascii=False, default=str)
    assert message["event"] == "reconciliation.completed"
    assert message["trace_id"] == "trace-abc"
    assert message["duration_ms"] == 12.5
    assert message["accepted_count"] == 3
    assert message["rejected_count"] == 1
    timestamp = message["timestamp"]
    assert timestamp.endswith("Z")
    datetime.fromisoformat(timestamp.replace("Z", "+00:00"))


def test_log_event_defaults_to_info_and_rounds_duration(caplog):
    caplog.set_level(logging.DEBUG, logger=observe.LOGGER_NAME)
    payload = observe.log_event("rounded", trace_id="t-round", duration_ms=1.234567)
    assert payload["duration_ms"] == 1.235
    info_records = [
        r
        for r in caplog.records
        if r.name == observe.LOGGER_NAME and r.levelno == logging.INFO
    ]
    assert len(info_records) == 1
    parsed = json.loads(info_records[0].getMessage())
    assert parsed["duration_ms"] == 1.235


def test_log_event_generates_trace_id_when_missing(caplog):
    caplog.set_level(logging.INFO, logger=observe.LOGGER_NAME)
    first = observe.log_event("reconciliation.completed", duration_ms=1.0)
    second = observe.log_event("reconciliation.completed", trace_id="", duration_ms=2.0)
    assert len(first["trace_id"]) == 32
    assert len(second["trace_id"]) == 32
    assert first["trace_id"] != second["trace_id"]
    int(first["trace_id"], 16)  # 必须是合法十六进制 UUID4 hex


def test_log_event_respects_level_and_validates_arguments(caplog):
    caplog.set_level(logging.DEBUG, logger=observe.LOGGER_NAME)
    observe.log_event("reconciliation.rejected", trace_id="t", duration_ms=0.0, level="WARNING")
    warning_records = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert warning_records
    with pytest.raises(ValueError, match="event must be non-empty"):
        observe.log_event("", trace_id="t", duration_ms=1.0)
    with pytest.raises(ValueError, match="duration_ms must be >= 0"):
        observe.log_event("x", trace_id="t", duration_ms=-1.0)
    with pytest.raises(ValueError, match="unknown log level"):
        observe.log_event("x", trace_id="t", duration_ms=1.0, level="NOT_A_LEVEL")


def test_configure_logging_is_idempotent_and_writes_json():
    logger = logging.getLogger(observe.LOGGER_NAME)
    original_handlers = list(logger.handlers)
    original_level = logger.level
    stream = io.StringIO()
    try:
        for handler in list(logger.handlers):
            logger.removeHandler(handler)
        logger.handlers.clear()
        observe.configure_logging(level="DEBUG", stream=stream)
        observe.configure_logging(level="DEBUG", stream=stream)
        assert len(logger.handlers) == 1
        assert logger.level == logging.DEBUG
        observe.log_event("ping", trace_id="trace-ping", duration_ms=0.5)
        line = stream.getvalue().strip().splitlines()[-1]
        parsed = json.loads(line)
        assert parsed["event"] == "ping"
        assert parsed["trace_id"] == "trace-ping"
        assert parsed["duration_ms"] == 0.5
    finally:
        logger.handlers.clear()
        logger.handlers.extend(original_handlers)
        logger.setLevel(original_level)
