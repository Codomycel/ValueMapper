"""Tests for bug_fixer orchestrator — approval gate, task creation, delegation."""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from core.db import get_connection, init_schema, init_schema_v2, init_schema_v3, init_schema_v7
from core.build_runner import MockBuildAdapter
from core.bug_store import approve_bug, get_bug, save_bug
from core.claude_adapter import MockClaudeAdapter
from core.diagnostic_parser import RawFinding
from core import task as task_mod
from core import scope_guard as sg_mod
from core import worktree_manager as wm_mod
from bug_fixer import run_bug_fix


_CFG_BASE = {
    "dry_run": False,
    "lock_path": "",
    "log_dir": "",
    "circuit_breaker": {
        "max_consecutive_failures": 3,
        "rate_limit_error_patterns": ["rate limit"],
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
    c = {k: v for k, v in _CFG_BASE.items()}
    c["impl_runner"] = dict(_CFG_BASE["impl_runner"])
    c["lock_path"] = str(tmp_path / "ctrl.lock")
    c["log_dir"] = str(tmp_path / "logs")
    c["impl_runner"]["worktree_base"] = str(tmp_path / "worktrees")
    os.makedirs(c["log_dir"], exist_ok=True)
    return c


def _make_bug(db_conn, **kw):
    defaults = dict(source="build", classification="confirmed", severity="high",
                    title="CS8625 null warning", description="Cannot convert null",
                    file_path="ValueMapper.cs", evidence=["line 122"])
    defaults.update(kw)
    return save_bug(db_conn, RawFinding(**defaults))


def _patch_impl(monkeypatch, tmp_path):
    """Patch worktree and scope so impl_runner completes without real git/subprocess."""
    wt_path = str(tmp_path / "wt")
    os.makedirs(wt_path, exist_ok=True)

    def fake_git(args, cwd=None, check=True):
        r = types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if args[:2] == ["rev-parse", "--verify"]:
            r.stdout = "abc1234\n"
        return r

    monkeypatch.setattr(wm_mod, "_git_cmd", fake_git)
    monkeypatch.setattr(wm_mod, "_REPO_ROOT", str(tmp_path / "repo"))

    from core.scope_guard import ChangedFile, ScopeResult
    monkeypatch.setattr(
        "core.impl_runner.scope_guard.get_changed_files",
        lambda wp, bc: [ChangedFile("ValueMapper/ValueMapperCore/ValueMapper.cs", "M")]
    )
    monkeypatch.setattr(
        "core.impl_runner.scope_guard.check_scope",
        lambda files, allowed, protected, wp: ScopeResult(ok=True)
    )


# ── Approval gate ─────────────────────────────────────────────────────────────

def test_pending_approval_bug_blocked(db_conn, cfg):
    bug_id = _make_bug(db_conn)
    result = run_bug_fix(db_conn, cfg, bug_id,
                         claude_adapter=MockClaudeAdapter(),
                         build_adapter=MockBuildAdapter())
    assert result["status"] == "blocked"
    assert "approve" in result["error"].lower()


# ── Task creation ─────────────────────────────────────────────────────────────

def test_approved_bug_no_task_creates_pending_task(db_conn, cfg):
    bug_id = _make_bug(db_conn)
    approve_bug(db_conn, bug_id)
    result = run_bug_fix(db_conn, cfg, bug_id,
                         claude_adapter=MockClaudeAdapter(),
                         build_adapter=MockBuildAdapter())
    assert result["status"] == "pending_approval"
    assert result["task_id"] is not None
    task = task_mod.get_task(db_conn, result["task_id"])
    assert task["status"] == "pending"
    # Bug now references the task
    assert get_bug(db_conn, bug_id)["task_id"] == result["task_id"]


def test_task_creation_idempotent(db_conn, cfg):
    bug_id = _make_bug(db_conn)
    approve_bug(db_conn, bug_id)
    r1 = run_bug_fix(db_conn, cfg, bug_id,
                     claude_adapter=MockClaudeAdapter(), build_adapter=MockBuildAdapter())
    r2 = run_bug_fix(db_conn, cfg, bug_id,
                     claude_adapter=MockClaudeAdapter(), build_adapter=MockBuildAdapter())
    assert r1["task_id"] == r2["task_id"]
    tasks = db_conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
    assert tasks == 1


# ── Pending task blocked ──────────────────────────────────────────────────────

def test_pending_task_blocks_fix(db_conn, cfg):
    bug_id = _make_bug(db_conn)
    approve_bug(db_conn, bug_id)
    r1 = run_bug_fix(db_conn, cfg, bug_id,
                     claude_adapter=MockClaudeAdapter(), build_adapter=MockBuildAdapter())
    # Task is pending; re-invoke should block
    r2 = run_bug_fix(db_conn, cfg, bug_id,
                     claude_adapter=MockClaudeAdapter(), build_adapter=MockBuildAdapter())
    assert r2["status"] == "blocked"
    assert "pending" in r2["error"].lower()


# ── Full run: approved bug + approved task ────────────────────────────────────

def test_approved_bug_and_task_runs_impl(db_conn, cfg, tmp_path, monkeypatch):
    _patch_impl(monkeypatch, tmp_path)
    bug_id = _make_bug(db_conn)
    approve_bug(db_conn, bug_id)
    r1 = run_bug_fix(db_conn, cfg, bug_id,
                     claude_adapter=MockClaudeAdapter(), build_adapter=MockBuildAdapter())
    task_id = r1["task_id"]
    task_mod.approve_task(db_conn, task_id)

    result = run_bug_fix(db_conn, cfg, bug_id,
                         claude_adapter=MockClaudeAdapter(response="fix"),
                         build_adapter=MockBuildAdapter())
    assert result["status"] == "succeeded"
    assert get_bug(db_conn, bug_id)["status"] == "succeeded"


# ── Dry-run propagation ───────────────────────────────────────────────────────

def test_dry_run_propagated_to_impl_runner(db_conn, cfg, tmp_path, monkeypatch):
    _patch_impl(monkeypatch, tmp_path)
    cfg["dry_run"] = True
    bug_id = _make_bug(db_conn)
    approve_bug(db_conn, bug_id)
    r1 = run_bug_fix(db_conn, cfg, bug_id,
                     claude_adapter=MockClaudeAdapter(), build_adapter=MockBuildAdapter())
    # Task was just created, need to approve it
    if r1["status"] == "pending_approval":
        task_mod.approve_task(db_conn, r1["task_id"])
    result = run_bug_fix(db_conn, cfg, bug_id,
                         claude_adapter=MockClaudeAdapter(response="fix"),
                         build_adapter=MockBuildAdapter())
    assert result["status"] == "dry_run"
    assert db_conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == 0


# ── impl_runner failure updates bug status ────────────────────────────────────

def test_impl_failure_updates_bug_status(db_conn, cfg, tmp_path, monkeypatch):
    _patch_impl(monkeypatch, tmp_path)
    bug_id = _make_bug(db_conn)
    approve_bug(db_conn, bug_id)
    r1 = run_bug_fix(db_conn, cfg, bug_id,
                     claude_adapter=MockClaudeAdapter(), build_adapter=MockBuildAdapter())
    task_mod.approve_task(db_conn, r1["task_id"])

    result = run_bug_fix(db_conn, cfg, bug_id,
                         claude_adapter=MockClaudeAdapter(returncode=1, error_msg="fail"),
                         build_adapter=MockBuildAdapter())
    assert result["status"] == "failed"
    assert get_bug(db_conn, bug_id)["status"] == "failed"


# ── Unknown bug ───────────────────────────────────────────────────────────────

def test_unknown_bug_id_returns_error(db_conn, cfg):
    result = run_bug_fix(db_conn, cfg, "nonexistent-bug",
                         claude_adapter=MockClaudeAdapter(),
                         build_adapter=MockBuildAdapter())
    assert result["status"] == "error"
