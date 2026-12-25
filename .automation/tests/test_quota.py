"""Tests for quota enforcement and IST date boundary resets."""
import datetime
import pytest

from tests.conftest import ist_dt
from core.quota import check_quota, reserve_slot, QuotaExceeded

_POLICIES = {
    "max_daily_impl_tasks": 3,
    "max_daily_feature_suggestions": 1,
    "max_daily_ai_reviews": 1,
    "max_retries_per_task": 1,
}

_MON = ist_dt(2024, 12, 23)   # Monday
_TUE = ist_dt(2024, 12, 24)   # Tuesday (same week)
_NEXT_MON = ist_dt(2024, 12, 30)  # Next Monday


def _reserve(conn, task_id, task_type, freeze_time, dt):
    with freeze_time(dt):
        reserve_slot(conn, task_id, task_type, _POLICIES)


# --- daily_impl ---

def test_daily_impl_up_to_limit_passes(db_conn, freeze_time):
    for i in range(3):
        with freeze_time(_MON):
            check_quota(db_conn, "bug_fix", "low", _POLICIES)
            reserve_slot(db_conn, f"task{i}", "bug_fix", _POLICIES)


def test_daily_impl_fourth_blocked(db_conn, freeze_time):
    for i in range(3):
        _reserve(db_conn, f"task{i}", "bug_fix", freeze_time, _MON)
    with freeze_time(_MON):
        with pytest.raises(QuotaExceeded, match="daily_impl"):
            check_quota(db_conn, "bug_fix", "low", _POLICIES)


def test_daily_impl_resets_next_day(db_conn, freeze_time):
    for i in range(3):
        _reserve(db_conn, f"task{i}", "bug_fix", freeze_time, _MON)
    # Next day: quota resets
    next_day = ist_dt(2024, 12, 24)
    with freeze_time(next_day):
        check_quota(db_conn, "bug_fix", "low", _POLICIES)  # should not raise


# --- feature impl tasks share daily_impl with bug_fix ---

def test_feature_impl_consumes_daily_impl(db_conn, freeze_time):
    """Feature implementation tasks use the daily_impl counter, not a separate quota."""
    with freeze_time(_MON):
        check_quota(db_conn, "feature", "low", _POLICIES)
        reserve_slot(db_conn, "feat0", "feature", _POLICIES)
    impl_count = db_conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_impl'"
    ).fetchone()[0]
    assert impl_count == 1


def test_feature_and_bug_fix_share_daily_impl_limit(db_conn, freeze_time):
    """Feature impl and bug_fix tasks share the same daily_impl=3 pool."""
    with freeze_time(_MON):
        reserve_slot(db_conn, "feat0", "feature", _POLICIES)
        reserve_slot(db_conn, "bug0", "bug_fix", _POLICIES)
        reserve_slot(db_conn, "bug1", "bug_fix", _POLICIES)
        # Next task should be blocked (3 daily_impl slots used)
        with pytest.raises(QuotaExceeded, match="daily_impl"):
            check_quota(db_conn, "feature", "low", _POLICIES)


def test_feature_impl_does_not_consume_daily_feature_quota(db_conn, freeze_time):
    """Feature implementation tasks must NOT consume the feature suggestion quota."""
    with freeze_time(_MON):
        reserve_slot(db_conn, "feat0", "feature", _POLICIES)
    daily_feature_count = db_conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_feature'"
    ).fetchone()[0]
    assert daily_feature_count == 0


def test_daily_impl_resets_for_feature_next_day(db_conn, freeze_time):
    for i in range(3):
        _reserve(db_conn, f"feat{i}", "feature", freeze_time, _MON)
    with freeze_time(_TUE):
        check_quota(db_conn, "feature", "low", _POLICIES)  # should not raise


# --- daily_review ---

def test_daily_review_first_passes(db_conn, freeze_time):
    with freeze_time(_MON):
        check_quota(db_conn, "review", "high", _POLICIES)
        reserve_slot(db_conn, "rev0", "review", _POLICIES)


def test_daily_review_second_blocked(db_conn, freeze_time):
    _reserve(db_conn, "rev0", "review", freeze_time, _MON)
    with freeze_time(_MON):
        with pytest.raises(QuotaExceeded, match="daily_review"):
            check_quota(db_conn, "review", "high", _POLICIES)


def test_low_risk_review_blocked(db_conn, freeze_time):
    with freeze_time(_MON):
        with pytest.raises(QuotaExceeded, match="high-risk"):
            check_quota(db_conn, "review", "low", _POLICIES)


def test_daily_review_resets_next_day(db_conn, freeze_time):
    _reserve(db_conn, "rev0", "review", freeze_time, _MON)
    with freeze_time(_TUE):
        check_quota(db_conn, "review", "high", _POLICIES)  # should not raise


# --- IST date boundary ---

def test_ist_date_boundary_different_days(db_conn, freeze_time):
    """Quota resets at IST midnight, not UTC midnight."""
    # Reserve 3 daily_impl on Monday
    for i in range(3):
        _reserve(db_conn, f"task{i}", "bug_fix", freeze_time, _MON)
    # Tuesday IST is a new day — quota should reset
    with freeze_time(_TUE):
        check_quota(db_conn, "bug_fix", "low", _POLICIES)  # should not raise
