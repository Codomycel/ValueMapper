"""Tests for code_reviewer.run_code_review — all Phase 8 correction guards."""
import json
import pytest
import unittest.mock

from core.db import get_connection, init_schema, init_schema_v2, init_schema_v3, init_schema_v5
from core.claude_adapter import MockClaudeAdapter
from core import review_store
import code_reviewer


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def conn(tmp_path):
    c = get_connection(str(tmp_path / "cr.db"))
    init_schema(c)
    init_schema_v2(c)
    init_schema_v3(c)
    init_schema_v5(c)
    yield c
    c.close()


@pytest.fixture
def cfg(tmp_path):
    logs = str(tmp_path / "logs")
    import os; os.makedirs(logs, exist_ok=True)
    return {
        "dry_run": False,
        "lock_path": str(tmp_path / "ctrl.lock"),
        "log_dir": logs,
        "policies": {"max_daily_ai_reviews": 10},
        "circuit_breaker": {
            "max_consecutive_failures": 3,
            "rate_limit_error_patterns": ["rate limit", "usage limit"],
        },
        "risk_classification": {"high_risk_paths": [], "high_risk_task_types": []},
        "code_reviewer": {
            "model": "claude-sonnet",
            "max_turns": 5,
            "timeout_seconds": 600,
            "isolation_verified": True,
            "enabled": True,
            "max_diff_chars": 50000,
        },
    }


# High-risk diff (ConcurrentDictionary = cache = high risk)
HIGH_DIFF = (
    "diff --git a/ValueMapper/ValueMapperCore/ValueMapper.cs "
    "b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "index abc..def 100644\n"
    "--- a/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "+++ b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "@@ -1 +1 @@\n"
    "+ private static ConcurrentDictionary<Type, object> _cache;\n"
)

# Low-risk diff (test-only file, no high-risk content)
LOW_DIFF = (
    "diff --git a/ValueMapper/UnitTestXUnitNet6/UnitTests.cs "
    "b/ValueMapper/UnitTestXUnitNet6/UnitTests.cs\n"
    "index abc..def 100644\n"
    "--- a/ValueMapper/UnitTestXUnitNet6/UnitTests.cs\n"
    "+++ b/ValueMapper/UnitTestXUnitNet6/UnitTests.cs\n"
    "@@ -1 +1 @@\n"
    "+ // new comment\n"
)

PASSED_RESPONSE = json.dumps({
    "result": "passed",
    "summary": "No issues found.",
    "findings": [],
})

CHANGES_REQUIRED_RESPONSE = json.dumps({
    "result": "changes_required",
    "summary": "Thread safety issue found.",
    "findings": [
        {
            "severity": "major",
            "file": "ValueMapper.cs",
            "line": 42,
            "description": "Cache not thread-safe",
            "evidence": "ConcurrentDictionary used incorrectly",
            "recommendation": "Use GetOrAdd",
        }
    ],
})


# ── Empty diff ────────────────────────────────────────────────────────────────

def test_empty_diff_returns_blocked(conn, cfg):
    result = code_reviewer.run_code_review(conn, cfg, "", dry_run=False,
                                            claude_adapter=MockClaudeAdapter())
    assert result["status"] == "blocked"


# ── Reviewer disabled ─────────────────────────────────────────────────────────

def test_disabled_reviewer_returns_blocked(conn, cfg):
    cfg["code_reviewer"]["enabled"] = False
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=MockClaudeAdapter())
    assert result["status"] == "blocked"


# ── Low-risk → skipped ────────────────────────────────────────────────────────

def test_low_risk_diff_returns_skipped_no_claude_call(conn, cfg):
    mock = MockClaudeAdapter()
    result = code_reviewer.run_code_review(conn, cfg, LOW_DIFF, dry_run=False,
                                            claude_adapter=mock)
    assert result["status"] == "skipped"
    assert mock.calls == []


def test_low_risk_diff_saves_skipped_review_in_db(conn, cfg):
    code_reviewer.run_code_review(conn, cfg, LOW_DIFF, dry_run=False,
                                   claude_adapter=MockClaudeAdapter())
    rows = conn.execute("SELECT * FROM reviews WHERE skipped=1").fetchall()
    assert len(rows) == 1


# ── Cached review ─────────────────────────────────────────────────────────────

def test_cached_active_review_returns_cached_no_claude_call(conn, cfg):
    mock = MockClaudeAdapter(response=PASSED_RESPONSE)
    # First call does the review
    r1 = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                        task_id="t1", claude_adapter=mock)
    # Second call with same diff should hit cache
    mock2 = MockClaudeAdapter()
    r2 = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                        task_id="t1", claude_adapter=mock2)
    assert r2["status"] == "cached"
    assert mock2.calls == []


# ── dry_run ───────────────────────────────────────────────────────────────────

def test_dry_run_high_risk_returns_dry_run_no_db(conn, cfg):
    mock = MockClaudeAdapter()
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=True,
                                            claude_adapter=mock)
    assert result["status"] == "dry_run"
    assert mock.calls == []
    # No review row should be created
    rows = conn.execute("SELECT * FROM reviews").fetchall()
    assert rows == []


# ── isolation_verified ────────────────────────────────────────────────────────

def test_isolation_not_verified_returns_blocked(conn, cfg):
    cfg["code_reviewer"]["isolation_verified"] = False
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=MockClaudeAdapter())
    assert result["status"] == "blocked"


# ── Circuit breaker ───────────────────────────────────────────────────────────

def test_circuit_breaker_open_returns_blocked(conn, cfg):
    # Open the circuit breaker manually
    conn.execute("UPDATE circuit_breaker SET state='open' WHERE id=1")
    conn.commit()
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=MockClaudeAdapter())
    assert result["status"] == "blocked"


# ── Controller paused ─────────────────────────────────────────────────────────

def test_controller_paused_returns_blocked(conn, cfg):
    conn.execute("UPDATE controller_meta SET value='true' WHERE key='paused'")
    conn.commit()
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=MockClaudeAdapter())
    assert result["status"] == "blocked"


# ── Quota exhausted ───────────────────────────────────────────────────────────

def test_quota_exhausted_returns_quota_exhausted(conn, cfg):
    cfg["policies"]["max_daily_ai_reviews"] = 0
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=MockClaudeAdapter())
    assert result["status"] == "quota_exhausted"


# ── Diff too large ────────────────────────────────────────────────────────────

def test_diff_too_large_returns_diff_too_large(conn, cfg):
    cfg["code_reviewer"]["max_diff_chars"] = 10
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=MockClaudeAdapter())
    assert result["status"] == "diff_too_large"


# ── Successful review — passed ────────────────────────────────────────────────

def test_passed_review_returned_and_persisted(conn, cfg):
    mock = MockClaudeAdapter(response=PASSED_RESPONSE)
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=mock)
    assert result["status"] == "passed"
    assert result["result"] == "passed"
    assert result["findings"] == []
    row = review_store.get_review(conn, result["review_id"])
    assert row["result"] == "passed"
    assert row["skipped"] == 0


# ── Successful review — changes_required ─────────────────────────────────────

def test_changes_required_review_returned_and_persisted(conn, cfg):
    mock = MockClaudeAdapter(response=CHANGES_REQUIRED_RESPONSE)
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=mock)
    assert result["status"] == "changes_required"
    assert len(result["findings"]) == 1
    assert result["findings"][0]["severity"] == "major"
    row = review_store.get_review(conn, result["review_id"])
    assert row["result"] == "changes_required"


# ── Claude read-only: allowed_tools=[] ───────────────────────────────────────

def test_review_invokes_claude_with_no_allowed_tools(conn, cfg):
    mock = MockClaudeAdapter(response=PASSED_RESPONSE)
    code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False, claude_adapter=mock)
    assert len(mock.calls) == 1
    assert mock.calls[0]["allowed_tools"] == []


# ── Claude uses 600s timeout (correction 11) ─────────────────────────────────

def test_review_invokes_claude_with_600s_timeout(conn, cfg):
    mock = MockClaudeAdapter(response=PASSED_RESPONSE)
    code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False, claude_adapter=mock)
    assert mock.calls[0]["timeout"] == 600


# ── Malformed JSON → invalid_output ──────────────────────────────────────────

def test_malformed_json_response_returns_invalid_output(conn, cfg):
    mock = MockClaudeAdapter(response="this is not json")
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=mock)
    assert result["status"] == "invalid_output"
    # Review row should be inconclusive
    row = review_store.get_review(conn, result["review_id"])
    assert row["result"] == "inconclusive"


# ── Rate limited ──────────────────────────────────────────────────────────────

def test_rate_limited_response_returns_rate_limited(conn, cfg):
    mock = MockClaudeAdapter(response="", returncode=1,
                              error_msg="rate limit exceeded, please slow down")
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=mock)
    assert result["status"] == "rate_limited"
    row = review_store.get_review(conn, result["review_id"])
    assert row["result"] == "inconclusive"


# ── Timeout ───────────────────────────────────────────────────────────────────

def test_timeout_response_returns_timeout(conn, cfg):
    mock = MockClaudeAdapter(response="", returncode=1,
                              error_msg="Claude invocation timed out after 600s")
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=mock)
    assert result["status"] == "timeout"
    row = review_store.get_review(conn, result["review_id"])
    assert row["result"] == "inconclusive"


# ── Inconclusive reviews do not satisfy gate (correction 5) ──────────────────

def test_inconclusive_review_not_returned_as_cached(conn, cfg):
    """After an inconclusive review, the next call must NOT be treated as cached."""
    mock_fail = MockClaudeAdapter(response="bad json")
    code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False, claude_adapter=mock_fail)
    mock_good = MockClaudeAdapter(response=PASSED_RESPONSE)
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=mock_good)
    # Should run a new review, not return cached
    assert result["status"] == "passed"
    assert len(mock_good.calls) == 1


# ── No raw response stored (correction 9) ────────────────────────────────────

def test_raw_response_not_stored_in_db(conn, cfg):
    raw = PASSED_RESPONSE
    mock = MockClaudeAdapter(response=raw)
    result = code_reviewer.run_code_review(conn, cfg, HIGH_DIFF, dry_run=False,
                                            claude_adapter=mock)
    row = review_store.get_review(conn, result["review_id"])
    # The 'diagnostics' column should not contain raw Claude response
    diag = row.get("diagnostics") or ""
    assert raw not in diag
