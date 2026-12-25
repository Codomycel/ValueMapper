"""Tests for bug_detector orchestrator — mocked build and GitHub adapters."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from core.db import get_connection, init_schema, init_schema_v2, init_schema_v3
from core.build_runner import BuildResult, MockBuildAdapter
from core.bug_store import list_bugs
from core.github_adapter import MockGithubAdapter
from bug_detector import run_bug_scan


_CFG = {
    "dry_run": False,
    "lock_path": "",  # replaced per test
    "log_dir": "",
    "circuit_breaker": {
        "max_consecutive_failures": 3,
        "rate_limit_error_patterns": ["rate limit"],
    },
    "policies": {"max_daily_impl_tasks": 3, "max_daily_ai_reviews": 1,
                 "max_weekly_feature_suggestions": 7, "max_retries_per_task": 1,
                 "timezone": "Asia/Kolkata"},
    "bug_detector": {
        "known_issues_path": "__nonexistent_known_issues__.md",
        "include_vulnerability_warnings": True,
        "include_nullable_warnings": True,
        "max_bugs_per_scan": 20,
    },
    "feature_suggester": {"issue_label": "ai-suggested"},
}


@pytest.fixture
def db_conn(tmp_path):
    c = get_connection(str(tmp_path / "test.db"))
    init_schema(c)
    init_schema_v2(c)
    init_schema_v3(c)
    yield c
    c.close()


@pytest.fixture
def cfg(tmp_path):
    c = dict(_CFG)
    c["lock_path"] = str(tmp_path / "ctrl.lock")
    c["log_dir"] = str(tmp_path / "logs")
    os.makedirs(c["log_dir"], exist_ok=True)
    return c


def _build_error_adapter():
    return MockBuildAdapter(
        build_result=BuildResult(
            exit_code=1,
            stdout="",
            stderr="ValueMapper.cs(122,5): error CS8625: Cannot convert null literal",
        )
    )


def _clean_adapter():
    return MockBuildAdapter(
        build_result=BuildResult(exit_code=0, stdout="Build succeeded.", stderr=""),
        test_result=BuildResult(exit_code=0, stdout="Passed: 25", stderr=""),
    )


# ── Dry-run ───────────────────────────────────────────────────────────────────

def test_dry_run_no_db_writes(db_conn, cfg):
    cfg["dry_run"] = True
    adapter = _build_error_adapter()
    result = run_bug_scan(db_conn, cfg, build_adapter=adapter,
                          github_adapter=MockGithubAdapter())
    assert result["status"] == "dry_run"
    assert result["new_bugs"] > 0
    assert list_bugs(db_conn) == []


# ── Build failure detection ───────────────────────────────────────────────────

def test_build_failure_persisted_as_bug(db_conn, cfg):
    result = run_bug_scan(db_conn, cfg, build_adapter=_build_error_adapter(),
                          github_adapter=MockGithubAdapter())
    assert result["status"] == "succeeded"
    bugs = list_bugs(db_conn)
    build_bugs = [b for b in bugs if b["source"] == "build"]
    assert len(build_bugs) >= 1
    assert build_bugs[0]["classification"] == "confirmed"


def test_test_step_skipped_when_build_fails(db_conn, cfg):
    failing_build = MockBuildAdapter(
        build_result=BuildResult(exit_code=1, stdout="", stderr="error CS8625: msg"),
        test_result=BuildResult(exit_code=1, stdout="Failed: 5", stderr=""),
    )
    run_bug_scan(db_conn, cfg, build_adapter=failing_build,
                 github_adapter=MockGithubAdapter())
    # Only build bugs, not test bugs (test step was skipped)
    bugs = list_bugs(db_conn)
    assert all(b["source"] != "test" for b in bugs)


# ── Test failure detection ────────────────────────────────────────────────────

def test_test_failure_persisted(db_conn, cfg):
    adapter = MockBuildAdapter(
        build_result=BuildResult(exit_code=0, stdout="Build succeeded.", stderr=""),
        test_result=BuildResult(
            exit_code=1, stdout="  ✗ MapSimpleObject\n    Assert failed", stderr=""
        ),
    )
    run_bug_scan(db_conn, cfg, build_adapter=adapter,
                 github_adapter=MockGithubAdapter())
    test_bugs = [b for b in list_bugs(db_conn) if b["source"] == "test"]
    assert len(test_bugs) >= 1


# ── Duplicate scan ────────────────────────────────────────────────────────────

def test_duplicate_scan_no_double_insert(db_conn, cfg):
    adapter = _build_error_adapter()
    run_bug_scan(db_conn, cfg, build_adapter=adapter, github_adapter=MockGithubAdapter())
    count_after_first = len(list_bugs(db_conn))
    result2 = run_bug_scan(db_conn, cfg, build_adapter=adapter, github_adapter=MockGithubAdapter())
    assert result2["skipped_duplicates"] > 0
    assert len(list_bugs(db_conn)) == count_after_first


# ── Classification filters ────────────────────────────────────────────────────

def test_vulnerability_classified_security(db_conn, cfg):
    adapter = MockBuildAdapter(
        build_result=BuildResult(
            exit_code=0,
            stdout="warning NU1903 Package 'AutoMapper 14.0.0' has a known high severity vulnerability, GHSA-6vhm-j9h7-f9gh",
            stderr="",
        ),
        test_result=BuildResult(exit_code=0, stdout="Passed: 25", stderr=""),
    )
    run_bug_scan(db_conn, cfg, build_adapter=adapter, github_adapter=MockGithubAdapter())
    vuln_bugs = [b for b in list_bugs(db_conn) if b["source"] == "vulnerability"]
    assert len(vuln_bugs) >= 1
    assert vuln_bugs[0]["classification"] == "security"


def test_code_quality_warning_excluded_when_disabled(db_conn, cfg):
    cfg["bug_detector"]["include_nullable_warnings"] = False
    adapter = MockBuildAdapter(
        build_result=BuildResult(
            exit_code=0,
            stdout="ValueMapper.cs(234,17): warning CS8600: Converting null",
            stderr="",
        ),
        test_result=BuildResult(exit_code=0, stdout="Passed: 25", stderr=""),
    )
    run_bug_scan(db_conn, cfg, build_adapter=adapter, github_adapter=MockGithubAdapter())
    warnings = [b for b in list_bugs(db_conn) if b["classification"] == "code_quality"]
    assert warnings == []


# ── Circuit breaker ───────────────────────────────────────────────────────────

def test_circuit_breaker_blocks_scan(db_conn, cfg):
    from core import circuit_breaker as cb_mod
    cb_mod.record_outcome(db_conn, "rate_limited",
                          ["rate limit"], 1, "rate limit exceeded")
    result = run_bug_scan(db_conn, cfg, build_adapter=_clean_adapter(),
                          github_adapter=MockGithubAdapter())
    assert result["status"] == "blocked"


# ── Pause ─────────────────────────────────────────────────────────────────────

def test_pause_blocks_scan(db_conn, cfg):
    from core import state as state_mod
    state_mod.set_paused(db_conn, True)
    result = run_bug_scan(db_conn, cfg, build_adapter=_clean_adapter(),
                          github_adapter=MockGithubAdapter())
    assert result["status"] == "blocked"
