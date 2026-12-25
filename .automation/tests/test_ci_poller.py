"""Tests for core/ci_poller.py."""
import sys
import os
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.ci_poller import get_ci_result, ci_result_summary
from core.github_adapter import MockGithubAdapter, GithubAdapterError


def _make_check(name="build", status="completed", conclusion="success"):
    return {"name": name, "status": status, "conclusion": conclusion}


def test_passing_checks_returns_passing():
    checks = [_make_check("build", "completed", "success"),
              _make_check("test", "completed", "success")]
    adapter = MockGithubAdapter(check_runs={1: checks})
    result = get_ci_result(adapter, pr_number=1, timeout_s=0)
    assert result["status"] == "passing"
    assert len(result["checks"]) == 2


def test_failing_check_returns_failing():
    checks = [_make_check("build", "completed", "failure")]
    adapter = MockGithubAdapter(check_runs={2: checks})
    result = get_ci_result(adapter, pr_number=2, timeout_s=0)
    assert result["status"] == "failing"


def test_cancelled_check_returns_failing():
    checks = [_make_check("build", "completed", "cancelled")]
    adapter = MockGithubAdapter(check_runs={3: checks})
    result = get_ci_result(adapter, pr_number=3, timeout_s=0)
    assert result["status"] == "failing"


def test_no_checks_timeout():
    adapter = MockGithubAdapter()  # no check_runs → empty list
    result = get_ci_result(adapter, pr_number=99, timeout_s=0)
    assert result["status"] == "timeout"


def test_pending_checks_timeout():
    checks = [_make_check("build", "in_progress", None)]
    adapter = MockGithubAdapter(check_runs={5: checks})
    result = get_ci_result(adapter, pr_number=5, timeout_s=0)
    assert result["status"] == "timeout"


def test_queued_checks_timeout():
    checks = [_make_check("build", "queued", None)]
    adapter = MockGithubAdapter(check_runs={6: checks})
    result = get_ci_result(adapter, pr_number=6, timeout_s=0)
    assert result["status"] == "timeout"


def test_adapter_error_returns_error():
    class ErrorAdapter:
        def get_pr_check_runs(self, pr_number):
            raise GithubAdapterError("gh CLI not found")

    result = get_ci_result(ErrorAdapter(), pr_number=1, timeout_s=0)
    assert result["status"] == "error"
    assert "gh CLI" in result["error"]


def test_ci_result_summary_passing():
    result = {"status": "passing", "checks": [_make_check(), _make_check()], "error": None}
    summary = ci_result_summary(result)
    assert "passing" in summary
    assert "2" in summary


def test_ci_result_summary_failing():
    checks = [_make_check("build", "completed", "failure")]
    result = {"status": "failing", "checks": checks, "error": None}
    summary = ci_result_summary(result)
    assert "failing" in summary
    assert "build" in summary


def test_ci_result_summary_timeout():
    result = {"status": "timeout", "checks": [], "error": "CI did not complete"}
    summary = ci_result_summary(result)
    assert "timeout" in summary


def test_ci_result_summary_error():
    result = {"status": "error", "checks": [], "error": "gh not found"}
    summary = ci_result_summary(result)
    assert "error" in summary
