"""Regression tests for core/issue_publisher.py."""
import json
import os
import sys
import uuid

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.db import (
    get_connection, init_schema, init_schema_v2, init_schema_v3,
    init_schema_v4, init_schema_v5, init_schema_v6, init_schema_v7,
    init_schema_v8, init_schema_v9, init_schema_v10,
)
from core.github_adapter import MockGithubAdapter, GithubIssue, make_fingerprint_marker
from core.issue_publisher import (
    publish_suggestion_issue, publish_bug_issue,
    _format_suggestion_body, _format_bug_body,
)


@pytest.fixture
def db_conn(tmp_path):
    conn = get_connection(str(tmp_path / "s.db"))
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v3(conn)
    init_schema_v4(conn)
    init_schema_v5(conn)
    init_schema_v6(conn)
    init_schema_v7(conn)
    init_schema_v8(conn)
    init_schema_v9(conn)
    init_schema_v10(conn)
    return conn


def _seed_suggestion(conn, fingerprint="fp-test-01"):
    session_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES (?, '2026-W52', 'completed', datetime('now'))",
        (session_id,),
    )
    conn.execute(
        "INSERT INTO suggestions "
        "(fingerprint, session_id, week_start, title, category, problem, solution, "
        "user_benefit, evidence, affected_modules, priority, complexity, "
        "acceptance_criteria, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'))",
        (
            fingerprint, session_id, "2026-W52",
            "Add MapList parallel threshold config",
            "performance",
            "MapList always uses 200-item threshold",
            "Make threshold configurable via ValueMapper.Configure()",
            "Allows callers to tune parallelism",
            json.dumps(["benchmark shows 15% gain"]),
            "ValueMapperCore",
            "medium", "low",
            "ValueMapper.Configure() accepts parallel threshold",
            "pending_approval",
        ),
    )
    conn.commit()
    return fingerprint


def _seed_bug(conn, bug_id=None, severity="high", classification="correctness"):
    bug_id = bug_id or str(uuid.uuid4())
    conn.execute(
        "INSERT INTO bugs "
        "(bug_id, source, classification, severity, title, description, file_path, "
        "evidence, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,datetime('now'),datetime('now'))",
        (
            bug_id, "compiler", classification, severity,
            "Null deref in MapList when source is empty",
            "MapList throws NullReferenceException on empty IEnumerable",
            "ValueMapper/ValueMapperCore/ValueMapper.cs",
            json.dumps(["CS8602 warning", "test: MapList_EmptySource_Throws"]),
            "pending_approval",
        ),
    )
    conn.commit()
    return bug_id


# ---------------------------------------------------------------------------
# Suggestion issue tests
# ---------------------------------------------------------------------------

def test_publish_suggestion_dry_run(db_conn):
    fp = _seed_suggestion(db_conn)
    adapter = MockGithubAdapter()
    result = publish_suggestion_issue(db_conn, {}, fp, adapter, dry_run=True)
    assert result["status"] == "dry_run"
    assert len(adapter.created) == 0
    record = db_conn.execute(
        "SELECT status FROM github_issue_records WHERE source_id=?", (fp,)
    ).fetchone()
    assert record is not None
    assert record["status"] == "dry_run"


def test_publish_suggestion_creates_issue(db_conn):
    fp = _seed_suggestion(db_conn)
    adapter = MockGithubAdapter()
    result = publish_suggestion_issue(db_conn, {}, fp, adapter, dry_run=False)
    assert result["status"] == "published"
    assert result["issue_number"] == 1
    assert len(adapter.created) == 1
    record = db_conn.execute(
        "SELECT status, issue_number FROM github_issue_records WHERE source_id=?", (fp,)
    ).fetchone()
    assert record["status"] == "published"
    assert record["issue_number"] == 1


def test_publish_suggestion_not_found(db_conn):
    adapter = MockGithubAdapter()
    result = publish_suggestion_issue(db_conn, {}, "nonexistent", adapter, dry_run=False)
    assert result["status"] == "not_found"


def test_publish_suggestion_deduplicates_by_record(db_conn):
    fp = _seed_suggestion(db_conn)
    adapter = MockGithubAdapter()
    # First publish
    publish_suggestion_issue(db_conn, {}, fp, adapter, dry_run=False)
    # Second attempt — same fingerprint already in github_issue_records
    result = publish_suggestion_issue(db_conn, {}, fp, adapter, dry_run=False)
    assert result["status"] == "already_published"
    assert len(adapter.created) == 1  # only created once


def test_publish_suggestion_deduplicates_by_github_fingerprint(db_conn):
    fp = _seed_suggestion(db_conn)
    # Pre-seed GitHub with existing issue carrying fingerprint marker in body
    existing_issue = GithubIssue(number=42, title="Existing", state="open")
    adapter = MockGithubAdapter(
        existing_issues=[existing_issue],
        existing_bodies={42: make_fingerprint_marker(fp)},
    )
    result = publish_suggestion_issue(db_conn, {}, fp, adapter, dry_run=False)
    assert result["status"] == "duplicate"
    assert result["issue_number"] == 42
    assert len(adapter.created) == 0
    record = db_conn.execute(
        "SELECT status FROM github_issue_records WHERE source_id=?", (fp,)
    ).fetchone()
    assert record["status"] == "duplicate"


# ---------------------------------------------------------------------------
# Bug issue tests
# ---------------------------------------------------------------------------

def test_publish_bug_dry_run(db_conn):
    bug_id = _seed_bug(db_conn)
    adapter = MockGithubAdapter()
    result = publish_bug_issue(db_conn, {}, bug_id, adapter, dry_run=True)
    assert result["status"] == "dry_run"
    assert len(adapter.created) == 0


def test_publish_bug_creates_issue(db_conn):
    bug_id = _seed_bug(db_conn)
    adapter = MockGithubAdapter()
    result = publish_bug_issue(db_conn, {}, bug_id, adapter, dry_run=False)
    assert result["status"] == "published"
    assert result["issue_number"] == 1
    assert adapter.created[0].title.startswith("[Bug]")


def test_publish_bug_deduplicates(db_conn):
    bug_id = _seed_bug(db_conn)
    adapter = MockGithubAdapter()
    publish_bug_issue(db_conn, {}, bug_id, adapter, dry_run=False)
    result = publish_bug_issue(db_conn, {}, bug_id, adapter, dry_run=False)
    assert result["status"] == "already_published"
    assert len(adapter.created) == 1


def test_publish_bug_not_found(db_conn):
    adapter = MockGithubAdapter()
    result = publish_bug_issue(db_conn, {}, "no-such-bug", adapter, dry_run=False)
    assert result["status"] == "not_found"


# ---------------------------------------------------------------------------
# Body content safety tests
# ---------------------------------------------------------------------------

def test_suggestion_body_excludes_credentials():
    suggestion = {
        "title": "Add MapList threshold config",
        "problem": "threshold is hardcoded",
        "solution": "Make configurable",
        "user_benefit": "Better perf",
        "acceptance_criteria": "Tests pass",
        "affected_modules": "Core",
        "priority": "medium",
        "complexity": "low",
    }
    body = _format_suggestion_body(suggestion, "fp-safe-01")
    sensitive_patterns = [
        "ANTHROPIC_API_KEY", "GH_TOKEN", "GITHUB_TOKEN",
        "password", "secret", "credential",
    ]
    for pat in sensitive_patterns:
        assert pat.lower() not in body.lower(), f"Body contains sensitive pattern: {pat}"
    assert make_fingerprint_marker("fp-safe-01") in body


def test_bug_body_excludes_internal_task_ids():
    bug = {
        "title": "Null deref in MapList",
        "description": "Throws on empty source",
        "severity": "high",
        "classification": "correctness",
        "source": "compiler",
        "file_path": "ValueMapper/Core/ValueMapper.cs",
        "evidence": json.dumps(["CS8602", "test_xyz"]),
    }
    body = _format_bug_body(bug, "bug-id-01")
    assert make_fingerprint_marker("bug-id-01") in body
    assert "[Bug]" not in body  # title prefix is on the GitHub issue title, not body header
    assert "Null deref" in body
