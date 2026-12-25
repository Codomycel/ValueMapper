"""Tests for core/pr_merger.py."""
import sys
import os
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.pr_merger import get_approval_status, check_ci_passing, merge_approved_pr
from core.github_adapter import MockGithubAdapter, GithubAdapterError
from core.db import (
    get_connection, init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
    init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8,
    init_schema_v9, init_schema_v10, init_schema_v11,
)


def _approval(login="alice", state="APPROVED", submitted="2026-12-25T10:00:00Z"):
    return {"state": state, "author": {"login": login}, "submittedAt": submitted}


def _check(name="build", status="completed", conclusion="success"):
    return {"name": name, "status": status, "conclusion": conclusion}


@pytest.fixture
def db_conn(tmp_path):
    conn = get_connection(str(tmp_path / "s.db"))
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
               init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8,
               init_schema_v9, init_schema_v10, init_schema_v11):
        fn(conn)
    return conn


# --- get_approval_status tests ---

def test_approved_by_non_author():
    reviews = {1: [_approval("alice", "APPROVED")]}
    adapter = MockGithubAdapter(reviews=reviews)
    result = get_approval_status(adapter, 1, pr_author_login="bot")
    assert result["approved"] is True
    assert result["reviewer"] == "alice"


def test_self_approval_blocked():
    reviews = {1: [_approval("bot", "APPROVED")]}
    adapter = MockGithubAdapter(reviews=reviews)
    result = get_approval_status(adapter, 1, pr_author_login="bot")
    assert result["approved"] is False
    assert "self-approval" in result["reason"]


def test_no_reviews_not_approved():
    adapter = MockGithubAdapter()
    result = get_approval_status(adapter, 1, pr_author_login="bot")
    assert result["approved"] is False
    assert "no reviews" in result["reason"]


def test_changes_requested_blocks():
    reviews = {1: [
        _approval("alice", "APPROVED"),
        _approval("bob", "CHANGES_REQUESTED"),
    ]}
    adapter = MockGithubAdapter(reviews=reviews)
    result = get_approval_status(adapter, 1, pr_author_login="bot")
    assert result["approved"] is False
    assert "changes_requested" in result["reason"]


def test_latest_approval_chosen():
    reviews = {1: [
        _approval("alice", "APPROVED", "2026-12-25T08:00:00Z"),
        _approval("bob", "APPROVED", "2026-12-25T10:00:00Z"),
    ]}
    adapter = MockGithubAdapter(reviews=reviews)
    result = get_approval_status(adapter, 1, pr_author_login="bot")
    assert result["approved"] is True
    assert result["reviewer"] == "bob"


def test_adapter_error_returns_not_approved():
    class ErrorAdapter:
        def get_pr_reviews(self, pr_number):
            raise GithubAdapterError("network error")
    result = get_approval_status(ErrorAdapter(), 1, pr_author_login="bot")
    assert result["approved"] is False
    assert "error" in result["reason"]


# --- check_ci_passing tests ---

def test_check_ci_passing_all_success():
    checks = {1: [_check("build", "completed", "success"),
                  _check("test", "completed", "success")]}
    adapter = MockGithubAdapter(check_runs=checks)
    result = check_ci_passing(adapter, 1)
    assert result["passing"] is True


def test_check_ci_failing_has_failure():
    checks = {1: [_check("build", "completed", "failure")]}
    adapter = MockGithubAdapter(check_runs=checks)
    result = check_ci_passing(adapter, 1)
    assert result["passing"] is False
    assert "failing" in result["reason"]


def test_check_ci_pending_not_passing():
    checks = {1: [_check("build", "in_progress", None)]}
    adapter = MockGithubAdapter(check_runs=checks)
    result = check_ci_passing(adapter, 1)
    assert result["passing"] is False
    assert "running" in result["reason"]


def test_check_ci_no_checks_not_passing():
    adapter = MockGithubAdapter()
    result = check_ci_passing(adapter, 1)
    assert result["passing"] is False
    assert "no checks" in result["reason"]


# --- merge_approved_pr tests ---

def test_merge_approved_pr_dry_run(db_conn):
    reviews = {1: [_approval("alice", "APPROVED")]}
    checks = {1: [_check("build", "completed", "success")]}
    adapter = MockGithubAdapter(reviews=reviews, check_runs=checks)
    result = merge_approved_pr(db_conn, {}, adapter, 1, "bot", "task-1", dry_run=True)
    assert result["status"] == "dry_run"
    assert 1 not in adapter._merged_prs


def test_merge_approved_pr_blocked_no_approval(db_conn):
    adapter = MockGithubAdapter()
    result = merge_approved_pr(db_conn, {}, adapter, 1, "bot", "task-1", dry_run=False)
    assert result["status"] == "blocked"


def test_merge_approved_pr_blocked_ci_failing(db_conn):
    reviews = {1: [_approval("alice", "APPROVED")]}
    checks = {1: [_check("build", "completed", "failure")]}
    adapter = MockGithubAdapter(reviews=reviews, check_runs=checks)
    result = merge_approved_pr(db_conn, {}, adapter, 1, "bot", "task-1", dry_run=False)
    assert result["status"] == "blocked"
    assert "CI" in result["reason"]


def test_merge_approved_pr_merges_successfully(db_conn):
    reviews = {5: [_approval("alice", "APPROVED")]}
    checks = {5: [_check("build", "completed", "success")]}
    adapter = MockGithubAdapter(reviews=reviews, check_runs=checks)
    result = merge_approved_pr(db_conn, {}, adapter, 5, "bot", "task-5",
                               linked_issue_number=None, dry_run=False)
    assert result["status"] == "merged"
    assert 5 in adapter._merged_prs
    assert "approved by" in result.get("reason", "")


def test_merge_approved_pr_closes_linked_issue(db_conn):
    reviews = {7: [_approval("alice", "APPROVED")]}
    checks = {7: [_check("build", "completed", "success")]}
    adapter = MockGithubAdapter(reviews=reviews, check_runs=checks)
    result = merge_approved_pr(db_conn, {}, adapter, 7, "bot", "task-7",
                               linked_issue_number=42, dry_run=False)
    assert result["status"] == "merged"
    assert result["issue_closed"] is True
    assert 42 in adapter._closed_issues


def test_merge_approved_pr_records_in_db(db_conn):
    # Seed a task row (merge_records has task_id FK-ish but no strict FK)
    reviews = {3: [_approval("carol", "APPROVED")]}
    checks = {3: [_check("build", "completed", "success")]}
    adapter = MockGithubAdapter(reviews=reviews, check_runs=checks)
    result = merge_approved_pr(db_conn, {}, adapter, 3, "bot", "task-X", dry_run=False)
    assert result["status"] == "merged"
    row = db_conn.execute(
        "SELECT * FROM merge_records WHERE pr_number=3"
    ).fetchone()
    assert row is not None
    assert row["reviewer_login"] == "carol"
    assert row["status"] == "merged"


def test_merge_does_not_record_on_dry_run(db_conn):
    reviews = {9: [_approval("alice", "APPROVED")]}
    checks = {9: [_check("build", "completed", "success")]}
    adapter = MockGithubAdapter(reviews=reviews, check_runs=checks)
    merge_approved_pr(db_conn, {}, adapter, 9, "bot", "task-9", dry_run=True)
    row = db_conn.execute("SELECT * FROM merge_records WHERE pr_number=9").fetchone()
    assert row is None
