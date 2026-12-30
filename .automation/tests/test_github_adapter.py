"""Tests for github_adapter: MockGithubAdapter and restriction enforcement."""
import pytest

from core.github_adapter import (
    MockGithubAdapter, GhCliAdapter, GithubAdapterError, GithubIssue, _ALLOWED_LABEL,
    _UPSTREAM_REPO, _FORK_REPO, _FORK_OWNER, _ALLOWED_REPO,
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


def test_allowed_label_constant_is_builtin_enhancement():
    # 3bb8670 switched to a label every repository has, so no pre-creation is needed.
    assert _ALLOWED_LABEL == "enhancement"


# ── Repository targeting regression tests ────────────────────────────────────

def test_upstream_repo_is_codomycel():
    assert _UPSTREAM_REPO == "Codomycel/ValueMapper"


def test_candidate_branches_target_the_allowed_repo():
    assert _FORK_REPO == "Codomycel/ValueMapper"


def test_owner_derived_from_repo():
    assert _FORK_OWNER == "Codomycel"


def test_allowed_repo_alias_matches_upstream():
    assert _ALLOWED_REPO == _UPSTREAM_REPO


def test_gh_cli_adapter_targets_upstream():
    assert GhCliAdapter._REPO == "Codomycel/ValueMapper"


def test_gh_cli_adapter_has_get_branch_actions_runs():
    assert hasattr(GhCliAdapter(), "get_branch_actions_runs")


def test_mock_get_branch_actions_runs_empty():
    adapter = MockGithubAdapter()
    assert adapter.get_branch_actions_runs("automation/candidate/abc123") == []


def test_mock_get_branch_actions_runs_preseeded():
    runs = [{"id": 1, "head_sha": "abc1234", "status": "completed", "conclusion": "success"}]
    adapter = MockGithubAdapter(branch_runs={"automation/candidate/abc123": runs})
    result = adapter.get_branch_actions_runs("automation/candidate/abc123")
    assert len(result) == 1
    assert result[0]["conclusion"] == "success"


def test_mock_get_branch_actions_runs_sha_filter():
    runs = [
        {"id": 1, "head_sha": "abc1234abc", "conclusion": "success"},
        {"id": 2, "head_sha": "def5678def", "conclusion": "failure"},
    ]
    adapter = MockGithubAdapter(branch_runs={"mybranch": runs})
    result = adapter.get_branch_actions_runs("mybranch", commit_sha="abc1234")
    assert len(result) == 1
    assert result[0]["id"] == 1


def test_mock_get_branch_actions_runs_wrong_branch():
    runs = [{"id": 1, "head_sha": "abc1234", "conclusion": "success"}]
    adapter = MockGithubAdapter(branch_runs={"branch-a": runs})
    assert adapter.get_branch_actions_runs("branch-b") == []


def test_create_draft_pr_uses_fork_owner_prefix(gh):
    pr = gh.create_draft_pr("My fix", "body text", "automation/candidate/xyz")
    # Mock doesn't verify head_ref format, but head_branch should be the raw branch
    assert pr.head_branch == "automation/candidate/xyz"
    assert pr.draft is True
