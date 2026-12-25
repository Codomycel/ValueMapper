"""Suggestion outcome classification and quota consumption. Mock Claude adapter only."""
import json
import os
import sys

import pytest

_AUTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _AUTO)

from core.claude_adapter import MockClaudeAdapter
from core.context_builder import ProjectContext
from core.db import (get_connection, init_schema, init_schema_v2, init_schema_v3,
                     init_schema_v4, init_schema_v5, init_schema_v6, init_schema_v7,
                     init_schema_v8)
from core.github_adapter import GithubIssue
import feature_suggester as fs_mod


_TITLE = "Precompute converter delegates for flat types"
_ITEM = {
    "title": _TITLE,
    "category": "performance",
    "problem": "Converter lookup repeats per call on the flat-type path",
    "solution": "Cache the compiled delegate per type pair",
    "user_benefit": "Lower per-object mapping cost for callers",
    "evidence": ["ValueMapper/ValueMapperCore/StaticMapper.cs"],
    "affected_modules": ["ValueMapper/ValueMapperCore/StaticMapper.cs"],
    "priority": "low",
    "complexity": "low",
    "acceptance_criteria": ["Benchmark shows reduced allocation"],
}


class _GhStub:
    def __init__(self, titles=()):
        self._titles = list(titles)

    def list_issues(self, label="ai-suggested"):
        return [GithubIssue(number=i + 1, title=t, state="open") for i, t in enumerate(self._titles)]


@pytest.fixture
def env(tmp_path, monkeypatch):
    conn = get_connection(str(tmp_path / "state.db"))
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4, init_schema_v5,
               init_schema_v6, init_schema_v7, init_schema_v8):
        fn(conn)
    cfg = {
        "dry_run": False,
        "lock_path": str(tmp_path / "ctrl.lock"),
        "log_dir": str(tmp_path / "logs"),
        "policies": {"max_daily_feature_suggestions": 1},
        "feature_suggester": {"max_daily_sessions": 1, "max_suggestions_per_session": 1,
                              "model": "haiku", "max_turns": 1, "max_context_chars": 8000,
                              "issue_label": "ai-suggested"},
        "circuit_breaker": {"max_consecutive_failures": 3, "rate_limit_error_patterns": []},
    }
    monkeypatch.setattr(fs_mod, "build_context", lambda cfg, last_scan_commit=None: ProjectContext(
        sections=[], total_chars=100, is_meaningful=True, head_commit="abc"))
    yield conn, cfg
    conn.close()


def _run(conn, cfg, response, returncode=0, titles=(), error_msg=""):
    adapter = MockClaudeAdapter(response=response, returncode=returncode, error_msg=error_msg)
    result = fs_mod.run_daily_suggestion(conn, cfg, claude_adapter=adapter,
                                         github_adapter=_GhStub(titles))
    return result, adapter


def _session(conn):
    conn.row_factory = None
    return conn.execute(
        "SELECT status, outcome, response_chars, suggestions_parsed, suggestions_skipped, "
        "suggestion_count FROM suggestion_sessions"
    ).fetchone()


def _daily_analysis(conn):
    return conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_analysis'"
    ).fetchone()[0]


def test_empty_array_is_no_suggestion_and_consumes_quota(env):
    conn, cfg = env
    result, adapter = _run(conn, cfg, "[]")
    assert result["outcome"] == "no_suggestion"
    assert result["suggestions_parsed"] == 0 and result["suggestions_saved"] == 0
    assert _session(conn)[:2] == ("succeeded", "no_suggestion")
    assert _daily_analysis(conn) == 1
    assert adapter.calls and len(adapter.calls) == 1


def test_response_length_recorded_but_raw_text_not_persisted(env):
    conn, cfg = env
    raw = "[]"
    _run(conn, cfg, raw)
    row = _session(conn)
    assert row[2] == len(raw)
    stored = conn.execute("SELECT * FROM suggestion_sessions").fetchone()
    assert not any(isinstance(v, str) and raw == v for v in stored)


def test_matching_github_issue_is_duplicate(env):
    conn, cfg = env
    result, _ = _run(conn, cfg, json.dumps([_ITEM]), titles=[_TITLE])
    assert result["outcome"] == "duplicate"
    assert result["suggestions_parsed"] == 1
    assert result["suggestions_skipped"] == 1
    assert result["suggestions_saved"] == 0
    assert _daily_analysis(conn) == 1


def test_new_valid_suggestion_is_persisted_as_pending(env):
    conn, cfg = env
    result, _ = _run(conn, cfg, json.dumps([_ITEM]))
    assert result["outcome"] == "persisted"
    assert result["suggestions_saved"] == 1
    status = conn.execute("SELECT status FROM suggestions").fetchone()[0]
    assert status == "pending_approval"


def test_unparseable_response_is_validation_failed_and_still_consumes_quota(env):
    conn, cfg = env
    result, _ = _run(conn, cfg, "I could not find anything worth suggesting.")
    assert result["status"] == "failed"
    assert _session(conn)[:2] == ("failed", "validation_failed")
    assert _daily_analysis(conn) == 1


def test_nonzero_exit_is_invocation_failed_and_still_consumes_quota(env):
    conn, cfg = env
    result, _ = _run(conn, cfg, "", returncode=1, error_msg="boom")
    assert result["status"] == "failed"
    assert _session(conn)[:2] == ("failed", "invocation_failed")
    assert _daily_analysis(conn) == 1


def test_second_attempt_today_is_blocked_by_session_quota(env):
    conn, cfg = env
    _run(conn, cfg, "[]")
    result, adapter = _run(conn, cfg, "[]")
    assert result["status"] == "quota_exhausted"
    assert adapter.calls == []  # no inference on the blocked attempt
