"""Tests for task submission, duplicate detection, and retry logic."""
import pytest

from tests.conftest import ist_dt
from core.task import (
    submit_task, get_task, approve_task, count_attempts, create_attempt,
    close_attempt, derive_task_status, compute_task_id,
    DuplicateTask, TaskNotFound, TaskNotEligible,
)
from core.quota import reserve_slot, QuotaExceeded

_POLICIES = {
    "max_daily_impl_tasks": 3,
    "max_weekly_feature_suggestions": 7,
    "max_daily_ai_reviews": 1,
    "max_retries_per_task": 1,
}

_DT = ist_dt(2024, 12, 24, 10, 0, 0)


def test_submit_returns_stable_id(db_conn, freeze_time):
    with freeze_time(_DT):
        tid = submit_task(db_conn, "bug_fix", "Fix the thing")
    expected = compute_task_id("bug_fix", "Fix the thing")
    assert tid == expected


def test_duplicate_task_rejected(db_conn, freeze_time):
    with freeze_time(_DT):
        submit_task(db_conn, "bug_fix", "Fix the thing")
        with pytest.raises(DuplicateTask):
            submit_task(db_conn, "bug_fix", "Fix the thing")


def test_duplicate_task_id_case_insensitive(db_conn, freeze_time):
    with freeze_time(_DT):
        submit_task(db_conn, "bug_fix", "Fix The Thing")
        with pytest.raises(DuplicateTask):
            submit_task(db_conn, "bug_fix", "fix the thing")


def test_submit_with_approve_flag(db_conn, freeze_time):
    with freeze_time(_DT):
        tid = submit_task(db_conn, "bug_fix", "Fix X", approve=True)
    task = get_task(db_conn, tid)
    assert task["status"] == "approved"


def test_approve_pending_task(db_conn, freeze_time):
    with freeze_time(_DT):
        tid = submit_task(db_conn, "bug_fix", "Fix Y")
    approve_task(db_conn, tid)
    assert get_task(db_conn, tid)["status"] == "approved"


def test_approve_already_approved_raises(db_conn, freeze_time):
    with freeze_time(_DT):
        tid = submit_task(db_conn, "bug_fix", "Fix Z", approve=True)
    with pytest.raises(TaskNotEligible):
        approve_task(db_conn, tid)


def test_task_not_found_raises(db_conn):
    with pytest.raises(TaskNotFound):
        get_task(db_conn, "nonexistent00")


# --- Attempt and retry tests ---

def test_retry_allowed_after_failure(db_conn, freeze_time):
    with freeze_time(_DT):
        tid = submit_task(db_conn, "bug_fix", "Retry me", approve=True)
    # First attempt → failure
    aid = create_attempt(db_conn, tid, 1, False)
    close_attempt(db_conn, aid, "failure")
    # Retry is allowed: attempt_count=1, max_retries=1 → 1 <= 1
    assert count_attempts(db_conn, tid) == 1  # still eligible for 1 retry


def test_retry_does_not_consume_daily_impl_slot(db_conn, freeze_time):
    """reserve_slot is NOT called for retries; quota_log count stays at 1."""
    from core.quota import reserve_slot
    with freeze_time(_DT):
        tid = submit_task(db_conn, "bug_fix", "Retry quota", approve=True)
        reserve_slot(db_conn, tid, "bug_fix", _POLICIES)  # first run

    count_before = db_conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_impl'"
    ).fetchone()[0]

    # Simulate retry (no reserve_slot call)
    aid = create_attempt(db_conn, tid, 2, True)
    close_attempt(db_conn, aid, "success")

    count_after = db_conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_impl'"
    ).fetchone()[0]
    assert count_after == count_before


def test_derive_status_success():
    assert derive_task_status("success", 1, 1) == "succeeded"


def test_derive_status_first_failure_is_failed():
    assert derive_task_status("failure", 1, 1) == "failed"


def test_derive_status_second_failure_is_exhausted():
    # attempt_num=2 > max_retries=1 → exhausted
    assert derive_task_status("failure", 2, 1) == "exhausted"


def test_derive_status_rate_limited_is_failed():
    assert derive_task_status("rate_limited", 1, 1) == "failed"


def test_derive_status_interrupted_is_running():
    assert derive_task_status("interrupted", 1, 1) == "running"
