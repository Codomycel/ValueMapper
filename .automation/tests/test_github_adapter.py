"""Tests for github_adapter: MockGithubAdapter and restriction enforcement."""
import pytest

from core.github_adapter import (
    MockGithubAdapter, GhCliAdapter, GithubAdapterError, GithubIssue, _ALLOWED_LABEL,
)


@pytest.fixture
def gh():
    return MockGithubAdapter()


@pytest.fixture
def gh_with_issues():
    return MockGithubAdapter(existing_issues=[
        GithubIssue(1, "Add nullable annotations to public API", "open"),
        GithubIssue(2, "Cache deep mapping expressions", "open"),
        GithubIssue(3, "Closed suggestion", "closed"),
    ])


def test_empty_adapter_returns_no_issues(gh):
    assert gh.list_issues() == []


def test_list_issues_returns_all(gh_with_issues):
    issues = gh_with_issues.list_issues()
    assert len(issues) == 3


def test_issue_exists_true_on_match(gh_with_issues):
    assert gh_with_issues.issue_exists("Add nullable annotations to public API")


def test_issue_exists_case_insensitive(gh_with_issues):
    assert gh_with_issues.issue_exists("add nullable annotations to public api")


def test_issue_exists_false_on_no_match(gh_with_issues):
    assert not gh_with_issues.issue_exists("Completely different suggestion")


def test_create_issue_adds_to_list(gh):
    issue = gh.create_issue("New feature", "Description body")
    assert issue.title == "New feature"
    assert issue.state == "open"
    assert len(gh.list_issues()) == 1


def test_create_duplicate_issue_raises(gh_with_issues):
    with pytest.raises(GithubAdapterError, match="already exists"):
        gh_with_issues.create_issue("Add nullable annotations to public API", "body")


def test_created_issues_tracked(gh):
    gh.create_issue("Feature A", "body A")
    gh.create_issue("Feature B", "body B")
    assert len(gh.created) == 2
    titles = [i.title for i in gh.created]
    assert "Feature A" in titles


def test_gh_cli_adapter_restricted_label():
    adapter = GhCliAdapter()
    with pytest.raises(GithubAdapterError, match="not permitted"):
        adapter.list_issues(label="some-other-label")


def test_allowed_label_constant_is_ai_suggested():
    assert _ALLOWED_LABEL == "ai-suggested"
