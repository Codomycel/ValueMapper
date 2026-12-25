"""Tests for new MockGithubAdapter methods added in Prompt 2."""
import sys
import os
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.github_adapter import MockGithubAdapter, GithubIssue, GithubPR, GithubAdapterError


def test_mock_get_pr_reviews_empty():
    adapter = MockGithubAdapter()
    assert adapter.get_pr_reviews(1) == []


def test_mock_get_pr_reviews_preseeded():
    reviews = [{"state": "APPROVED", "author": {"login": "alice"}, "submittedAt": "2026-12-25T10:00:00Z"}]
    adapter = MockGithubAdapter(reviews={42: reviews})
    result = adapter.get_pr_reviews(42)
    assert len(result) == 1
    assert result[0]["state"] == "APPROVED"
    assert result[0]["author"]["login"] == "alice"


def test_mock_get_pr_reviews_wrong_pr():
    reviews = [{"state": "APPROVED", "author": {"login": "alice"}, "submittedAt": "2026-12-25T10:00:00Z"}]
    adapter = MockGithubAdapter(reviews={42: reviews})
    assert adapter.get_pr_reviews(99) == []


def test_mock_get_pr_check_runs_empty():
    adapter = MockGithubAdapter()
    assert adapter.get_pr_check_runs(1) == []


def test_mock_get_pr_check_runs_preseeded():
    checks = [{"name": "build-and-test", "status": "completed", "conclusion": "success"}]
    adapter = MockGithubAdapter(check_runs={7: checks})
    result = adapter.get_pr_check_runs(7)
    assert len(result) == 1
    assert result[0]["conclusion"] == "success"


def test_mock_merge_pr_records_number():
    adapter = MockGithubAdapter()
    result = adapter.merge_pr(5)
    assert 5 in adapter._merged_prs
    assert result["number"] == 5
    assert result["state"] == "merged"


def test_mock_merge_pr_rejects_invalid_method():
    adapter = MockGithubAdapter()
    with pytest.raises(GithubAdapterError, match="Invalid merge_method"):
        adapter.merge_pr(1, merge_method="fast-forward")


def test_mock_merge_pr_all_valid_methods():
    for method in ("merge", "squash", "rebase"):
        adapter = MockGithubAdapter()
        result = adapter.merge_pr(1, merge_method=method)
        assert result["state"] == "merged"


def test_mock_close_issue():
    adapter = MockGithubAdapter()
    result = adapter.close_issue(10, comment="Closed by merge")
    assert result is True
    assert 10 in adapter._closed_issues


def test_mock_close_issue_no_comment():
    adapter = MockGithubAdapter()
    adapter.close_issue(3)
    assert 3 in adapter._closed_issues


def test_mock_push_branch():
    adapter = MockGithubAdapter()
    result = adapter.push_branch("automation/candidate/abc123")
    assert result == "automation/candidate/abc123"
    assert "automation/candidate/abc123" in adapter._pushed_branches


def test_mock_push_branch_rejects_main():
    adapter = MockGithubAdapter()
    with pytest.raises(GithubAdapterError, match="protected branch"):
        adapter.push_branch("main")


def test_mock_push_branch_rejects_master():
    adapter = MockGithubAdapter()
    with pytest.raises(GithubAdapterError, match="protected branch"):
        adapter.push_branch("master")
