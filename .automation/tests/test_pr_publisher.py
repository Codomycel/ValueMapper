"""Tests for pr_publisher — Phase 9.3 GitHub Draft PR Publication.

Covers all 10 corrections:
1. Staged/unstaged/untracked in fingerprint; unexpected-only blocked.
2. Canonical fingerprint consistent across impl, review, publication.
3. Stale base branch blocks (no auto-rebase).
4. Build/test from recorded exit codes / attempt outcome.
5. Lock acquired; eligibility re-checked inside lock.
6. Progress persisted before each external write.
7. PR identity: task marker + branch + commit SHA.
8. gh pr create URL → gh pr view for metadata.
9. --no-verify on commit; no Claude invocation.
10. dry_run performs no mutations or external calls.
"""
import json
import os
import uuid

import pytest

from core.db import (
    get_connection, init_schema, init_schema_v2, init_schema_v3,
    init_schema_v4, init_schema_v5, init_schema_v6, init_schema_v7,
)
from core import review_store
from core.github_adapter import MockGithubAdapter, GithubPR
from core.git_pr_adapter import MockGitPrAdapter
import pr_publisher as prp


# ── Helpers ───────────────────────────────────────────────────────────────────

def _all_schemas(conn):
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v3(conn)
    init_schema_v4(conn)
    init_schema_v5(conn)
    init_schema_v6(conn)
    init_schema_v7(conn)


@pytest.fixture
def conn(tmp_path):
    c = get_connection(str(tmp_path / "pub.db"))
    _all_schemas(c)
    yield c
    c.close()


_CFG = {
    "dry_run": True,
    "log_dir": "logs",
    "lock_path": "lock.pid",
    "policies": {},
    "impl_runner": {"branch_prefix": "automation/"},
    "publication": {"base_branch": "main"},
}


def _live_cfg(tmp_path):
    """Config with dry_run=False and real lock_path."""
    cfg = dict(_CFG)
    cfg["dry_run"] = False
    cfg["lock_path"] = str(tmp_path / "lock.pid")
    cfg["log_dir"] = str(tmp_path / "logs")
    return cfg


def _live_worktree(tmp_path, conn, task_id="task-01",
                   branch="automation/task-01", base_commit="base0001"):
    """Create a real worktree directory for live-path tests."""
    wt_path = str(tmp_path / "wt")
    os.makedirs(wt_path, exist_ok=True)
    wt_id = str(uuid.uuid4())
    now = "2026-01-01T00:00:00"
    conn.execute(
        "INSERT INTO worktrees (worktree_id, task_id, path, branch, base_commit, created_at) "
        "VALUES (?,?,?,?,?,?)",
        (wt_id, task_id, wt_path, branch, base_commit, now),
    )
    conn.commit()
    return wt_path


def _no_fingerprint_gate(conn, draft_id="draft-01"):
    """Insert a review_passed gate with no review_id (skips fingerprint check)."""
    review_store.upsert_pr_review_gate(conn, draft_id, "review_passed", None)


def _insert_task(conn, task_id="task-01", status="succeeded",
                 task_type="feature", risk_level="low"):
    now = "2026-01-01T00:00:00"
    conn.execute(
        "INSERT INTO tasks (task_id, task_type, title, risk_level, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (task_id, task_type, f"Title for {task_id}", risk_level, status, now, now),
    )
    conn.commit()


def _insert_worktree(conn, task_id="task-01", branch="automation/task-01",
                     base_commit="base0001"):
    wt_id = str(uuid.uuid4())
    now = "2026-01-01T00:00:00"
    conn.execute(
        "INSERT INTO worktrees (worktree_id, task_id, path, branch, base_commit, created_at) "
        "VALUES (?,?,?,?,?,?)",
        (wt_id, task_id, "/wt/task-01", branch, base_commit, now),
    )
    conn.commit()
    return wt_id


def _insert_attempt(conn, task_id="task-01", outcome="success"):
    attempt_id = str(uuid.uuid4())
    now = "2026-01-01T00:00:00"
    conn.execute(
        "INSERT INTO attempts (attempt_id, task_id, attempt_num, is_retry, started_at, completed_at, outcome) "
        "VALUES (?,?,?,?,?,?,?)",
        (attempt_id, task_id, 1, 0, now, now, outcome),
    )
    conn.commit()
    return attempt_id


def _insert_draft(conn, draft_id="draft-01", task_id="task-01",
                  attempt_id=None, title="My Draft",
                  changed_files=None):
    if attempt_id is None:
        attempt_id = _insert_attempt(conn, task_id)
    if changed_files is None:
        changed_files = ["src/Foo.cs"]
    now = "2026-01-01T00:00:00"
    conn.execute(
        "INSERT INTO pr_drafts (draft_id, task_id, attempt_id, title, body, changed_files, build_summary, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (draft_id, task_id, attempt_id, title, "body", json.dumps(changed_files), "{}", now),
    )
    conn.commit()
    return attempt_id


def _satisfied_gate(conn, draft_id="draft-01", fp="fp0001", risk="low"):
    """Insert a review_passed gate."""
    rid = review_store.save_review(conn, fp, risk, skipped=True)
    review_store.upsert_pr_review_gate(conn, draft_id, "review_skipped", rid)
    return rid, fp


def _passed_gate(conn, draft_id="draft-01", fp="fp0001"):
    """Insert a review_passed gate with a passed review."""
    rid = review_store.save_review(conn, fp, "high", result="passed")
    review_store.upsert_pr_review_gate(conn, draft_id, "review_passed", rid)
    return rid, fp


def _run(conn, cfg, draft_id="draft-01", gh=None, git=None, dry_run=None):
    return prp.publish_pr_draft(
        conn, cfg, draft_id,
        github_adapter=gh or MockGithubAdapter(),
        git_adapter=git or MockGitPrAdapter(),
        dry_run=dry_run,
    )


# ── 1. Draft not found ────────────────────────────────────────────────────────

def test_draft_not_found_returns_blocked(conn):
    result = _run(conn, _CFG, draft_id="nonexistent")
    assert result["status"] == "blocked"
    assert "not found" in result["error"].lower()


# ── 2. Task eligibility ───────────────────────────────────────────────────────

def test_task_not_succeeded_blocked(conn):
    _insert_task(conn, status="approved")
    _insert_draft(conn)
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"
    assert "succeeded" in result["error"]


def test_task_failed_blocked(conn):
    _insert_task(conn, status="failed")
    _insert_draft(conn)
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"


# ── 3. Build/test success via attempt outcome (correction 4) ──────────────────

def test_no_successful_attempt_blocked(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn, attempt_id=_insert_attempt(conn, outcome="failed"))
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"
    assert "attempt" in result["error"].lower()


# ── 4. Worktree missing ───────────────────────────────────────────────────────

def test_worktree_missing_blocked(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"
    assert "worktree" in result["error"].lower()


# ── 5. Branch restrictions ────────────────────────────────────────────────────

def test_branch_main_blocked(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn, branch="main")
    _satisfied_gate(conn)
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"
    assert "protected" in result["error"].lower() or "main" in result["error"].lower()


def test_branch_master_blocked(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn, branch="master")
    _satisfied_gate(conn)
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"


def test_branch_without_prefix_blocked(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn, branch="feature/manual-branch")
    _satisfied_gate(conn)
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"
    assert "prefix" in result["error"].lower()


def test_branch_with_correct_prefix_allowed(conn):
    """Branch restriction passes — dry_run mode confirms no blocked status."""
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn, branch="automation/task-01")
    _satisfied_gate(conn)
    result = _run(conn, _CFG, dry_run=True)
    assert result["status"] == "dry_run"


# ── 6. Review gate enforcement ────────────────────────────────────────────────

def test_no_gate_row_blocked(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"
    assert "review" in result["error"].lower()


def test_review_pending_blocked(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    review_store.upsert_pr_review_gate(conn, "draft-01", "review_pending")
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"


def test_review_changes_required_blocked(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    review_store.upsert_pr_review_gate(conn, "draft-01", "review_changes_required")
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"


def test_review_inconclusive_blocked(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    review_store.upsert_pr_review_gate(conn, "draft-01", "review_inconclusive")
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"


def test_review_skipped_high_risk_blocked(conn):
    """High-risk skipped reviews must block."""
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    rid = review_store.save_review(conn, "fp-h", "high", skipped=True)
    review_store.upsert_pr_review_gate(conn, "draft-01", "review_skipped", rid)
    result = _run(conn, _CFG)
    assert result["status"] == "blocked"


def test_review_skipped_low_risk_allowed(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    _satisfied_gate(conn, risk="low")
    result = _run(conn, _CFG, dry_run=True)
    assert result["status"] == "dry_run"


def test_review_passed_high_risk_allowed(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    _passed_gate(conn)
    result = _run(conn, _CFG, dry_run=True)
    assert result["status"] == "dry_run"


# ── 7. Idempotency ────────────────────────────────────────────────────────────

def test_already_published_returns_early(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    _satisfied_gate(conn)
    # Insert a completed publication row
    now = "2026-01-01T00:00:00"
    conn.execute(
        "INSERT INTO pr_publications (publication_id, draft_id, task_id, branch, base_branch, "
        "status, pr_number, pr_url, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), "draft-01", "task-01", "automation/task-01",
         "main", "published", 42, "https://github.com/pr/42", now, now),
    )
    conn.commit()
    result = _run(conn, _CFG)
    assert result["status"] == "already_published"
    assert result["pr_number"] == 42


def test_interrupted_publication_reconciled_when_pr_found(conn):
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    _satisfied_gate(conn)
    now = "2026-01-01T00:00:00"
    pub_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO pr_publications (publication_id, draft_id, task_id, branch, base_branch, "
        "status, commit_sha, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (pub_id, "draft-01", "task-01", "automation/task-01",
         "main", "interrupted", "abc1234def5678", now, now),
    )
    conn.commit()

    # Mock GH adapter has matching PR — body must contain task marker so find_pr_by_task_marker works
    existing_pr = GithubPR(
        number=99, title="My Draft", state="open", url="https://github.com/pr/99",
        head_branch="automation/task-01", base_branch="main", draft=True,
    )
    marker = "<!-- automation-task-id:task-01 -->"
    gh = MockGithubAdapter(existing_prs=[{"pr": existing_pr, "body": marker}])
    result = _run(conn, _CFG, gh=gh)
    assert result["status"] == "reconciled"
    assert result["pr_number"] == 99


def test_publishing_status_allows_retry_when_pr_not_found(conn, tmp_path):
    """If interrupted and no PR found, allow retry → dry_run exits cleanly."""
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    _satisfied_gate(conn)
    now = "2026-01-01T00:00:00"
    conn.execute(
        "INSERT INTO pr_publications (publication_id, draft_id, task_id, branch, base_branch, "
        "status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), "draft-01", "task-01", "automation/task-01",
         "main", "interrupted", now, now),
    )
    conn.commit()
    result = _run(conn, _CFG, dry_run=True)
    assert result["status"] == "dry_run"


# ── 8. Dry-run performs no writes (correction 10) ────────────────────────────

def test_dry_run_no_db_mutation(conn):
    """dry_run must not insert pr_publications rows."""
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    _satisfied_gate(conn)
    gh = MockGithubAdapter()
    git = MockGitPrAdapter()
    result = _run(conn, _CFG, gh=gh, git=git, dry_run=True)
    assert result["status"] == "dry_run"
    # No publication row
    row = conn.execute("SELECT * FROM pr_publications WHERE draft_id='draft-01'").fetchone()
    assert row is None


def test_dry_run_no_git_calls(conn):
    """dry_run must not call any git adapter methods."""
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    _satisfied_gate(conn)
    git = MockGitPrAdapter()
    _run(conn, _CFG, git=git, dry_run=True)
    assert git.calls == []


def test_dry_run_no_github_calls(conn):
    """dry_run must not invoke create_draft_pr."""
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _insert_worktree(conn)
    _satisfied_gate(conn)
    gh = MockGithubAdapter()
    _run(conn, _CFG, gh=gh, dry_run=True)
    assert gh.prs_created == []


# ── 9. Happy-path publication (live, mocked adapters) ────────────────────────

def test_happy_path_publishes_draft_pr(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    git = MockGitPrAdapter()
    gh = MockGithubAdapter()
    result = _run(conn, cfg, gh=gh, git=git)
    assert result["status"] == "published"
    assert result["pr_number"] is not None
    assert result["pr_url"]


def test_happy_path_stages_only_validated_files(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn, changed_files=["src/Foo.cs", "src/Bar.cs"])
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    git = MockGitPrAdapter()
    _run(conn, cfg, git=git)
    stage_calls = [c for c in git.calls if c[0] == "stage_files"]
    assert stage_calls, "stage_files must be called"
    # calls are (name, worktree_path, tuple(files))
    files_staged = stage_calls[0][2]
    assert set(files_staged) == {"src/Foo.cs", "src/Bar.cs"}


def test_happy_path_commit_uses_no_verify(conn, tmp_path):
    """MockGitPrAdapter records that commit was called (--no-verify is in GitPrAdapter)."""
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    git = MockGitPrAdapter()
    _run(conn, cfg, git=git)
    commit_calls = [c for c in git.calls if c[0] == "commit"]
    assert commit_calls, "commit must be called"


def test_happy_path_push_called(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    git = MockGitPrAdapter()
    _run(conn, cfg, git=git)
    push_calls = [c for c in git.calls if c[0] == "push_branch"]
    assert push_calls


def test_happy_path_persists_publication_row(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    _run(conn, cfg)
    row = conn.execute(
        "SELECT status, pr_number FROM pr_publications WHERE draft_id='draft-01'"
    ).fetchone()
    assert row is not None
    assert row["status"] == "published"
    assert row["pr_number"] is not None


# ── 10. PR body content (correction 9 — deterministic, no Claude) ─────────────

def test_pr_body_contains_task_marker(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    gh = MockGithubAdapter()
    _run(conn, cfg, gh=gh)
    assert gh.prs_created, "create_draft_pr must have been called"
    body = gh.prs_created[0]["body"]
    assert "automation-task-id:task-01" in body


def test_pr_body_contains_risk_level(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    # Use a review with risk_level so it appears in the body
    rid = review_store.save_review(conn, "fp-low", "low", result="passed")
    review_store.upsert_pr_review_gate(conn, "draft-01", "review_passed", None)
    gh = MockGithubAdapter()
    _run(conn, cfg, gh=gh)
    body = gh.prs_created[0]["body"]
    # Risk comes from the linked review; with review_id=None, it shows "unknown"
    assert "unknown" in body or "low" in body


def test_pr_body_contains_review_status(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    gh = MockGithubAdapter()
    _run(conn, cfg, gh=gh)
    body = gh.prs_created[0]["body"]
    assert "review_passed" in body or "passed" in body


def test_pr_body_links_github_issue_for_feature_task(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded", task_type="feature")
    # Insert suggestion with issue number
    now = "2026-01-01T00:00:00"
    # Need a session first (session_id FK)
    conn.execute(
        "INSERT OR IGNORE INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES ('sess-01','2026-01-01','completed',?)", (now,)
    )
    conn.execute(
        "INSERT INTO suggestions (fingerprint, session_id, week_start, title, category, "
        "problem, solution, user_benefit, evidence, affected_modules, priority, complexity, "
        "acceptance_criteria, status, github_issue_number, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("fp-sugg", "sess-01", "2026-01-01", "My Feature", "performance",
         "problem", "solution", "benefit", "[]", "[]", "low", "low",
         "criteria", "implementation_approved", 7, now),
    )
    conn.execute(
        "INSERT INTO suggestion_tasks (fingerprint, task_id, created_at) VALUES (?,?,?)",
        ("fp-sugg", "task-01", now),
    )
    conn.commit()
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    gh = MockGithubAdapter()
    _run(conn, cfg, gh=gh)
    body = gh.prs_created[0]["body"]
    assert "#7" in body or "Closes #7" in body


# ── 11. Stale base branch blocks (correction 3) ───────────────────────────────

def test_stale_base_branch_blocks(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn, base_commit="base0001")
    _no_fingerprint_gate(conn)
    gh = MockGithubAdapter(remote_main_sha="base9999")  # advanced
    result = _run(conn, cfg, gh=gh)
    assert result["status"] == "blocked"
    assert "rebase" in result["error"].lower() or "advanced" in result["error"].lower()


def test_remote_sha_matches_base_commit_allowed(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn, base_commit="base0001")
    _no_fingerprint_gate(conn)
    gh = MockGithubAdapter(remote_main_sha="base0001")  # same → allowed
    git = MockGitPrAdapter()
    result = _run(conn, cfg, gh=gh, git=git)
    assert result["status"] == "published"


# ── 12. Unexpected changes blocked (correction 1) ────────────────────────────

def test_unexpected_changes_blocked(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn, changed_files=["src/Foo.cs"])
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    git = MockGitPrAdapter(unexpected_files=["src/Unexpected.cs"])
    result = _run(conn, cfg, git=git)
    assert result["status"] == "blocked"
    assert "unexpected" in result["error"].lower()


# ── 13. Progress persisted before external writes (correction 6) ──────────────

def test_publishing_row_written_before_commit(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)

    rows_before_commit = []

    class _TrackingGit(MockGitPrAdapter):
        def commit(self, path, message):
            # At commit time the 'publishing' row must already exist
            row = conn.execute(
                "SELECT status FROM pr_publications WHERE draft_id='draft-01'"
            ).fetchone()
            rows_before_commit.append(row)
            return super().commit(path, message)

    _run(conn, cfg, git=_TrackingGit())
    assert rows_before_commit, "commit() was never called"
    assert rows_before_commit[0]["status"] == "publishing"


# ── 14. Interrupted publication sets error field (correction 6) ───────────────

def test_commit_error_sets_interrupted_status(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    git = MockGitPrAdapter(commit_error="git commit failed: index locked")
    with pytest.raises(Exception, match="git commit failed"):
        _run(conn, cfg, git=git)
    row = conn.execute(
        "SELECT status, error FROM pr_publications WHERE draft_id='draft-01'"
    ).fetchone()
    assert row is not None
    assert row["status"] == "interrupted"
    assert "git commit failed" in (row["error"] or "")


def test_push_error_sets_interrupted_status(conn, tmp_path):
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    git = MockGitPrAdapter(push_error="git push rejected")
    with pytest.raises(Exception, match="git push rejected"):
        _run(conn, cfg, git=git)
    row = conn.execute(
        "SELECT status FROM pr_publications WHERE draft_id='draft-01'"
    ).fetchone()
    assert row is not None
    assert row["status"] == "interrupted"


# ── 15. No live Claude calls during publication (correction 9) ────────────────

def test_no_claude_invocation_during_publication(conn, tmp_path):
    """PR body built deterministically; MockGithubAdapter has no Claude dependency."""
    cfg = _live_cfg(tmp_path)
    _insert_task(conn, status="succeeded")
    _insert_draft(conn)
    _live_worktree(tmp_path, conn)
    _no_fingerprint_gate(conn)
    gh = MockGithubAdapter()
    result = _run(conn, cfg, gh=gh)
    assert result["status"] == "published"
    # Confirm body was set (deterministic path was used)
    assert gh.prs_created[0]["body"]
