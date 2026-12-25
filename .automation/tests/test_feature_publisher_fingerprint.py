"""Tests for fingerprint-based reconciliation in feature_publisher and MockGithubAdapter."""
import json
import pytest

from core.db import get_connection, init_schema, init_schema_v2, init_schema_v4
from core import suggestion_store
from core.github_adapter import GithubIssue, MockGithubAdapter, make_fingerprint_marker
import feature_publisher


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def conn(tmp_path):
    c = get_connection(str(tmp_path / "fp_pub.db"))
    init_schema(c)
    init_schema_v2(c)
    init_schema_v4(c)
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


# ── make_fingerprint_marker ───────────────────────────────────────────────────

def test_fingerprint_marker_format():
    marker = make_fingerprint_marker("abc12345")
    assert marker == "<!-- automation-fingerprint:abc12345 -->"


# ── Published issue body contains fingerprint marker ─────────────────────────

def test_published_issue_body_contains_fingerprint_marker(conn, cfg):
    _insert_session(conn)
    _insert_suggestion(conn, fingerprint="fp-mark-01")
    mock_gh = MockGithubAdapter()
    result = feature_publisher.publish_suggestion(conn, cfg, "fp-mark-01",
                                                   github_adapter=mock_gh)
    assert result["status"] == "published"
    issue_num = result["github_issue_number"]
    body = mock_gh.get_issue_body(issue_num)
    expected_marker = make_fingerprint_marker("fp-mark-01")
    assert expected_marker in body


# ── Reconcile by fingerprint before title ────────────────────────────────────

def test_reconcile_by_fingerprint_before_title(conn, cfg):
    """When fingerprint marker is in an existing issue, reconcile to it (not title search)."""
    _insert_session(conn)
    _insert_suggestion(conn, fingerprint="fp-recon-01", title="Add caching support")

    # Pre-seed an existing issue with the fingerprint marker in its body
    existing_issue = GithubIssue(number=42, title="Add caching support", state="open")
    body_with_marker = f"Some description\n{make_fingerprint_marker('fp-recon-01')}"
    mock_gh = MockGithubAdapter(
        existing_issues=[existing_issue],
        existing_bodies={42: body_with_marker},
    )

    result = feature_publisher.publish_suggestion(conn, cfg, "fp-recon-01",
                                                   github_adapter=mock_gh)
    assert result["status"] == "reconciled"
    assert result["github_issue_number"] == 42
    assert mock_gh.created == []  # no new issue created


# ── Fingerprint wins over title match to a different issue ───────────────────

def test_fingerprint_wins_over_title_when_fp_found(conn, cfg):
    """If fingerprint is found in issue #10 but title matches issue #20, use #10."""
    _insert_session(conn)
    _insert_suggestion(conn, fingerprint="fp-wins-01", title="Add caching support")

    fp_issue = GithubIssue(number=10, title="Old Title (renamed)", state="open")
    title_issue = GithubIssue(number=20, title="Add caching support", state="open")
    bodies = {10: f"desc\n{make_fingerprint_marker('fp-wins-01')}"}

    mock_gh = MockGithubAdapter(
        existing_issues=[fp_issue, title_issue],
        existing_bodies=bodies,
    )

    result = feature_publisher.publish_suggestion(conn, cfg, "fp-wins-01",
                                                   github_adapter=mock_gh)
    assert result["status"] == "reconciled"
    assert result["github_issue_number"] == 10


# ── Title-only match without fingerprint → reconciliation_required ────────────

def test_title_only_match_returns_reconciliation_required(conn, cfg):
    """A title match without fingerprint must not create a new issue."""
    _insert_session(conn)
    _insert_suggestion(conn, fingerprint="fp-title-01", title="Add caching support")

    # Existing issue with matching title but NO fingerprint marker in body
    existing_issue = GithubIssue(number=99, title="Add caching support", state="open")
    mock_gh = MockGithubAdapter(
        existing_issues=[existing_issue],
        existing_bodies={99: "No fingerprint marker here"},
    )

    result = feature_publisher.publish_suggestion(conn, cfg, "fp-title-01",
                                                   github_adapter=mock_gh)
    assert result["status"] == "reconciliation_required"
    assert result["matching_issue_number"] == 99
    assert mock_gh.created == []


# ── MockGithubAdapter stores and retrieves body ───────────────────────────────

def test_mock_github_adapter_stores_body_on_create():
    mock_gh = MockGithubAdapter()
    issue = mock_gh.create_issue("My Feature", "Body text with details")
    body = mock_gh.get_issue_body(issue.number)
    assert body == "Body text with details"


def test_mock_github_adapter_find_by_fingerprint_scans_stored_bodies():
    mock_gh = MockGithubAdapter()
    mock_gh.create_issue("Feature A", f"Some text {make_fingerprint_marker('aaa111')}")
    mock_gh.create_issue("Feature B", "No marker here")

    found = mock_gh.find_issue_by_fingerprint("aaa111")
    assert found is not None
    assert found.title == "Feature A"


def test_mock_github_adapter_find_by_fingerprint_returns_none_when_missing():
    mock_gh = MockGithubAdapter()
    mock_gh.create_issue("Feature X", "No marker at all")
    found = mock_gh.find_issue_by_fingerprint("xyz999")
    assert found is None


def test_mock_github_adapter_existing_bodies_preseeded(conn, cfg):
    """Pre-seeded bodies are searched by find_issue_by_fingerprint."""
    existing = GithubIssue(number=5, title="Old Feature", state="closed")
    bodies = {5: f"body with {make_fingerprint_marker('pre-seeded')}"}
    mock_gh = MockGithubAdapter(existing_issues=[existing], existing_bodies=bodies)
    found = mock_gh.find_issue_by_fingerprint("pre-seeded")
    assert found is not None
    assert found.number == 5
