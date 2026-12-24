"""Tests for quota enforcement and IST date boundary resets."""
import datetime
import pytest

from tests.conftest import ist_dt
from core.quota import check_quota, reserve_slot, QuotaExceeded

_POLICIES = {
    "max_daily_impl_tasks": 3,
    "max_weekly_feature_suggestions": 7,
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


# --- weekly_feature ---

def test_weekly_feature_up_to_limit_passes(db_conn, freeze_time):
    # 7 features across 3 days in the same ISO week (3+3+1) to stay within daily_impl=3
    days = [_MON, _MON, _MON, _TUE, _TUE, _TUE, ist_dt(2024, 12, 25)]
    for i, day in enumerate(days):
        with freeze_time(day):
            check_quota(db_conn, "feature", "low", _POLICIES)
            reserve_slot(db_conn, f"feat{i}", "feature", _POLICIES)


def test_weekly_feature_eighth_blocked(db_conn, freeze_time):
    for i in range(7):
        _reserve(db_conn, f"feat{i}", "feature", freeze_time, _MON)
    with freeze_time(_TUE):
        with pytest.raises(QuotaExceeded, match="weekly_feature"):
            check_quota(db_conn, "feature", "low", _POLICIES)


def test_weekly_feature_resets_next_week(db_conn, freeze_time):
    for i in range(7):
        _reserve(db_conn, f"feat{i}", "feature", freeze_time, _MON)
    with freeze_time(_NEXT_MON):
        check_quota(db_conn, "feature", "low", _POLICIES)  # new week, should not raise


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
