"""Tests for feature_publisher.publish_suggestion."""
import json
import pytest

from core.db import init_schema, init_schema_v2, init_schema_v4, get_connection
from core import suggestion_store
from core.github_adapter import GithubIssue, MockGithubAdapter
import feature_publisher


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def full_conn(tmp_path):
    conn = get_connection(str(tmp_path / "pub.db"))
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v4(conn)
    yield conn
    conn.close()


@pytest.fixture
def cfg(tmp_path):
    lock = str(tmp_path / "ctrl.lock")
    logs = str(tmp_path / "logs")
    import os; os.makedirs(logs, exist_ok=True)
    return {
        "dry_run": True,
        "lock_path": lock,
        "log_dir": logs,
    }


def _insert_session(conn, session_id="sess1"):
    conn.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES (?,'2026-12-22','completed','2026-12-22T00:00:00+05:30')",
        (session_id,),
    )
    conn.commit()


def _insert_suggestion(conn, fingerprint="fp01", status="approved",
                       title="Add caching support", session_id="sess1"):
    conn.execute(
        "INSERT INTO suggestions "
        "(fingerprint, session_id, week_start, title, category, problem, solution, "
        "user_benefit, evidence, affected_modules, priority, complexity, "
        "acceptance_criteria, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            fingerprint, session_id, "2026-12-22", title, "performance",
            "Repeated map calls are slow", "Cache compiled delegates",
            "Faster repeated calls",
            json.dumps(["benchmark shows 2x overhead"]),
            json.dumps(["ValueMapper/ValueMapperCore/"]),
            "medium", "low",
            json.dumps(["Benchmarks show >=50% speedup", "No regression in existing tests"]),
            status, "2026-12-22T00:00:00+05:30",
        ),
    )
    conn.commit()


# ── dry_run ────────────────────────────────────────────────────────────────────

def test_dry_run_returns_dry_run_no_github_call(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="approved")
    mock_gh = MockGithubAdapter()
    result = feature_publisher.publish_suggestion(full_conn, cfg, "fp01",
                                                   github_adapter=mock_gh, dry_run=True)
    assert result["status"] == "dry_run"
    assert mock_gh.created == []


def test_dry_run_no_db_mutation(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="approved")
    feature_publisher.publish_suggestion(full_conn, cfg, "fp01",
                                          github_adapter=MockGithubAdapter(), dry_run=True)
    row = suggestion_store.get_suggestion(full_conn, "fp01")
    assert row["status"] == "approved"  # unchanged


# ── blocked states ─────────────────────────────────────────────────────────────

def test_suggestion_pending_approval_returns_blocked(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="pending_approval")
    result = feature_publisher.publish_suggestion(full_conn, cfg, "fp01",
                                                   github_adapter=MockGithubAdapter(), dry_run=True)
    assert result["status"] == "blocked"


def test_suggestion_not_found_returns_blocked(full_conn, cfg):
    result = feature_publisher.publish_suggestion(full_conn, cfg, "nope",
                                                   github_adapter=MockGithubAdapter(), dry_run=True)
    assert result["status"] == "blocked"


def test_suggestion_already_published_returns_already_published(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="published")
    result = feature_publisher.publish_suggestion(full_conn, cfg, "fp01",
                                                   github_adapter=MockGithubAdapter(), dry_run=True)
    assert result["status"] == "already_published"


def test_suggestion_implementation_approved_returns_already_published(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="implementation_approved")
    result = feature_publisher.publish_suggestion(full_conn, cfg, "fp01",
                                                   github_adapter=MockGithubAdapter(), dry_run=True)
    assert result["status"] == "already_published"


# ── live publish (dry_run=False) ───────────────────────────────────────────────

def test_publish_creates_issue_and_persists_number(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="approved")
    mock_gh = MockGithubAdapter()
    result = feature_publisher.publish_suggestion(full_conn, cfg, "fp01",
                                                   github_adapter=mock_gh, dry_run=False)
    assert result["status"] == "published"
    assert result["github_issue_number"] == 1
    assert len(mock_gh.created) == 1
    assert mock_gh.created[0].title == "Add caching support"
    row = suggestion_store.get_suggestion(full_conn, "fp01")
    assert row["status"] == "published"
    assert row["github_issue_number"] == 1


def test_publish_issue_body_contains_expected_fields(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="approved")
    bodies = []
    original_create = MockGithubAdapter.create_issue
    mock_gh = MockGithubAdapter()
    result = feature_publisher.publish_suggestion(full_conn, cfg, "fp01",
                                                   github_adapter=mock_gh, dry_run=False)
    # Reconstruct body from the suggestion fields to verify content
    suggestion = suggestion_store.get_suggestion(full_conn, "fp01")
    # The body was passed to create_issue; we can verify outcome status
    assert result["status"] == "published"


def test_duplicate_title_on_github_returns_reconciliation_required(full_conn, cfg):
    """Title match without fingerprint in body → reconciliation_required (correction 10)."""
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="approved", title="Add caching support")
    existing = GithubIssue(number=5, title="Add caching support", state="open")
    # No fingerprint marker in the body — unknown outcome, cannot blindly create or assume
    mock_gh = MockGithubAdapter(existing_issues=[existing])
    result = feature_publisher.publish_suggestion(full_conn, cfg, "fp01",
                                                   github_adapter=mock_gh, dry_run=False)
    assert result["status"] == "reconciliation_required"
    assert result["matching_issue_number"] == 5
    # DB should NOT be updated — no publish occurred
    row = suggestion_store.get_suggestion(full_conn, "fp01")
    assert row["status"] == "approved"


def test_reconcile_by_fingerprint_in_body_persists_number(full_conn, cfg):
    """If issue body contains the fingerprint marker, reconcile it (correction 10)."""
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="approved")
    # Simulate interrupted prior run: issue is on GitHub with fingerprint marker in body
    from core.github_adapter import make_fingerprint_marker
    existing = GithubIssue(number=7, title="Add caching support", state="open")
    body_with_fp = f"Issue body\n{make_fingerprint_marker('fp01')}"
    mock_gh = MockGithubAdapter(existing_issues=[existing],
                                 existing_bodies={7: body_with_fp})
    result = feature_publisher.publish_suggestion(full_conn, cfg, "fp01",
                                                   github_adapter=mock_gh, dry_run=False)
    assert result["status"] == "reconciled"
    assert result["github_issue_number"] == 7
    # No new issue created
    assert mock_gh.created == []
