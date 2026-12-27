"""Write-identity gate, lock waiting, stale patch parking, SHA pinning, docs impact."""
import subprocess
import threading

import pytest

import controller
from core import github_identity as gi
from core.docs_impact import affected_docs
from core.git_pr_adapter import GitPrAdapter, GitPrError
from core.github_adapter import GhCliAdapter, GithubAdapterError, MockGithubAdapter
from core.lock import ControllerLock, LockAcquisitionError
from core.pr_merger import merge_approved_pr


def _proc(stdout="", rc=0):
    return subprocess.CompletedProcess([], rc, stdout=stdout, stderr="")


@pytest.mark.parametrize("write", [
    lambda a: a.close_issue(1, "c"),
    lambda a: a.merge_pr(1),
    lambda a: a.create_draft_pr("t", "b", "automation/x"),
    lambda a: a.push_branch("automation/x"),
])
def test_wrong_login_blocks_every_write(monkeypatch, write):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return _proc("someone-else")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(GithubAdapterError, match="refusing to write"):
        write(GhCliAdapter())
    assert calls == [["gh", "api", "user", "--jq", ".login"]]


def test_git_push_refuses_foreign_remote(monkeypatch, tmp_path):
    def fake_run(cmd, **kwargs):
        assert "push" != cmd[1], "must not push"
        return _proc("jeevasusej" if cmd[0] == "gh" else "https://github.com/other/ValueMapper.git")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(GitPrError, match="refusing to push"):
        GitPrAdapter().push_branch(str(tmp_path), "automation/x")


def test_gh_env_uses_isolated_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("GH_CONFIG_DIR", "office")
    monkeypatch.setenv("GH_TOKEN", "t")
    gi.apply_gh_env()
    import os
    assert os.environ["GH_CONFIG_DIR"] == str(tmp_path / "ValueMapper-gh")
    assert "GH_TOKEN" not in os.environ


def test_lock_waits_for_the_holder(tmp_path, monkeypatch):
    monkeypatch.setattr(ControllerLock, "poll_seconds", 0.05)
    monkeypatch.setattr(ControllerLock, "_is_stale", lambda self: False)
    path = tmp_path / "c.lock"
    path.write_text("1")
    with pytest.raises(LockAcquisitionError):
        with ControllerLock(str(path), wait_seconds=0):
            pass
    threading.Timer(0.2, path.unlink).start()
    with ControllerLock(str(path), wait_seconds=5):
        assert path.exists()


def test_unappliable_patch_is_reported_stale_and_branch_removed(monkeypatch, tmp_path):
    calls = []

    def fake_git(args, cwd):
        calls.append(args)
        if args[:2] == ["worktree", "add"]:
            import os
            os.makedirs(args[4])
        return (1, "", "patch does not apply") if args[0] == "apply" else (0, "", "")

    monkeypatch.setattr(controller, "_git", fake_git)
    monkeypatch.setattr(controller, "verify_write_identity", lambda: None)
    monkeypatch.setattr(controller, "verify_push_remote", lambda cwd: None)
    result = controller._apply_and_push_candidate(
        "d", "automation/candidate/t", str(tmp_path), "patch123", "t")
    assert result["status"] == "stale_patch"
    assert calls[1][-1] == "origin/main"
    assert ["branch", "-D", "automation/candidate/t"] in calls
    assert not any(c[0] == "push" for c in calls)


def test_merge_is_pinned_to_the_checked_head(tmp_path):
    seen = {}

    class Adapter(MockGithubAdapter):
        def get_pr_head_sha(self, pr_number):
            return "abc123"

        def merge_pr(self, pr_number, merge_method="merge", head_sha=None):
            seen["sha"] = head_sha
            return {"sha": "m"}

    adapter = Adapter(reviews={1: [{"state": "APPROVED", "author": {"login": "human"}}]},
                      check_runs={1: [{"name": "b", "status": "completed", "conclusion": "success"}]})
    from core.db import get_connection, init_schema_v11
    conn = get_connection(str(tmp_path / "s.db"))
    init_schema_v11(conn)
    result = merge_approved_pr(conn, {}, adapter, 1, "bot", "t", dry_run=False)
    assert result["status"] == "merged" and seen["sha"] == "abc123"


def test_docs_affected_ignores_docs_only_changes():
    assert affected_docs(["README.md", ".claude/knowledge/architecture.md"]) == []
    assert ".claude/knowledge/architecture.md" in affected_docs(
        ["ValueMapper/ValueMapperCore/ValueMapper.cs"])


def test_merge_ready_closes_only_the_tasks_own_issue(tmp_path, monkeypatch):
    import argparse
    cfg = {"dry_run": False, "db_path": str(tmp_path / "s.db"),
           "impl_runner": {"auto_merge_enabled": True, "pr_author_login": "bot"}}
    conn = controller._db(cfg)
    conn.execute("PRAGMA foreign_keys=OFF")
    for source_id, number in (("other", 1), ("mine", 2)):
        conn.execute("INSERT INTO github_issue_records (record_id, source_type, source_id, "
                     "fingerprint, issue_number, repo, status, created_at) "
                     "VALUES (?,'bug',?,?,?,'r','published','x')",
                     (source_id, source_id, source_id, number))
    conn.execute("INSERT INTO task_admission_records VALUES ('a','bug','mine','t','admitted','r','x')")
    conn.execute("INSERT INTO pr_publications (publication_id, draft_id, task_id, branch, "
                 "base_branch, pr_number, status, diff_fingerprint, created_at, updated_at) "
                 "VALUES ('p','d','t','b','main',9,'published','f','x','x')")
    conn.commit()
    linked = []
    monkeypatch.setattr(controller, "GhCliAdapter", MockGithubAdapter)
    monkeypatch.setattr(controller, "_check_emergency_stop", lambda: None)
    monkeypatch.setattr(controller, "merge_approved_pr",
                        lambda *a, **k: linked.append(k["linked_issue_number"])
                        or {"status": "blocked", "reason": "r"})
    controller.cmd_merge_ready(argparse.Namespace(dry_run=False, trigger="manual"), cfg)
    assert linked == [2]


def test_stop_today_blocks_scheduled_commands(tmp_path, monkeypatch, capsys):
    cfg = {"db_path": str(tmp_path / "s.db")}
    monkeypatch.setattr(controller, "load_config", lambda **k: cfg)
    monkeypatch.setattr(controller, "apply_gh_env", lambda: None)
    monkeypatch.setattr(controller, "is_stopped_today", lambda c: True)
    monkeypatch.setattr(controller, "_EMERGENCY_STOP_FILE", str(tmp_path / "none"))
    monkeypatch.setattr(controller, "cmd_run_queue", lambda *a: pytest.fail("must not run"))
    monkeypatch.setattr("sys.argv", ["controller", "run-queue", "--trigger", "scheduled"])
    controller.main()
    assert "Stop Today" in capsys.readouterr().out
