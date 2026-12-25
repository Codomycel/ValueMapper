"""Tests for circuit breaker state machine."""
import pytest

from tests.conftest import ist_dt
from core.circuit_breaker import (
    get_state, check_open, record_outcome, reset, CircuitBreakerOpen,
)

_PATTERNS = ["rate limit", "usage limit", "quota exceeded", "token limit"]
_MAX_FAILURES = 3
_DT = ist_dt(2024, 12, 24, 10, 0, 0)


def _record(conn, outcome, freeze_time, error=None):
    with freeze_time(_DT):
        record_outcome(conn, outcome, _PATTERNS, _MAX_FAILURES, error)


def test_initial_state_is_closed(db_conn):
    cb = get_state(db_conn)
    assert cb["state"] == "closed"
    assert cb["failure_count"] == 0


def test_success_resets_failure_count(db_conn, freeze_time):
    _record(db_conn, "failure", freeze_time)
    _record(db_conn, "failure", freeze_time)
    _record(db_conn, "success", freeze_time)
    cb = get_state(db_conn)
    assert cb["failure_count"] == 0
    assert cb["state"] == "closed"


def test_three_consecutive_failures_open_cb(db_conn, freeze_time):
    for _ in range(3):
        _record(db_conn, "failure", freeze_time)
    cb = get_state(db_conn)
    assert cb["state"] == "open"


def test_two_failures_do_not_open_cb(db_conn, freeze_time):
    for _ in range(2):
        _record(db_conn, "failure", freeze_time)
    assert get_state(db_conn)["state"] == "closed"


def test_rate_limited_outcome_opens_immediately(db_conn, freeze_time):
    _record(db_conn, "rate_limited", freeze_time)
    assert get_state(db_conn)["state"] == "open"


def test_rate_limit_error_message_opens_immediately(db_conn, freeze_time):
    _record(db_conn, "failure", freeze_time, error="Claude rate limit exceeded")
    assert get_state(db_conn)["state"] == "open"


def test_open_cb_blocks_check(db_conn, freeze_time):
    for _ in range(3):
        _record(db_conn, "failure", freeze_time)
    with pytest.raises(CircuitBreakerOpen):
        check_open(db_conn)


def test_reset_closes_cb(db_conn, freeze_time):
    for _ in range(3):
        _record(db_conn, "failure", freeze_time)
    reset(db_conn)
    cb = get_state(db_conn)
    assert cb["state"] == "closed"
    assert cb["failure_count"] == 0
    check_open(db_conn)  # should not raise


def test_success_after_failures_does_not_open(db_conn, freeze_time):
    _record(db_conn, "failure", freeze_time)
    _record(db_conn, "failure", freeze_time)
    _record(db_conn, "success", freeze_time)
    _record(db_conn, "failure", freeze_time)
    # failure_count reset to 0 by success, then 1 failure → still closed
    assert get_state(db_conn)["state"] == "closed"
    assert get_state(db_conn)["failure_count"] == 1
