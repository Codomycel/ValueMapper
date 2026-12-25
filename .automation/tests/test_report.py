"""Tests for cmd_report and emergency stop commands in controller.py."""
import json
import os
import sys
import tempfile
import types
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


def _make_cfg(tmpdir):
    return {
        "db_path": os.path.join(str(tmpdir), "ctrl.db"),
        "lock_path": os.path.join(str(tmpdir), "ctrl.lock"),
        "log_dir": os.path.join(str(tmpdir), "logs"),
        "dry_run": True,
        "pilot_mode": True,
        "auto_publish_enabled": False,
        "policies": {
            "max_daily_impl_tasks": 1,
            "max_daily_feature_suggestions": 1,
            "max_daily_review_tasks": 1,
            "max_daily_ai_reviews": 1,
            "max_daily_sessions": 1,
            "max_consecutive_failures": 3,
            "max_retry_attempts": 2,
        },
        "impl_runner": {
            "isolation_verified": False,
            "worktree_base": os.path.join(str(tmpdir), "worktrees"),
            "build_timeout_seconds": 60,
        },
        "code_reviewer": {"isolation_verified": False},
        "scheduling": {
            "schedules_dir": os.path.join(str(tmpdir), "schedules"),
            "max_recent_run_minutes": 20,
        },
    }


def _make_args(**kwargs):
    ns = types.SimpleNamespace(**kwargs)
    return ns


# ── cmd_report ─────────────────────────────────────────────────────────────────

def test_cmd_report_text_output(tmp_path, capsys):
    import controller
    cfg = _make_cfg(tmp_path)
    args = _make_args(json_out=False, daily=False, weekly=False, trigger="manual")
    controller.cmd_report(args, cfg)
    out = capsys.readouterr().out
    assert "Automation Report" in out
    assert "Controller:" in out
    assert "Quota" in out


def test_cmd_report_json_output(tmp_path, capsys):
    import controller
    cfg = _make_cfg(tmp_path)
    args = _make_args(json_out=True, daily=False, weekly=False, trigger="manual")
    controller.cmd_report(args, cfg)
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "controller_state" in data
    assert "quota" in data
    assert "tasks" in data
    assert "pr_drafts" in data


def test_cmd_report_json_dry_run_true(tmp_path, capsys):
    import controller
    cfg = _make_cfg(tmp_path)
    args = _make_args(json_out=True, daily=False, weekly=False, trigger="manual")
    controller.cmd_report(args, cfg)
    data = json.loads(capsys.readouterr().out)
    assert data["dry_run"] is True


def test_cmd_report_json_pilot_mode_true(tmp_path, capsys):
    import controller
    cfg = _make_cfg(tmp_path)
    args = _make_args(json_out=True, daily=False, weekly=False, trigger="manual")
    controller.cmd_report(args, cfg)
    data = json.loads(capsys.readouterr().out)
    assert data["pilot_mode"] is True


def test_cmd_report_json_auto_publish_disabled(tmp_path, capsys):
    import controller
    cfg = _make_cfg(tmp_path)
    args = _make_args(json_out=True, daily=False, weekly=False, trigger="manual")
    controller.cmd_report(args, cfg)
    data = json.loads(capsys.readouterr().out)
    assert data["auto_publish_enabled"] is False


# ── cmd_emergency_stop ────────────────────────────────────────────────────────

def test_cmd_emergency_stop_writes_sentinel(tmp_path):
    import controller
    cfg = _make_cfg(tmp_path)
    sentinel = str(tmp_path / "runtime" / "EMERGENCY_STOP")
    orig = controller._EMERGENCY_STOP_FILE
    try:
        controller._EMERGENCY_STOP_FILE = sentinel
        args = _make_args()
        controller.cmd_emergency_stop(args, cfg)
        assert os.path.exists(sentinel), "Sentinel file must be written"
    finally:
        controller._EMERGENCY_STOP_FILE = orig


def test_cmd_emergency_stop_does_not_touch_lock(tmp_path):
    import controller
    cfg = _make_cfg(tmp_path)
    sentinel = str(tmp_path / "runtime" / "EMERGENCY_STOP")
    orig = controller._EMERGENCY_STOP_FILE
    try:
        controller._EMERGENCY_STOP_FILE = sentinel
        lock_path = cfg["lock_path"]
        args = _make_args()
        controller.cmd_emergency_stop(args, cfg)
        assert not os.path.exists(lock_path), "emergency-stop must not touch controller.lock"
    finally:
        controller._EMERGENCY_STOP_FILE = orig


def test_cmd_emergency_clear_removes_sentinel(tmp_path):
    import controller
    cfg = _make_cfg(tmp_path)
    sentinel = str(tmp_path / "runtime" / "EMERGENCY_STOP")
    os.makedirs(os.path.dirname(sentinel), exist_ok=True)
    with open(sentinel, "w") as f:
        f.write("EMERGENCY_STOP\n")
    orig = controller._EMERGENCY_STOP_FILE
    try:
        controller._EMERGENCY_STOP_FILE = sentinel
        args = _make_args()
        controller.cmd_emergency_clear(args, cfg)
        assert not os.path.exists(sentinel), "Sentinel must be removed by emergency-clear"
    finally:
        controller._EMERGENCY_STOP_FILE = orig


def test_cmd_emergency_clear_does_not_auto_resume(tmp_path):
    import controller
    from core import state as state_mod
    cfg = _make_cfg(tmp_path)
    sentinel = str(tmp_path / "runtime" / "EMERGENCY_STOP")
    orig = controller._EMERGENCY_STOP_FILE
    try:
        controller._EMERGENCY_STOP_FILE = sentinel
        # First pause via emergency-stop
        controller.cmd_emergency_stop(_make_args(), cfg)
        # Now clear — must NOT set paused=False
        controller.cmd_emergency_clear(_make_args(), cfg)
        conn = controller._db(cfg)
        assert state_mod.is_paused(conn), "emergency-clear must NOT auto-resume"
        conn.close()
    finally:
        controller._EMERGENCY_STOP_FILE = orig
