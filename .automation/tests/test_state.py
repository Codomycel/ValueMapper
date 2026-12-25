"""Tests for controller state persistence: pause, schema_version, interrupted recovery."""
import pytest

from tests.conftest import ist_dt
from core.db import get_connection, init_schema, recover_incomplete_attempts
from core.state import is_paused, set_paused, get_schema_version
from core.task import submit_task, create_attempt

_DT = ist_dt(2024, 12, 24, 10, 0, 0)


def test_initial_state_not_paused(db_conn):
    assert not is_paused(db_conn)


def test_pause_persists(db_conn):
    set_paused(db_conn, True)
    assert is_paused(db_conn)


def test_resume_unpauses(db_conn):
    set_paused(db_conn, True)
    set_paused(db_conn, False)
    assert not is_paused(db_conn)


def test_pause_persists_across_reconnect(db_path):
    conn1 = get_connection(db_path)
    init_schema(conn1)
    set_paused(conn1, True)
    conn1.close()

    conn2 = get_connection(db_path)
    init_schema(conn2)
    assert is_paused(conn2)
    conn2.close()


def test_schema_version_is_one(db_conn):
    assert get_schema_version(db_conn) == "1"


def test_quota_log_persists_across_reconnect(db_path, freeze_time):
    from core.quota import reserve_slot
    _POLICIES = {
        "max_daily_impl_tasks": 3,
        "max_weekly_feature_suggestions": 7,
        "max_daily_ai_reviews": 1,
        "max_retries_per_task": 1,
    }
    conn1 = get_connection(db_path)
    init_schema(conn1)
    with freeze_time(_DT):
        reserve_slot(conn1, "task0", "bug_fix", _POLICIES)
    conn1.close()

    conn2 = get_connection(db_path)
    init_schema(conn2)
    count = conn2.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_impl'"
    ).fetchone()[0]
    assert count == 1
    conn2.close()


def test_interrupted_attempts_recovered(db_conn, freeze_time):
    with freeze_time(_DT):
        tid = submit_task(db_conn, "bug_fix", "Crash test", approve=True)
    # Simulate an in-progress attempt that never completed
    db_conn.execute(
        "INSERT INTO attempts (attempt_id, task_id, attempt_num, is_retry, started_at) "
        "VALUES ('aaaabbbbccccdddd', ?, 1, 0, '2024-12-24T10:00:00+05:30')",
        (tid,),
    )
    db_conn.commit()

    recovered = recover_incomplete_attempts(db_conn)
    assert recovered == 1

    row = db_conn.execute(
        "SELECT outcome FROM attempts WHERE attempt_id='aaaabbbbccccdddd'"
    ).fetchone()
    assert row["outcome"] == "interrupted"


def test_already_completed_attempts_not_touched(db_conn, freeze_time):
    with freeze_time(_DT):
        tid = submit_task(db_conn, "bug_fix", "Done test", approve=True)
    db_conn.execute(
        "INSERT INTO attempts (attempt_id, task_id, attempt_num, is_retry, "
        "started_at, completed_at, outcome) "
        "VALUES ('done0000000000000', ?, 1, 0, "
        "'2024-12-24T10:00:00+05:30', '2024-12-24T10:01:00+05:30', 'success')",
        (tid,),
    )
    db_conn.commit()
    recovered = recover_incomplete_attempts(db_conn)
    assert recovered == 0
