"""Tests for worktree_manager — git commands monkeypatched."""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from core.db import get_connection, init_schema, init_schema_v3
from core import worktree_manager as wm_mod
from core.worktree_manager import (
    WorktreeError,
    _resolve_worktree_base,
    create_worktree,
    get_existing_worktree,
    list_owned_worktrees,
    recover_missing_worktrees,
    remove_worktree,
)


@pytest.fixture
def db_conn(tmp_path):
    c = get_connection(str(tmp_path / "test.db"))
    init_schema(c)
    init_schema_v3(c)
    yield c
    c.close()


@pytest.fixture
def cfg(tmp_path):
    # Worktree base outside repo
    wt_base = str(tmp_path / "worktrees")
    return {
        "impl_runner": {
            "worktree_base": wt_base,
            "branch_prefix": "automation/fix-",
        }
    }


def _make_git_cmd(head="abc1234def5", worktree_ok=True):
    """Return a fake _git_cmd that simulates git rev-parse and git worktree add."""
    def fake(args, cwd=None, check=True):
        result = types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if args[:2] == ["rev-parse", "--verify"]:
            result.stdout = head + "\n"
        elif args[0] == "worktree":
            if not worktree_ok:
                result.returncode = 1
                result.stderr = "already exists"
        elif args[:2] == ["status", "--porcelain"]:
            result.stdout = ""  # clean
        elif args[0] == "remove" or (len(args) >= 2 and args[1] == "remove"):
            pass
        return result
    return fake


# ── Path validation ───────────────────────────────────────────────────────────

def test_worktree_base_inside_repo_raises(tmp_path, monkeypatch):
    # Temporarily set _REPO_ROOT to tmp_path so we can test "inside" detection
    monkeypatch.setattr(wm_mod, "_REPO_ROOT", str(tmp_path))
    inside_path = str(tmp_path / "subdir" / "worktrees")
    cfg_bad = {"impl_runner": {"worktree_base": inside_path}}
    with pytest.raises(WorktreeError, match="resolves inside the repository root"):
        _resolve_worktree_base(cfg_bad)


def test_worktree_base_outside_repo_resolves(tmp_path, monkeypatch):
    monkeypatch.setattr(wm_mod, "_REPO_ROOT", str(tmp_path / "repo"))
    outside = str(tmp_path / "worktrees")
    cfg_ok = {"impl_runner": {"worktree_base": outside}}
    resolved = _resolve_worktree_base(cfg_ok)
    assert os.path.normcase(resolved) == os.path.normcase(outside)


# ── Create worktree ───────────────────────────────────────────────────────────

def test_create_worktree_records_in_db(db_conn, cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(wm_mod, "_git_cmd", _make_git_cmd(head="abc1234"))
    task_id = "task-aabbccdd"
    path, wt_id = create_worktree(db_conn, cfg, task_id)
    assert wt_id is not None
    rows = list_owned_worktrees(db_conn)
    assert len(rows) == 1
    assert rows[0]["task_id"] == task_id
    assert rows[0]["base_commit"] == "abc1234"
    assert rows[0]["removed_at"] is None


def test_create_worktree_uses_base_commit(db_conn, cfg, monkeypatch):
    monkeypatch.setattr(wm_mod, "_git_cmd", _make_git_cmd(head="deadbeef"))
    create_worktree(db_conn, cfg, "task-aabbccdd")
    row = list_owned_worktrees(db_conn)[0]
    assert row["base_commit"] == "deadbeef"


def test_create_worktree_git_failure_raises(db_conn, cfg, monkeypatch):
    monkeypatch.setattr(wm_mod, "_git_cmd", _make_git_cmd(worktree_ok=False))
    with pytest.raises(WorktreeError, match="git worktree add failed"):
        create_worktree(db_conn, cfg, "task-aabbccdd")


# ── Get existing worktree ─────────────────────────────────────────────────────

def test_get_existing_worktree_returns_none_when_absent(db_conn):
    assert get_existing_worktree(db_conn, "no-such-task") is None


def test_get_existing_worktree_returns_active_row(db_conn, cfg, monkeypatch):
    monkeypatch.setattr(wm_mod, "_git_cmd", _make_git_cmd())
    _, _ = create_worktree(db_conn, cfg, "task-aabbccdd")
    row = get_existing_worktree(db_conn, "task-aabbccdd")
    assert row is not None
    assert row["removed_at"] is None


# ── Remove worktree ───────────────────────────────────────────────────────────

def test_remove_non_owned_worktree_raises(db_conn):
    with pytest.raises(WorktreeError, match="not found in ownership table"):
        remove_worktree(db_conn, "nonexistent-id")


def test_remove_worktree_records_removed_at(db_conn, cfg, tmp_path, monkeypatch):
    # Patch git_cmd; the path won't be a real dir, so removal is path-not-exists path
    monkeypatch.setattr(wm_mod, "_git_cmd", _make_git_cmd())
    _, wt_id = create_worktree(db_conn, cfg, "task-aabbccdd")
    # Worktree dir doesn't exist (mocked); remove should succeed without real git call
    remove_worktree(db_conn, wt_id, force=True)
    rows = list_owned_worktrees(db_conn)
    assert rows[0]["removed_at"] is not None


def test_remove_refuses_when_worktree_has_changes(db_conn, cfg, tmp_path, monkeypatch):
    def dirty_git(args, cwd=None, check=True):
        r = types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if args[:2] == ["rev-parse", "--verify"]:
            r.stdout = "abc1234\n"
        elif args[0] == "worktree":
            pass  # create ok
        elif args[:2] == ["status", "--porcelain"]:
            r.stdout = " M ValueMapper.cs\x00"  # dirty
        return r

    monkeypatch.setattr(wm_mod, "_git_cmd", dirty_git)
    # Create a fake worktree dir
    wt_path = str(tmp_path / "worktrees" / "fix-task-aa")
    os.makedirs(wt_path, exist_ok=True)
    _, wt_id = create_worktree(db_conn, cfg, "task-aabbccdd")
    # Update the row's path to our real dir
    db_conn.execute("UPDATE worktrees SET path=? WHERE worktree_id=?", (wt_path, wt_id))
    db_conn.commit()

    with pytest.raises(WorktreeError, match="uncommitted changes"):
        remove_worktree(db_conn, wt_id, force=False)


# ── Recovery ──────────────────────────────────────────────────────────────────

def test_recover_missing_worktrees_marks_removed(db_conn, cfg, monkeypatch):
    monkeypatch.setattr(wm_mod, "_git_cmd", _make_git_cmd())
    _, _ = create_worktree(db_conn, cfg, "task-aabbccdd")
    # Path doesn't exist on disk (mocked, no real dir created)
    count = recover_missing_worktrees(db_conn)
    assert count == 1
    rows = list_owned_worktrees(db_conn)
    assert rows[0]["removed_at"] is not None


def test_recover_does_not_mark_existing_worktrees(db_conn, cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(wm_mod, "_git_cmd", _make_git_cmd())
    _, wt_id = create_worktree(db_conn, cfg, "task-aabbccdd")
    # Create the directory so it "exists"
    row = list_owned_worktrees(db_conn)[0]
    os.makedirs(row["path"], exist_ok=True)
    count = recover_missing_worktrees(db_conn)
    assert count == 0
