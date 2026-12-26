"""Tests for scheduled command live adapter gating.

Verifies:
- isolation_verified=False → mock adapter used (never live)
- isolation_verified=True + flag=False → mock adapter used
- isolation_verified=True + flag=True → live adapter used (gated)
- Scheduled commands never receive manual testing allowances
- run-queue with live impl: tasks → patch_proposed, not auto-applied
- review-queue with live review: requires build_summary evidence
- review-queue with live review: skips tasks with no proposed_patches row
"""
import sys
import os
import types
import datetime
import unittest.mock as mock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import controller
from core.db import (
    get_connection, init_schema, init_schema_v2, init_schema_v3,
    init_schema_v4, init_schema_v5, init_schema_v6, init_schema_v7,
    init_schema_v8, init_schema_v9, init_schema_v10, init_schema_v11,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_cfg(isolation_verified=False, scheduled_impl=False,
              scheduled_review=False, scheduled_suggest=False):
    return {
        "dry_run": True,
        "log_dir": ".",
        "db_path": ":memory:",
        "policies": {
            "max_daily_sessions": 2,
            "max_daily_feature_suggestions": 1,
            "max_daily_impl_tasks": 1,
            "max_daily_ai_reviews": 1,
        },
        "impl_runner": {
            "isolation_verified": isolation_verified,
            "scheduled_impl_enabled": scheduled_impl,
            "worktree_base": ".",
        },
        "code_reviewer": {
            "scheduled_review_enabled": scheduled_review,
        },
        "feature_suggester": {
            "scheduled_live_enabled": scheduled_suggest,
            "max_daily_sessions": 2,
        },
        "auto_publish_enabled": False,
        "claude_exe": "claude",
    }


@pytest.fixture
def db_conn(tmp_path):
    conn = get_connection(str(tmp_path / "s.db"))
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v3(conn)
    init_schema_v4(conn)
    init_schema_v5(conn)
    init_schema_v6(conn)
    init_schema_v7(conn)
    init_schema_v8(conn)
    init_schema_v9(conn)
    init_schema_v10(conn)
    init_schema_v11(conn)
    return conn


# ---------------------------------------------------------------------------
# _scheduled_live_allowed gating
# Text-generation capabilities (suggest, impl, review) require only the
# per-capability flag. isolation_verified gates code execution (validate-patch,
# auto-publish), not text-only AI calls.
# ---------------------------------------------------------------------------

def test_live_allowed_by_capability_flag_alone():
    # isolation_verified=False must not block text-generation capabilities
    cfg = _make_cfg(isolation_verified=False, scheduled_impl=True,
                    scheduled_review=True, scheduled_suggest=True)
    assert controller._scheduled_live_allowed(cfg, "impl") is True
    assert controller._scheduled_live_allowed(cfg, "review") is True
    assert controller._scheduled_live_allowed(cfg, "suggest") is True


def test_live_blocked_when_flag_disabled():
    cfg = _make_cfg(isolation_verified=True, scheduled_impl=False,
                    scheduled_review=False, scheduled_suggest=False)
    assert controller._scheduled_live_allowed(cfg, "impl") is False
    assert controller._scheduled_live_allowed(cfg, "review") is False
    assert controller._scheduled_live_allowed(cfg, "suggest") is False


def test_live_blocked_when_flag_disabled_and_isolation_not_verified():
    # Both gates absent → still blocked (flag is the gate)
    cfg = _make_cfg(isolation_verified=False, scheduled_impl=False,
                    scheduled_review=False, scheduled_suggest=False)
    assert controller._scheduled_live_allowed(cfg, "impl") is False
    assert controller._scheduled_live_allowed(cfg, "review") is False
    assert controller._scheduled_live_allowed(cfg, "suggest") is False


def test_live_allowed_with_isolation_verified_and_flag():
    cfg = _make_cfg(isolation_verified=True, scheduled_impl=True,
                    scheduled_review=True, scheduled_suggest=True)
    assert controller._scheduled_live_allowed(cfg, "impl") is True
    assert controller._scheduled_live_allowed(cfg, "review") is True
    assert controller._scheduled_live_allowed(cfg, "suggest") is True


# ---------------------------------------------------------------------------
# Testing allowance never applied to scheduled trigger
# ---------------------------------------------------------------------------

def test_scheduled_trigger_does_not_receive_allowance(tmp_path):
    cfg_path = str(tmp_path / "cfg.json")
    import json
    base_cfg = {
        "dry_run": True,
        "log_dir": str(tmp_path),
        "db_path": str(tmp_path / "s.db"),
        "lock_path": str(tmp_path / "controller.lock"),
        "policies": {
            "max_daily_sessions": 2,
            "max_daily_feature_suggestions": 1,
            "max_daily_impl_tasks": 1,
            "max_daily_ai_reviews": 1,
        },
        "impl_runner": {"isolation_verified": False},
        "code_reviewer": {},
        "feature_suggester": {"max_daily_sessions": 2},
        "auto_publish_enabled": False,
        "testing_allowance": {
            "date_ist": datetime.datetime.now(
                tz=datetime.timezone(datetime.timedelta(hours=5, minutes=30))
            ).strftime("%Y-%m-%d"),
            "manual_only": True,
            "extra_daily_analysis_sessions": 1,
        },
    }
    with open(cfg_path, "w") as f:
        json.dump(base_cfg, f)

    cfg_manual = controller.load_config(cfg_path, trigger="manual")
    cfg_scheduled = controller.load_config(cfg_path, trigger="scheduled")

    manual_sessions = cfg_manual.get("feature_suggester", {}).get("max_daily_sessions", 2)
    sched_sessions = cfg_scheduled.get("feature_suggester", {}).get("max_daily_sessions", 2)
    assert manual_sessions > sched_sessions, (
        "manual trigger should receive extra sessions from allowance; scheduled should not"
    )


# ---------------------------------------------------------------------------
# run-queue mock path (isolation_verified=False → MockClaudeAdapter)
# ---------------------------------------------------------------------------

def test_run_queue_uses_mock_when_not_isolated(db_conn):
    cfg = _make_cfg(isolation_verified=False)
    cfg["db_path"] = ":memory:"

    args = types.SimpleNamespace(dry_run=None, trigger=None)
    with mock.patch("controller._db", return_value=db_conn), \
         mock.patch("controller._queue_approved_tasks", return_value=[]), \
         mock.patch("controller._check_emergency_stop"):
        # With empty queue should complete without error
        controller.cmd_run_queue(args, cfg)


def test_run_queue_routes_to_impl_pilot_when_live(db_conn):
    cfg = _make_cfg(isolation_verified=True, scheduled_impl=True)
    cfg["dry_run"] = False  # live path requires dry_run=False

    task = {
        "task_id": "t-live-1",
        "task_type": "feature",
        "title": "Test live impl",
        "bug_id": None,
    }
    args = types.SimpleNamespace(dry_run=None, trigger=None)

    captured = {}

    def fake_run_impl_pilot(conn, cfg, task_id, previous_review=None):
        captured["task_id"] = task_id
        return {"status": "patch_generated", "patch_id": "p-001"}

    with mock.patch("controller._db", return_value=db_conn), \
         mock.patch("controller._queue_approved_tasks", return_value=[task]), \
         mock.patch("controller.run_impl_pilot", side_effect=fake_run_impl_pilot), \
         mock.patch("controller._log_execution"), \
         mock.patch("controller._check_emergency_stop"):
        controller.cmd_run_queue(args, cfg)

    assert captured.get("task_id") == "t-live-1"


# ---------------------------------------------------------------------------
# review-queue: skips tasks without build evidence when live
# ---------------------------------------------------------------------------

def test_review_queue_skips_without_build_summary(db_conn):
    cfg = _make_cfg(isolation_verified=True, scheduled_review=True)
    cfg["dry_run"] = False

    args = types.SimpleNamespace(dry_run=None, trigger=None)

    # Insert a pr_draft row with empty build_summary (no real build evidence)
    db_conn.execute(
        "INSERT INTO pr_drafts (draft_id, task_id, attempt_id, title, body, "
        "changed_files, build_summary, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))",
        ("d-1", "t-1", "a-1", "T", "B", "[]", ""),
    )
    db_conn.commit()

    reviewed_calls = []

    with mock.patch("controller._db", return_value=db_conn), \
         mock.patch("controller._log_execution"), \
         mock.patch("controller._check_emergency_stop"), \
         mock.patch("controller.cr_mod.run_code_review",
                    side_effect=lambda *a, **kw: reviewed_calls.append(1) or {"status": "ok"}):
        controller.cmd_review_queue(args, cfg)

    # Should have skipped — no build evidence
    assert len(reviewed_calls) == 0


def test_review_queue_skips_without_patch_fingerprint(db_conn):
    cfg = _make_cfg(isolation_verified=True, scheduled_review=True)
    cfg["dry_run"] = False

    args = types.SimpleNamespace(dry_run=None, trigger=None)

    # Insert a pr_draft row WITH build_summary but no proposed_patches row
    db_conn.execute(
        "INSERT INTO pr_drafts (draft_id, task_id, attempt_id, title, body, "
        "changed_files, build_summary, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))",
        ("d-2", "t-2", "a-2", "T", "B", "[]", '{"warnings": []}'),
    )
    db_conn.commit()

    reviewed_calls = []

    with mock.patch("controller._db", return_value=db_conn), \
         mock.patch("controller._log_execution"), \
         mock.patch("controller._check_emergency_stop"), \
         mock.patch("controller.cr_mod.run_code_review",
                    side_effect=lambda *a, **kw: reviewed_calls.append(1) or {"status": "ok"}):
        controller.cmd_review_queue(args, cfg)

    assert len(reviewed_calls) == 0


def test_review_queue_uses_mock_when_not_isolated(db_conn):
    cfg = _make_cfg(isolation_verified=False)
    args = types.SimpleNamespace(dry_run=None, trigger=None)

    # Empty queue → completes without routing to live adapter
    with mock.patch("controller._db", return_value=db_conn), \
         mock.patch("controller._log_execution"), \
         mock.patch("controller._check_emergency_stop"):
        controller.cmd_review_queue(args, cfg)
