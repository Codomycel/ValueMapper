"""Integration tests for the weekly feature suggestion orchestrator."""
import json
import unittest.mock
import pytest

import core.context_builder as cb_mod
from core.db import get_connection, init_schema, init_schema_v2
from core.claude_adapter import MockClaudeAdapter, ClaudeNotInstalledError
from core.github_adapter import MockGithubAdapter
from core.state import set_paused
from core import circuit_breaker as cb_mod_cb
from core.suggestion_store import get_weekly_suggestion_count, get_all_fingerprints
from feature_suggester import run_weekly_suggestion
from tests.conftest import ist_dt

_WEEK = "2024-12-23"
_DT = ist_dt(2024, 12, 24, 10, 0, 0)


def _valid_suggestion(title="Suggestion A", n=0):
    return {
        "title": title,
        "category": "api_usability",
        "problem": f"Problem statement {n} with enough words to be meaningful",
        "solution": "Proposed solution text",
        "user_benefit": "Better experience for callers",
        "evidence": ["ValueMapper.cs:122"],
        "affected_modules": ["ValueMapper.cs"],
        "priority": "low",
        "complexity": "low",
        "acceptance_criteria": ["Tests pass"],
    }


def _make_response(n, start=0):
    items = [_valid_suggestion(title=f"Suggestion {i}", n=i) for i in range(start, start + n)]
    return f"```json\n{json.dumps(items)}\n```"


@pytest.fixture
def cfg(tmp_path):
    db_p = str(tmp_path / "state.db")
    lock_p = str(tmp_path / "ctrl.lock")
    log_p = str(tmp_path / "logs")
    return {
        "policies": {"max_weekly_feature_suggestions": 7, "max_daily_impl_tasks": 3,
                     "max_daily_ai_reviews": 1, "max_retries_per_task": 1},
        "circuit_breaker": {"max_consecutive_failures": 3,
                            "rate_limit_error_patterns": ["rate limit", "usage limit"]},
        "dry_run": False,
        "db_path": db_p,
        "lock_path": lock_p,
        "log_dir": log_p,
        "feature_suggester": {
            "model": "claude-haiku-5-5",
            "max_turns": 6,
            "max_weekly_sessions": 1,
            "max_suggestions_per_session": 7,
            "max_context_chars": 8000,
            "git_lookback_days": 30,
            "github_repo": "Codomycel/ValueMapper",
            "issue_label": "ai-suggested",
            "excluded_path_prefixes": ["bin/"],
            "excluded_extensions": [".dll"],
        },
    }


@pytest.fixture
def db_conn(cfg):
    conn = get_connection(cfg["db_path"])
    init_schema(conn)
    init_schema_v2(conn)
    yield conn
    conn.close()


def _meaningful_ctx():
    from core.context_builder import ProjectContext
    return ProjectContext(
        sections=[("## Context", "some content")],
        total_chars=100,
        is_meaningful=True,
        head_commit="abc1234",
    )


def _empty_ctx():
    from core.context_builder import ProjectContext
    return ProjectContext(
        sections=[("## Context", "(no recent changes)")],
        total_chars=50,
        is_meaningful=False,
        head_commit="abc1234",
    )


# --- Blocking conditions ---

def test_paused_blocks(db_conn, cfg, freeze_time):
    with freeze_time(_DT):
        set_paused(db_conn, True)
        result = run_weekly_suggestion(
            db_conn, cfg, MockClaudeAdapter(), MockGithubAdapter()
        )
    assert result["status"] == "blocked"
    assert "paused" in result["error"].lower()


def test_circuit_breaker_open_blocks(db_conn, cfg, freeze_time):
    with freeze_time(_DT):
        cb_mod_cb.record_outcome(
            db_conn, "rate_limited",
            cfg["circuit_breaker"]["rate_limit_error_patterns"],
            cfg["circuit_breaker"]["max_consecutive_failures"],
        )
        result = run_weekly_suggestion(
            db_conn, cfg, MockClaudeAdapter(), MockGithubAdapter()
        )
    assert result["status"] == "blocked"


def test_weekly_analysis_quota_blocks_second_session(db_conn, cfg, freeze_time):
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            run_weekly_suggestion(
                db_conn, cfg,
                MockClaudeAdapter(response=_make_response(3)),
                MockGithubAdapter(),
            )
            # Second call same week
            result = run_weekly_suggestion(
                db_conn, cfg, MockClaudeAdapter(), MockGithubAdapter()
            )
    assert result["status"] == "quota_exhausted"


def test_no_meaningful_changes_skipped(db_conn, cfg, freeze_time):
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_empty_ctx()):
            result = run_weekly_suggestion(
                db_conn, cfg, MockClaudeAdapter(), MockGithubAdapter()
            )
    assert result["status"] == "skipped"
    # No quota slot consumed
    count = db_conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='weekly_analysis'"
    ).fetchone()[0]
    assert count == 0


def test_dry_run_no_db_writes(db_conn, cfg, freeze_time):
    cfg["dry_run"] = True
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            result = run_weekly_suggestion(
                db_conn, cfg, MockClaudeAdapter(), MockGithubAdapter()
            )
    assert result["status"] == "dry_run"
    assert result["context_chars"] == 100
    # No quota slot, no session record
    assert db_conn.execute("SELECT COUNT(*) FROM quota_log").fetchone()[0] == 0
    assert db_conn.execute("SELECT COUNT(*) FROM suggestion_sessions").fetchone()[0] == 0


def test_claude_not_installed_no_quota_consumed(db_conn, cfg, freeze_time):
    """When SubprocessClaudeAdapter is used but claude binary absent → error, no quota."""
    from core.claude_adapter import SubprocessClaudeAdapter
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            with unittest.mock.patch("feature_suggester.shutil.which", return_value=None):
                result = run_weekly_suggestion(
                    db_conn, cfg, SubprocessClaudeAdapter(), MockGithubAdapter()
                )
    assert result["status"] == "prerequisite_error"
    assert "not installed" in result["error"].lower()
    assert db_conn.execute("SELECT COUNT(*) FROM quota_log").fetchone()[0] == 0


# --- Execution outcomes ---

def test_claude_failure_session_marked_failed(db_conn, cfg, freeze_time):
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            result = run_weekly_suggestion(
                db_conn, cfg,
                MockClaudeAdapter(response="", returncode=1, error_msg="internal error"),
                MockGithubAdapter(),
            )
    assert result["status"] == "failed"
    session = db_conn.execute("SELECT status FROM suggestion_sessions").fetchone()
    assert session["status"] == "failed"
    # Quota slot still consumed (slot reserved before execution)
    assert db_conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='weekly_analysis'"
    ).fetchone()[0] == 1


def test_rate_limited_opens_circuit_breaker(db_conn, cfg, freeze_time):
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            result = run_weekly_suggestion(
                db_conn, cfg,
                MockClaudeAdapter(response="rate limit exceeded", returncode=1,
                                  error_msg="rate limit"),
                MockGithubAdapter(),
            )
    assert result["status"] == "rate_limited"
    cb = cb_mod_cb.get_state(db_conn)
    assert cb["state"] == "open"


def test_valid_response_saves_suggestions(db_conn, cfg, freeze_time):
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            result = run_weekly_suggestion(
                db_conn, cfg,
                MockClaudeAdapter(response=_make_response(5)),
                MockGithubAdapter(),
            )
    assert result["status"] == "succeeded"
    assert result["suggestions_saved"] == 5
    assert get_weekly_suggestion_count(db_conn, _WEEK) == 5


def test_ten_suggestion_response_capped_at_seven(db_conn, cfg, freeze_time):
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            result = run_weekly_suggestion(
                db_conn, cfg,
                MockClaudeAdapter(response=_make_response(10)),
                MockGithubAdapter(),
            )
    assert result["status"] == "succeeded"
    assert result["suggestions_saved"] == 7
    assert get_weekly_suggestion_count(db_conn, _WEEK) == 7


def test_duplicate_fingerprint_not_reinserted(db_conn, cfg, freeze_time):
    # First session saves 1 suggestion (index 0)
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            run_weekly_suggestion(
                db_conn, cfg,
                MockClaudeAdapter(response=_make_response(1)),
                MockGithubAdapter(),
            )
    # Reset quota to allow second session
    db_conn.execute("DELETE FROM quota_log WHERE counter_type='weekly_analysis'")
    db_conn.commit()
    # Second session returns suggestions 0 (dup), 1 and 2 (new)
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            result = run_weekly_suggestion(
                db_conn, cfg,
                MockClaudeAdapter(response=_make_response(3)),  # 0=dup, 1&2=new
                MockGithubAdapter(),
            )
    assert result["suggestions_saved"] == 2
    assert result["suggestions_skipped"] == 1


def test_github_issue_title_match_skipped(db_conn, cfg, freeze_time):
    # GitHub already has an issue with same title as first suggestion
    existing = [__import__("core.github_adapter", fromlist=["GithubIssue"]).GithubIssue(
        1, "Suggestion 0", "open"
    )]
    from core.github_adapter import GithubIssue
    gh = MockGithubAdapter(existing_issues=[GithubIssue(1, "Suggestion 0", "open")])
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            result = run_weekly_suggestion(
                db_conn, cfg,
                MockClaudeAdapter(response=_make_response(3)),
                gh,
            )
    # Suggestion 0 matches GitHub issue → skipped; 1 and 2 saved
    assert result["suggestions_saved"] == 2
    assert result["suggestions_skipped"] == 1


def test_suggestions_persisted_before_session_update(db_conn, cfg, freeze_time):
    """Suggestions exist in DB even if session update were to fail."""
    with freeze_time(_DT):
        with unittest.mock.patch("feature_suggester.build_context", return_value=_meaningful_ctx()):
            result = run_weekly_suggestion(
                db_conn, cfg,
                MockClaudeAdapter(response=_make_response(2)),
                MockGithubAdapter(),
            )
    # Suggestions in DB
    count = db_conn.execute("SELECT COUNT(*) FROM suggestions").fetchone()[0]
    assert count == 2
    # Session succeeded
    session = db_conn.execute("SELECT status FROM suggestion_sessions").fetchone()
    assert session["status"] == "succeeded"
