"""Tests for core/emergency.py shared emergency stop sentinel module."""
import os
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from core.emergency import EMERGENCY_STOP_FILE, EmergencyStopError, check_emergency_stop


# ── Sentinel path ─────────────────────────────────────────────────────────────

def test_sentinel_path_is_outside_core():
    """EMERGENCY_STOP_FILE must resolve to .automation/runtime/, not inside core/."""
    core_dir = os.path.join(os.path.dirname(_HERE), "core")
    assert not EMERGENCY_STOP_FILE.startswith(core_dir), (
        f"Sentinel {EMERGENCY_STOP_FILE} must not be inside core/"
    )


def test_sentinel_path_ends_with_expected_name():
    assert os.path.basename(EMERGENCY_STOP_FILE) == "EMERGENCY_STOP"


def test_sentinel_path_parent_is_runtime_dir():
    runtime_dir = os.path.basename(os.path.dirname(EMERGENCY_STOP_FILE))
    assert runtime_dir == "runtime"


# ── check_emergency_stop behaviour ───────────────────────────────────────────

def test_check_emergency_stop_does_not_raise_when_absent(tmp_path, monkeypatch):
    """No sentinel → no exception."""
    sentinel = tmp_path / "EMERGENCY_STOP"
    monkeypatch.setattr("core.emergency.EMERGENCY_STOP_FILE", str(sentinel))
    check_emergency_stop()  # must not raise


def test_check_emergency_stop_raises_when_sentinel_present(tmp_path, monkeypatch):
    """Sentinel present → EmergencyStopError raised."""
    sentinel = tmp_path / "EMERGENCY_STOP"
    sentinel.write_text("stop")
    monkeypatch.setattr("core.emergency.EMERGENCY_STOP_FILE", str(sentinel))
    with pytest.raises(EmergencyStopError):
        check_emergency_stop()


def test_emergency_stop_error_is_runtime_error():
    assert issubclass(EmergencyStopError, RuntimeError)


def test_emergency_stop_error_message_contains_clear_instructions(tmp_path, monkeypatch):
    sentinel = tmp_path / "EMERGENCY_STOP"
    sentinel.write_text("stop")
    monkeypatch.setattr("core.emergency.EMERGENCY_STOP_FILE", str(sentinel))
    with pytest.raises(EmergencyStopError, match="emergency-clear"):
        check_emergency_stop()


# ── Integration: impl_runner respects sentinel ────────────────────────────────

def test_impl_runner_blocked_by_sentinel(tmp_path, monkeypatch):
    """impl_runner.run_implementation must raise EmergencyStopError when sentinel is present."""
    import sqlite3
    from core import db, task as task_mod
    from core.impl_runner import run_implementation
    from core.build_runner import MockBuildAdapter
    from core.claude_adapter import MockClaudeAdapter

    sentinel = tmp_path / "EMERGENCY_STOP"
    sentinel.write_text("stop")
    monkeypatch.setattr("core.emergency.EMERGENCY_STOP_FILE", str(sentinel))

    db_path = str(tmp_path / "state.db")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    db.init_schema(conn)
    db.init_schema_v2(conn)
    db.init_schema_v3(conn)
    db.init_schema_v4(conn)
    db.init_schema_v5(conn)
    db.init_schema_v6(conn)
    db.init_schema_v7(conn)

    cfg = {
        "dry_run": False,
        "db_path": db_path,
        "lock_path": str(tmp_path / "ctrl.lock"),
        "log_dir": str(tmp_path / "logs"),
        "policies": {
            "max_daily_impl_tasks": 1,
            "max_daily_sessions": 1,
            "max_daily_ai_reviews": 1,
            "max_retries_per_task": 1,
            "timezone": "Asia/Kolkata",
        },
        "impl_runner": {
            "isolation_verified": True,
            "worktree_base": str(tmp_path / "worktrees"),
            "max_attempts_per_task": 2,
            "allowed_impl_paths": [],
            "protected_paths": [],
        },
        "circuit_breaker": {"max_consecutive_failures": 3, "rate_limit_error_patterns": []},
    }

    task_id = task_mod.submit_task(conn, task_type="bug_fix", title="T",
                                   risk_level="low", approve=True)

    with pytest.raises(EmergencyStopError):
        run_implementation(
            conn=conn,
            cfg=cfg,
            task_id=task_id,
            bug_context={"title": "T", "description": "d", "evidence": [], "acceptance_criteria": "a"},
            claude_adapter=MockClaudeAdapter(),
            build_adapter=MockBuildAdapter(),
        )
