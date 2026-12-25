"""Tests for impl_runner — all subprocess calls mocked."""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from core.db import get_connection, init_schema, init_schema_v2, init_schema_v3, init_schema_v7
from core.build_runner import BuildResult, MockBuildAdapter
from core.bug_store import get_pr_draft, get_last_attempt_diagnostics
from core.claude_adapter import MockClaudeAdapter
from core import task as task_mod
from core import scope_guard as sg_mod
from core import worktree_manager as wm_mod
from core.impl_runner import ImplResult, _derive_status, run_implementation


_BASE_CFG = {
    "dry_run": False,
    "lock_path": "",
    "log_dir": "",
    "circuit_breaker": {
        "max_consecutive_failures": 3,
        "rate_limit_error_patterns": ["rate limit", "usage limit"],
    },
    "policies": {
        "max_daily_impl_tasks": 3, "max_daily_ai_reviews": 1,
        "max_weekly_feature_suggestions": 7, "max_retries_per_task": 1,
        "timezone": "Asia/Kolkata",
    },
    "impl_runner": {
        "model": "claude-sonnet",
        "max_turns": 12,
        "timeout_seconds": 1200,
        "max_attempts_per_task": 2,
        "isolation_verified": True,
        "worktree_base": "",
        "branch_prefix": "automation/fix-",
        "allowed_impl_paths": ["ValueMapper/ValueMapperCore/", "ValueMapper/UnitTestXUnitNet6/"],
        "protected_paths": [".github/", ".automation/", "install.cmd", "*.csproj", "*.sln"],
    },
}

_BUG_CTX = {
    "title": "CS8625 null warning", "description": "Cannot convert null",
    "evidence": ["line 122"], "acceptance_criteria": "No warnings",
}


@pytest.fixture
def db_conn(tmp_path):
    c = get_connection(str(tmp_path / "test.db"))
    init_schema(c)
    init_schema_v2(c)
    init_schema_v3(c)
    init_schema_v7(c)
    yield c
    c.close()


@pytest.fixture
def cfg(tmp_path):
    c = {k: v for k, v in _BASE_CFG.items()}
    c["impl_runner"] = dict(_BASE_CFG["impl_runner"])
    c["lock_path"] = str(tmp_path / "ctrl.lock")
    c["log_dir"] = str(tmp_path / "logs")
    c["impl_runner"]["worktree_base"] = str(tmp_path / "worktrees")
    os.makedirs(c["log_dir"], exist_ok=True)
    return c


def _make_approved_task(db_conn):
    task_id = task_mod.submit_task(db_conn, "bug_fix", "CS8625 null warning", "low")
    task_mod.approve_task(db_conn, task_id)
    return task_id


def _patch_worktree(monkeypatch, tmp_path, base_commit="abc1234"):
    """Make worktree_manager use a tmp path and fake git."""
    wt_path = str(tmp_path / "wt")
    os.makedirs(wt_path, exist_ok=True)

    def fake_git(args, cwd=None, check=True):
        r = types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if args[:2] == ["rev-parse", "--verify"]:
            r.stdout = base_commit + "\n"
        return r

    monkeypatch.setattr(wm_mod, "_git_cmd", fake_git)
    monkeypatch.setattr(wm_mod, "_REPO_ROOT", str(tmp_path / "repo"))
    return wt_path


def _patch_scope(monkeypatch, changed_files=None, ok=True):
    """Patch scope_guard so it returns a fixed result without git subprocess."""
    from core.scope_guard import ChangedFile, ScopeResult

    if changed_files is None:
        changed_files = [ChangedFile("ValueMapper/ValueMapperCore/ValueMapper.cs", "M")]

    def fake_get(worktree_path, base_commit):
        return changed_files

    def fake_check(files, allowed, protected, worktree_path):
        if ok:
            return ScopeResult(ok=True)
        return ScopeResult(ok=False, violations=["README.md"])

    monkeypatch.setattr(sg_mod, "get_changed_files", fake_get)
    monkeypatch.setattr("core.impl_runner.scope_guard.get_changed_files", fake_get)
    monkeypatch.setattr("core.impl_runner.scope_guard.check_scope", fake_check)


# ── Dry-run ───────────────────────────────────────────────────────────────────

def test_dry_run_no_quota_no_attempt_no_worktree(db_conn, cfg, tmp_path, monkeypatch):
    cfg["dry_run"] = True
    task_id = _make_approved_task(db_conn)
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(),
                                build_adapter=MockBuildAdapter())
    assert result.status == "dry_run"
    assert db_conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == 0
    assert db_conn.execute("SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_impl'").fetchone()[0] == 0


# ── Approval gate ─────────────────────────────────────────────────────────────

def test_pending_task_blocked_before_lock(db_conn, cfg):
    task_id = task_mod.submit_task(db_conn, "bug_fix", "pending task", "low")
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(),
                                build_adapter=MockBuildAdapter())
    assert result.status == "blocked"
    assert "not eligible" in (result.error or "")


# ── Isolation gate ────────────────────────────────────────────────────────────

def test_isolation_not_verified_blocks(db_conn, cfg):
    cfg["impl_runner"]["isolation_verified"] = False
    task_id = _make_approved_task(db_conn)
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(),
                                build_adapter=MockBuildAdapter())
    assert result.status == "blocked"
    assert "isolation_verified" in (result.error or "")


# ── Quota ─────────────────────────────────────────────────────────────────────

def test_quota_exhausted_blocks(db_conn, cfg):
    from core.quota import ist_date_str, ist_week_start_str
    today = ist_date_str()
    week = ist_week_start_str()
    # Fill daily_impl quota with today's date so the check fires
    for i in range(3):
        db_conn.execute(
            "INSERT INTO quota_log (date_ist, week_start, counter_type, task_id, recorded_at) "
            "VALUES (?,?,'daily_impl',?,?)",
            (today, week, f"other-task-{i}", f"{today}T00:00:00+05:30"),
        )
    db_conn.commit()
    task_id = _make_approved_task(db_conn)
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(),
                                build_adapter=MockBuildAdapter())
    assert result.status == "quota_exhausted"


# ── Quota + attempt atomicity ─────────────────────────────────────────────────

def test_quota_and_attempt_in_single_commit(db_conn, cfg, tmp_path, monkeypatch):
    _patch_worktree(monkeypatch, tmp_path)
    _patch_scope(monkeypatch)
    task_id = _make_approved_task(db_conn)
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(response="fix done"),
                                build_adapter=MockBuildAdapter())
    # Both attempt and quota log row exist after success
    attempts = db_conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
    quota_rows = db_conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_impl'"
    ).fetchone()[0]
    assert attempts == 1
    assert quota_rows == 1


# ── Retry does not consume extra quota slot ───────────────────────────────────

def test_retry_does_not_add_extra_quota_slot(db_conn, cfg, tmp_path, monkeypatch):
    _patch_worktree(monkeypatch, tmp_path)
    _patch_scope(monkeypatch)

    # First attempt: claude fails
    task_id = _make_approved_task(db_conn)
    run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                       claude_adapter=MockClaudeAdapter(returncode=1, error_msg="fail"),
                       build_adapter=MockBuildAdapter())
    # Quota slot = 1 after first attempt
    assert db_conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_impl' AND task_id=?", (task_id,)
    ).fetchone()[0] == 1

    # Retry: claude succeeds
    task_mod.update_task_status(db_conn, task_id, "failed")  # mark eligible for retry
    run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                       claude_adapter=MockClaudeAdapter(response="fix"),
                       build_adapter=MockBuildAdapter())
    # Still only 1 quota slot consumed (not 2)
    assert db_conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_impl' AND task_id=?", (task_id,)
    ).fetchone()[0] == 1
    # 2 attempt records
    assert db_conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE task_id=?", (task_id,)
    ).fetchone()[0] == 2


# ── Attempt limit ─────────────────────────────────────────────────────────────

def test_attempt_limit_reached_marks_exhausted(db_conn, cfg, tmp_path, monkeypatch):
    _patch_worktree(monkeypatch, tmp_path)
    _patch_scope(monkeypatch)
    task_id = _make_approved_task(db_conn)

    # 2 failing attempts
    for _ in range(2):
        run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                           claude_adapter=MockClaudeAdapter(returncode=1, error_msg="fail"),
                           build_adapter=MockBuildAdapter())
        task_mod.update_task_status(db_conn, task_id, "failed")

    # Third call should report exhausted without creating a new attempt
    before = db_conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(),
                                build_adapter=MockBuildAdapter())
    assert result.status == "exhausted"
    assert db_conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == before


# ── Circuit breaker ───────────────────────────────────────────────────────────

def test_circuit_breaker_blocks(db_conn, cfg):
    from core import circuit_breaker as cb_mod
    cb_mod.record_outcome(db_conn, "rate_limited", ["rate limit"], 1, "rate limit")
    task_id = _make_approved_task(db_conn)
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(),
                                build_adapter=MockBuildAdapter())
    assert result.status == "blocked"


# ── Pause ─────────────────────────────────────────────────────────────────────

def test_pause_blocks(db_conn, cfg):
    from core import state as state_mod
    state_mod.set_paused(db_conn, True)
    task_id = _make_approved_task(db_conn)
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(),
                                build_adapter=MockBuildAdapter())
    assert result.status == "blocked"


# ── Rate limit ────────────────────────────────────────────────────────────────

def test_rate_limit_opens_circuit_breaker(db_conn, cfg, tmp_path, monkeypatch):
    _patch_worktree(monkeypatch, tmp_path)
    _patch_scope(monkeypatch)
    task_id = _make_approved_task(db_conn)
    result = run_implementation(
        db_conn, cfg, task_id, _BUG_CTX,
        claude_adapter=MockClaudeAdapter(returncode=1, error_msg="rate limit exceeded"),
        build_adapter=MockBuildAdapter(),
    )
    assert result.status == "rate_limited"
    from core import circuit_breaker as cb_mod
    with pytest.raises(cb_mod.CircuitBreakerOpen):
        cb_mod.check_open(db_conn)


# ── Scope violation ───────────────────────────────────────────────────────────

def test_scope_violation_marks_task_blocked(db_conn, cfg, tmp_path, monkeypatch):
    _patch_worktree(monkeypatch, tmp_path)
    _patch_scope(monkeypatch, ok=False)
    task_id = _make_approved_task(db_conn)
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(response="done"),
                                build_adapter=MockBuildAdapter())
    assert result.status == "blocked"
    assert task_mod.get_task(db_conn, task_id)["status"] == "blocked"


# ── Build failure ─────────────────────────────────────────────────────────────

def test_build_failure_preserves_worktree(db_conn, cfg, tmp_path, monkeypatch):
    _patch_worktree(monkeypatch, tmp_path)
    _patch_scope(monkeypatch)
    task_id = _make_approved_task(db_conn)
    result = run_implementation(
        db_conn, cfg, task_id, _BUG_CTX,
        claude_adapter=MockClaudeAdapter(response="done"),
        build_adapter=MockBuildAdapter(build_result=BuildResult(
            exit_code=1, stdout="", stderr="error CS8625: remaining warning")),
    )
    assert result.status == "failed"
    assert result.worktree_path is not None
    # Worktree not removed
    rows = db_conn.execute(
        "SELECT removed_at FROM worktrees WHERE task_id=?", (task_id,)
    ).fetchall()
    assert any(r["removed_at"] is None for r in rows)


# ── Test failure on second attempt → exhausted, no PR draft ──────────────────

def test_failed_second_attempt_no_pr_draft(db_conn, cfg, tmp_path, monkeypatch):
    _patch_worktree(monkeypatch, tmp_path)
    _patch_scope(monkeypatch)
    failing_test = MockBuildAdapter(
        build_result=BuildResult(exit_code=0, stdout="Build ok", stderr=""),
        test_result=BuildResult(exit_code=1, stdout="Failed: 1", stderr=""),
    )
    task_id = _make_approved_task(db_conn)

    # Attempt 1: test fails
    r1 = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                            claude_adapter=MockClaudeAdapter(response="fix1"),
                            build_adapter=failing_test)
    assert r1.status == "failed"
    assert get_pr_draft(db_conn, task_id) is None

    # Allow retry
    task_mod.update_task_status(db_conn, task_id, "failed")

    # Attempt 2: test fails again → exhausted
    r2 = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                            claude_adapter=MockClaudeAdapter(response="fix2"),
                            build_adapter=failing_test)
    assert r2.status == "failed"
    assert task_mod.get_task(db_conn, task_id)["status"] == "exhausted"
    assert get_pr_draft(db_conn, task_id) is None  # no PR draft created


# ── Success ───────────────────────────────────────────────────────────────────

def test_success_creates_pr_draft(db_conn, cfg, tmp_path, monkeypatch):
    _patch_worktree(monkeypatch, tmp_path)
    _patch_scope(monkeypatch)
    task_id = _make_approved_task(db_conn)
    result = run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                                claude_adapter=MockClaudeAdapter(response="fix done"),
                                build_adapter=MockBuildAdapter())
    assert result.status == "succeeded"
    assert result.pr_draft_id is not None
    draft = get_pr_draft(db_conn, task_id)
    assert draft is not None
    assert "CS8625" in draft["title"]


# ── Model read from config ────────────────────────────────────────────────────

def test_model_from_config_not_hardcoded(db_conn, cfg, tmp_path, monkeypatch):
    _patch_worktree(monkeypatch, tmp_path)
    _patch_scope(monkeypatch)
    cfg["impl_runner"]["model"] = "claude-custom-alias"
    task_id = _make_approved_task(db_conn)
    adapter = MockClaudeAdapter(response="done")
    run_implementation(db_conn, cfg, task_id, _BUG_CTX,
                       claude_adapter=adapter, build_adapter=MockBuildAdapter())
    # Verify the adapter was called with our custom model
    assert len(adapter.calls) > 0
    assert adapter.calls[0]["model"] == "claude-custom-alias"


# ── _derive_status ────────────────────────────────────────────────────────────

def test_derive_status_last_attempt_is_exhausted():
    assert _derive_status(2, 2) == "exhausted"


def test_derive_status_first_attempt_is_failed():
    assert _derive_status(1, 2) == "failed"
