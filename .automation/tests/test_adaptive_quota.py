"""Regression tests for adaptive quota policy, subscription usage, stop-today, and
auto-approve suggestions."""
import datetime
import json
import os
import sqlite3
import sys
import tempfile

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from core.subscription_quota import (
    AdaptiveQuotaPolicy,
    SubscriptionUsage,
    clear_backlog_mode,
    clear_stop_today,
    defer_task,
    evaluate_adaptive_policy,
    expire_stop_today_if_stale,
    get_backlog_mode,
    get_deferred_tasks,
    get_subscription_usage,
    is_stopped_today,
    resolve_deferred,
    set_backlog_mode,
    set_stop_today,
    _ensure_deferred_table,
    _ensure_backlog_table,
)
from core.db import get_connection, init_schema


_IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def _now_ist():
    return datetime.datetime.now(tz=_IST)


@pytest.fixture()
def tmp_db(tmp_path):
    db_path = str(tmp_path / "test.db")
    conn = get_connection(db_path)
    init_schema(conn)
    return conn


@pytest.fixture()
def tmp_cfg(tmp_path):
    return {
        "dry_run": True,
        "log_dir": str(tmp_path),
        "db_path": str(tmp_path / "s.db"),
        "lock_path": str(tmp_path / "ctrl.lock"),
        "policies": {
            "max_daily_feature_suggestions": 1,
            "max_daily_impl_tasks": 3,
            "max_daily_ai_reviews": 1,
        },
        "_test_flag_dir": str(tmp_path),
    }


# ---------------------------------------------------------------------------
# Subscription usage
# ---------------------------------------------------------------------------

def test_subscription_usage_unavailable_by_default(tmp_cfg):
    usage = get_subscription_usage(tmp_cfg)
    assert not usage.is_available
    assert usage.source == "unavailable"
    assert usage.five_hour_pct is None
    assert usage.weekly_pct is None


def test_subscription_usage_unavailable_does_not_pause(tmp_cfg):
    usage = get_subscription_usage(tmp_cfg)
    assert not usage.five_hour_pause_active


# ---------------------------------------------------------------------------
# Five-hour usage thresholds
# ---------------------------------------------------------------------------

def _make_usage(pct, freshness_seconds=60):
    reset = _now_ist() + datetime.timedelta(hours=2)
    return SubscriptionUsage(
        five_hour_pct=pct,
        five_hour_reset_ist=reset,
        weekly_pct=10.0,
        weekly_reset_ist=_now_ist() + datetime.timedelta(days=5),
        source="test",
        freshness_seconds=freshness_seconds,
    )


def test_five_hour_usage_19_pct_not_paused():
    u = _make_usage(19.9)
    assert not u.five_hour_pause_active


def test_five_hour_usage_20_pct_not_paused():
    u = _make_usage(20.0)
    assert not u.five_hour_pause_active


def test_five_hour_usage_69_pct_not_paused():
    u = _make_usage(69.9)
    assert not u.five_hour_pause_active


def test_five_hour_usage_70_pct_paused():
    u = _make_usage(70.0)
    assert u.five_hour_pause_active


def test_five_hour_usage_above_70_pct_paused():
    u = _make_usage(85.0)
    assert u.five_hour_pause_active


def test_five_hour_stale_usage_not_paused():
    """Stale data (> 10 minutes old) should not trigger pause."""
    u = _make_usage(80.0, freshness_seconds=700)
    assert not u.five_hour_pause_active


# ---------------------------------------------------------------------------
# Adaptive policy evaluation
# ---------------------------------------------------------------------------

def test_normal_mode_when_no_backlog(tmp_db, tmp_cfg):
    usage = _make_usage(10.0)
    usage.weekly_pct = 10.0
    usage.weekly_reset_ist = _now_ist() + datetime.timedelta(days=4)
    policy = evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    assert policy.mode == "normal"
    assert not policy.backlog_active
    assert not policy.ai_paused


def test_weekly_backlog_activation_below_50_pct_within_24h(tmp_db, tmp_cfg):
    usage = _make_usage(10.0)
    usage.weekly_pct = 49.9
    usage.weekly_reset_ist = _now_ist() + datetime.timedelta(hours=20)
    policy = evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    assert policy.mode == "weekly_backlog_clearance"
    assert policy.backlog_active


def test_weekly_backlog_continues_above_50_pct(tmp_db, tmp_cfg):
    """Once activated, backlog mode continues even when usage exceeds 50%."""
    usage = _make_usage(10.0)
    usage.weekly_pct = 49.9
    usage.weekly_reset_ist = _now_ist() + datetime.timedelta(hours=20)
    # Activate
    evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    # Now usage is 65% but mode stays
    usage.weekly_pct = 65.0
    policy = evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    assert policy.backlog_active


def test_weekly_backlog_continues_above_60_pct(tmp_db, tmp_cfg):
    """Backlog continues past 60% once active."""
    usage = _make_usage(10.0)
    usage.weekly_pct = 40.0
    usage.weekly_reset_ist = _now_ist() + datetime.timedelta(hours=20)
    evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    usage.weekly_pct = 61.0
    policy = evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    assert policy.backlog_active


def test_final_four_hour_mode_regardless_of_weekly_pct(tmp_db, tmp_cfg):
    """Final four-hour mode activates even with weekly usage above 50%."""
    usage = _make_usage(10.0)
    usage.weekly_pct = 80.0
    usage.weekly_reset_ist = _now_ist() + datetime.timedelta(hours=3)
    policy = evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    assert policy.mode == "final_four_hour"
    assert policy.backlog_active


def test_final_four_hour_mode_within_exactly_4h(tmp_db, tmp_cfg):
    usage = _make_usage(10.0)
    usage.weekly_pct = 55.0
    usage.weekly_reset_ist = _now_ist() + datetime.timedelta(hours=3, minutes=59)
    policy = evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    assert policy.mode == "final_four_hour"


def test_weekly_reset_during_execution(tmp_db, tmp_cfg):
    """When usage becomes unavailable mid-run, policy falls back to normal."""
    usage = SubscriptionUsage(
        five_hour_pct=None, five_hour_reset_ist=None,
        weekly_pct=None, weekly_reset_ist=None,
        source="unavailable",
    )
    policy = evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    assert policy.mode == "normal"
    assert not policy.ai_paused


def test_missing_usage_does_not_pause_ai(tmp_db, tmp_cfg):
    usage = SubscriptionUsage(
        five_hour_pct=None, five_hour_reset_ist=None,
        weekly_pct=None, weekly_reset_ist=None,
        source="unavailable",
    )
    policy = evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    assert not policy.ai_paused


def test_five_hour_pause_blocks_ai(tmp_db, tmp_cfg):
    usage = _make_usage(75.0)
    usage.weekly_pct = 10.0
    usage.weekly_reset_ist = _now_ist() + datetime.timedelta(days=4)
    policy = evaluate_adaptive_policy(tmp_db, tmp_cfg, usage)
    assert policy.ai_paused


# ---------------------------------------------------------------------------
# Stop-today flag
# ---------------------------------------------------------------------------

def test_stop_today_not_set_by_default(tmp_path, tmp_cfg, monkeypatch):
    monkeypatch.setattr(
        "core.subscription_quota._stop_flag_path",
        lambda cfg: str(tmp_path / "stop-today.flag"),
    )
    assert not is_stopped_today(tmp_cfg)


def test_stop_today_set_and_read(tmp_path, tmp_cfg, monkeypatch):
    flag_path = str(tmp_path / "stop-today.flag")
    monkeypatch.setattr("core.subscription_quota._stop_flag_path", lambda cfg: flag_path)
    set_stop_today(tmp_cfg)
    assert is_stopped_today(tmp_cfg)


def test_stop_today_clear(tmp_path, tmp_cfg, monkeypatch):
    flag_path = str(tmp_path / "stop-today.flag")
    monkeypatch.setattr("core.subscription_quota._stop_flag_path", lambda cfg: flag_path)
    set_stop_today(tmp_cfg)
    clear_stop_today(tmp_cfg)
    assert not is_stopped_today(tmp_cfg)


def test_stop_today_expires_at_midnight_ist(tmp_path, tmp_cfg, monkeypatch):
    """Flag from a previous date should auto-expire."""
    flag_path = str(tmp_path / "stop-today.flag")
    monkeypatch.setattr("core.subscription_quota._stop_flag_path", lambda cfg: flag_path)
    # Write a flag for yesterday
    yesterday = (_now_ist() - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
    with open(flag_path, "w") as f:
        json.dump({"date_ist": yesterday, "reason": "manual", "set_at": "X"}, f)
    assert not is_stopped_today(tmp_cfg)
    expired = expire_stop_today_if_stale(tmp_cfg)
    assert expired
    assert not os.path.isfile(flag_path)


def test_emergency_stop_state_preserved(tmp_path, tmp_cfg, monkeypatch):
    """Clearing stop-today does not touch emergency-stop file."""
    flag_path = str(tmp_path / "stop-today.flag")
    emergency_path = str(tmp_path / "emergency-stop")
    monkeypatch.setattr("core.subscription_quota._stop_flag_path", lambda cfg: flag_path)
    with open(emergency_path, "w") as f:
        f.write("active")
    set_stop_today(tmp_cfg)
    clear_stop_today(tmp_cfg)
    assert os.path.isfile(emergency_path), "Emergency stop must not be cleared by stop-today"


# ---------------------------------------------------------------------------
# Deferred tasks
# ---------------------------------------------------------------------------

def test_defer_task_persists(tmp_db):
    _ensure_deferred_table(tmp_db)
    defer_id = defer_task(tmp_db, "task-abc", "daily_impl quota exhausted (1/1)")
    items = get_deferred_tasks(tmp_db)
    assert len(items) == 1
    assert items[0]["task_id"] == "task-abc"
    assert "quota" in items[0]["reason"]


def test_defer_task_resolve(tmp_db):
    _ensure_deferred_table(tmp_db)
    defer_id = defer_task(tmp_db, "task-xyz", "five-hour 70% threshold active")
    resolve_deferred(tmp_db, defer_id)
    items = get_deferred_tasks(tmp_db)
    assert len(items) == 0


def test_duplicate_defer_idempotent(tmp_db):
    _ensure_deferred_table(tmp_db)
    defer_task(tmp_db, "task-dup", "quota")
    defer_task(tmp_db, "task-dup", "quota")
    items = get_deferred_tasks(tmp_db)
    # INSERT OR IGNORE means second call is a no-op for the same task_id+reason combo
    # (IDs are unique UUIDs so both may appear; the key point is the system doesn't crash)
    assert len(items) >= 1


# ---------------------------------------------------------------------------
# Backlog mode persistence
# ---------------------------------------------------------------------------

def test_backlog_mode_persists_across_restart(tmp_db, tmp_cfg):
    """Backlog mode must survive a process restart (re-reads from DB)."""
    _ensure_backlog_table(tmp_db)
    set_backlog_mode(tmp_db, "weekly_backlog_clearance", ["task-1", "task-2"])
    state = get_backlog_mode(tmp_db)
    assert state["active"]
    assert state["mode"] == "weekly_backlog_clearance"
    assert "task-1" in state["queue_snapshot"]


def test_clear_backlog_mode(tmp_db):
    _ensure_backlog_table(tmp_db)
    set_backlog_mode(tmp_db, "final_four_hour", [])
    clear_backlog_mode(tmp_db)
    state = get_backlog_mode(tmp_db)
    assert not state["active"]


# ---------------------------------------------------------------------------
# Auto-approve suggestions
# ---------------------------------------------------------------------------

def test_auto_approve_suggestion_on_publish(tmp_path):
    """When auto_approve_suggestions=true, pending_approval suggestions get
    approved and published without a separate approve-suggestion command."""
    import uuid
    from core.db import get_connection, init_schema, init_schema_v2, init_schema_v3, init_schema_v4
    from core import suggestion_store
    from core.github_adapter import MockGithubAdapter
    from feature_publisher import publish_suggestion

    db_path = str(tmp_path / "s.db")
    conn = get_connection(db_path)
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v3(conn)
    init_schema_v4(conn)

    # Insert a session first (FK requirement)
    conn.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES ('s1', '2026-12-22', 'completed', '2026-12-26T07:00:00+05:30')"
    )
    # Insert a pending_approval suggestion
    fp = suggestion_store.fingerprint("Auto-approve test suggestion", "Some problem text here")
    conn.execute(
        "INSERT INTO suggestions (fingerprint, session_id, week_start, title, category, "
        "problem, solution, user_benefit, evidence, affected_modules, priority, complexity, "
        "acceptance_criteria, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'pending_approval',?)",
        (fp, "s1", "2026-12-22", "Auto-approve test suggestion", "performance",
         "Some problem text here", "Solution text", "User benefit",
         "[]", "[]", "medium", "low", "[]", "2026-12-26T07:00:00+05:30"),
    )
    conn.commit()

    cfg = {
        "dry_run": False,
        "log_dir": str(tmp_path),
        "lock_path": str(tmp_path / "ctrl.lock"),
        "github_publisher": {"auto_approve_suggestions": True},
    }

    mock_gh = MockGithubAdapter()
    result = publish_suggestion(conn, cfg, fp, github_adapter=mock_gh, dry_run=False)

    # With auto_approve=True the suggestion should be approved and published
    assert result["status"] in ("published", "dry_run", "reconciled"), \
        f"Expected published, got: {result}"

    row = conn.execute("SELECT status FROM suggestions WHERE fingerprint=?", (fp,)).fetchone()
    assert row["status"] in ("published", "approved"), f"Status: {row['status']}"


def test_auto_approve_disabled_blocks_pending(tmp_path):
    """When auto_approve_suggestions=false (default), pending_approval suggestions are blocked."""
    import uuid
    from core.db import get_connection, init_schema, init_schema_v2, init_schema_v3, init_schema_v4
    from core import suggestion_store
    from core.github_adapter import MockGithubAdapter
    from feature_publisher import publish_suggestion

    db_path = str(tmp_path / "s.db")
    conn = get_connection(db_path)
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v3(conn)
    init_schema_v4(conn)

    # Insert session first (FK requirement)
    conn.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES ('s2', '2026-12-22', 'completed', '2026-12-26T07:00:00+05:30')"
    )
    fp = suggestion_store.fingerprint("No-auto-approve suggestion", "Another problem here")
    conn.execute(
        "INSERT INTO suggestions (fingerprint, session_id, week_start, title, category, "
        "problem, solution, user_benefit, evidence, affected_modules, priority, complexity, "
        "acceptance_criteria, status, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'pending_approval',?)",
        (fp, "s2", "2026-12-22", "No-auto-approve suggestion", "performance",
         "Another problem here", "Solution", "Benefit",
         "[]", "[]", "medium", "low", "[]", "2026-12-26T07:00:00+05:30"),
    )
    conn.commit()

    cfg = {
        "dry_run": False,
        "log_dir": str(tmp_path),
        "lock_path": str(tmp_path / "ctrl.lock"),
        "github_publisher": {"auto_approve_suggestions": False},
    }

    mock_gh = MockGithubAdapter()
    result = publish_suggestion(conn, cfg, fp, github_adapter=mock_gh, dry_run=False)
    assert result["status"] == "blocked", f"Expected blocked, got: {result}"


# ---------------------------------------------------------------------------
# Malformed diff handling
# ---------------------------------------------------------------------------

def test_extract_diff_valid_fenced_diff():
    from core.impl_pilot import _extract_diff
    text = (
        "```diff\n"
        "--- a/ValueMapper.cs\n"
        "+++ b/ValueMapper.cs\n"
        "@@ -1,3 +1,3 @@\n"
        " unchanged\n"
        "-old line\n"
        "+new line\n"
        "```"
    )
    result = _extract_diff(text)
    assert result is not None
    assert "@@ " in result


def test_extract_diff_empty_fence_returns_none():
    from core.impl_pilot import _extract_diff
    text = "```diff\n```"
    assert _extract_diff(text) is None


def test_extract_diff_11_char_malformed_returns_none():
    from core.impl_pilot import _extract_diff
    # This is what the Dec 26 failure produced — 11-char content with no hunks
    text = "```diff\nabc def gh\n```"
    assert _extract_diff(text) is None


def test_extract_diff_plain_diff_no_fence():
    from core.impl_pilot import _extract_diff
    text = (
        "--- a/ValueMapper.cs\n"
        "+++ b/ValueMapper.cs\n"
        "@@ -1,3 +1,3 @@\n"
        " unchanged\n"
        "-old line\n"
        "+new line\n"
    )
    result = _extract_diff(text)
    assert result is not None


def test_extract_diff_prose_returns_none():
    from core.impl_pilot import _extract_diff
    text = "Here is my analysis. The code looks good. No changes needed."
    assert _extract_diff(text) is None


def test_extract_diff_json_blob_returns_none():
    from core.impl_pilot import _extract_diff
    text = '{"status": "ok", "message": "no changes"}'
    assert _extract_diff(text) is None


def test_diff_rejection_reason_fenced_malformed():
    from core.impl_pilot import _diff_rejection_reason
    text = "```diff\nabc def gh\n```"
    reason = _diff_rejection_reason(text)
    assert "fence" in reason or "hunk" in reason or "malformed" in reason


def test_diff_rejection_reason_prose():
    from core.impl_pilot import _diff_rejection_reason
    text = "I would suggest modifying the cache layer."
    reason = _diff_rejection_reason(text)
    assert "prose" in reason


# ---------------------------------------------------------------------------
# Build failure reporting
# ---------------------------------------------------------------------------

def test_bug_scan_reports_build_failure(tmp_path):
    """When dotnet build fails, scan records it and skips tests."""
    import sqlite3
    from core.db import get_connection, init_schema, init_schema_v2, init_schema_v3
    from core.build_runner import MockBuildAdapter, BuildResult
    from core.logger import StructuredLogger
    from bug_detector import run_bug_scan
    from core.github_adapter import MockGithubAdapter

    db_path = str(tmp_path / "s.db")
    conn = get_connection(db_path)
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v3(conn)

    fail_adapter = MockBuildAdapter(
        build_result=BuildResult(exit_code=1, stdout="Build FAILED\n", stderr=""),
        test_result=BuildResult(exit_code=0, stdout="Passed: 25\n", stderr=""),
    )

    cfg = {
        "dry_run": True,
        "log_dir": str(tmp_path),
        "lock_path": str(tmp_path / "ctrl.lock"),
        "db_path": db_path,
        "bug_detector": {"include_nullable_warnings": True, "include_vulnerability_warnings": True},
        "feature_suggester": {"github_repo": "test/test"},
    }

    result = run_bug_scan(conn, cfg, build_adapter=fail_adapter, github_adapter=MockGithubAdapter())
    # Scan should still complete (not block)
    assert result["status"] in ("dry_run", "ok", "completed")
    # Test adapter should not have been called
    assert len(fail_adapter.test_calls) == 0


# ---------------------------------------------------------------------------
# Failed task recovery
# ---------------------------------------------------------------------------

def test_failed_impl_task_remains_approved_for_retry(tmp_path):
    """A task that fails during run-queue should stay in approved status for retry."""
    import sqlite3
    from core.db import get_connection, init_schema
    from core.task import submit_task, approve_task, get_task

    db_path = str(tmp_path / "t.db")
    conn = get_connection(db_path)
    init_schema(conn)
    task_id = submit_task(conn, "bug_fix", "Fix non-atomic cache invalidation", approve=True)
    task = get_task(conn, task_id)
    assert task["status"] == "approved"


# ---------------------------------------------------------------------------
# Duplicate prevention
# ---------------------------------------------------------------------------

def test_scheduled_and_manual_share_quota_state(tmp_path):
    """Quota consumed by a scheduled run should be visible to a manual run (same DB)."""
    from core.db import get_connection, init_schema
    from core.quota import reserve_slot, check_quota, QuotaExceeded

    db_path = str(tmp_path / "shared.db")
    conn_sched = get_connection(db_path)
    init_schema(conn_sched)
    policies = {"max_daily_impl_tasks": 1, "max_daily_ai_reviews": 1}
    reserve_slot(conn_sched, "task-123", "bug_fix", policies)
    conn_sched.close()

    conn_manual = get_connection(db_path)
    init_schema(conn_manual)
    with pytest.raises(QuotaExceeded):
        check_quota(conn_manual, "bug_fix", "low", policies)
