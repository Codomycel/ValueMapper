"""Regression tests for core/task_admitter.py."""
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
from core.task_admitter import (
    admit_from_suggestions, admit_from_bugs,
    _evaluate_suggestion, _evaluate_bug, _mentions_protected_files,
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


def _seed_suggestion(conn, fingerprint="fp-admit-01", risk_level="low"):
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
            "Configurable parallel threshold",
            "performance",
            "Threshold is hardcoded",
            "Make it configurable",
            "Better perf",
            json.dumps([]),
            "ValueMapperCore",
            "medium", "low",
            "ValueMapper.Configure() accepts int",
            "pending_approval",
        ),
    )
    conn.commit()
    return fingerprint


def _seed_bug(conn, bug_id=None, severity="high", classification="correctness",
              status="pending_approval", title=None):
    bug_id = bug_id or str(uuid.uuid4())
    title = title or "Null deref in MapList"
    conn.execute(
        "INSERT INTO bugs "
        "(bug_id, source, classification, severity, title, description, file_path, "
        "evidence, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,datetime('now'),datetime('now'))",
        (
            bug_id, "compiler", classification, severity,
            title,
            "Throws on empty source",
            "ValueMapper/ValueMapperCore/ValueMapper.cs",
            json.dumps([]),
            status,
        ),
    )
    conn.commit()
    return bug_id


def _seed_issue_record(conn, source_type, source_id, status="published"):
    conn.execute(
        "INSERT INTO github_issue_records "
        "(record_id, source_type, source_id, fingerprint, issue_number, issue_url, repo, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,datetime('now'))",
        (str(uuid.uuid4()), source_type, source_id, source_id, 1, None,
         "Codomycel/ValueMapper", status),
    )
    conn.commit()


# ---------------------------------------------------------------------------
# _mentions_protected_files
# ---------------------------------------------------------------------------

def test_mentions_protected_files_csproj():
    assert _mentions_protected_files("modify ValueMapper.csproj") is True


def test_mentions_protected_files_sln():
    assert _mentions_protected_files("update ValueMapper.sln file") is True


def test_mentions_protected_files_global_json():
    assert _mentions_protected_files("change global.json SDK version") is True


def test_mentions_protected_files_clean():
    assert _mentions_protected_files("add MapList overload in ValueMapper.cs") is False


# ---------------------------------------------------------------------------
# _evaluate_bug policy
# ---------------------------------------------------------------------------

def test_evaluate_bug_high_severity_eligible():
    bug = {"classification": "correctness", "severity": "high",
           "status": "pending_approval", "title": "Null deref", "description": ""}
    result = _evaluate_bug(bug, None, {})
    assert result["eligible"] is True
    assert result["risk_level"] == "high"
    assert result["priority"] == "high"


def test_evaluate_bug_medium_severity_eligible():
    bug = {"classification": "correctness", "severity": "medium",
           "status": "pending_approval", "title": "Bad output", "description": ""}
    result = _evaluate_bug(bug, None, {})
    assert result["eligible"] is True
    assert result["risk_level"] == "low"


def test_evaluate_bug_low_severity_rejected():
    bug = {"classification": "correctness", "severity": "low",
           "status": "pending_approval", "title": "Minor issue", "description": ""}
    result = _evaluate_bug(bug, None, {})
    assert result["eligible"] is False


def test_evaluate_bug_noise_rejected():
    bug = {"classification": "noise", "severity": "high",
           "status": "pending_approval", "title": "Warning", "description": ""}
    result = _evaluate_bug(bug, None, {})
    assert result["eligible"] is False
    assert "noise" in result["reason"]


def test_evaluate_bug_already_handled_skipped():
    bug = {"classification": "correctness", "severity": "high",
           "status": "succeeded", "title": "Done bug", "description": ""}
    result = _evaluate_bug(bug, None, {})
    assert result.get("skip") is True


def test_evaluate_bug_protected_file_rejected():
    bug = {"classification": "correctness", "severity": "high",
           "status": "pending_approval",
           "title": "Fix ValueMapper.csproj target",
           "description": ""}
    result = _evaluate_bug(bug, None, {})
    assert result["eligible"] is False
    assert "protected" in result["reason"]


# ---------------------------------------------------------------------------
# _evaluate_suggestion policy
# ---------------------------------------------------------------------------

def test_evaluate_suggestion_eligible():
    suggestion = {"title": "Add threshold config", "problem": "hardcoded value",
                  "risk_level": "low"}
    result = _evaluate_suggestion(suggestion, None, {})
    assert result["eligible"] is True


def test_evaluate_suggestion_high_risk_rejected_by_default():
    suggestion = {"title": "Rewrite mapper", "problem": "needs redesign",
                  "risk_level": "high"}
    result = _evaluate_suggestion(suggestion, None, {})
    assert result["eligible"] is False
    assert "high-risk" in result["reason"]


def test_evaluate_suggestion_high_risk_admitted_when_flag_set():
    suggestion = {"title": "Rewrite mapper", "problem": "needs redesign",
                  "risk_level": "high"}
    cfg = {"task_admitter": {"admit_high_risk_features": True}}
    result = _evaluate_suggestion(suggestion, None, cfg)
    assert result["eligible"] is True


def test_evaluate_suggestion_protected_file_rejected():
    suggestion = {"title": "Update ValueMapper.sln targets", "problem": "build issue",
                  "risk_level": "low"}
    result = _evaluate_suggestion(suggestion, None, {})
    assert result["eligible"] is False


# ---------------------------------------------------------------------------
# admit_from_suggestions / admit_from_bugs integration
# ---------------------------------------------------------------------------

def test_no_admission_when_not_published(db_conn):
    fp = _seed_suggestion(db_conn)
    # No github_issue_records → nothing to admit
    result = admit_from_suggestions(db_conn, {}, dry_run=False)
    assert result["admitted"] == []
    assert result["dry_run_would_admit"] == []


def test_admit_eligible_suggestion_dry_run(db_conn):
    fp = _seed_suggestion(db_conn)
    _seed_issue_record(db_conn, "suggestion", fp, "published")
    result = admit_from_suggestions(db_conn, {}, dry_run=True)
    assert len(result["dry_run_would_admit"]) == 1
    assert result["admitted"] == []
    # Task must NOT have been created
    task = db_conn.execute("SELECT * FROM tasks LIMIT 1").fetchone()
    assert task is None


def test_admit_eligible_suggestion_live(db_conn):
    fp = _seed_suggestion(db_conn)
    _seed_issue_record(db_conn, "suggestion", fp, "published")
    result = admit_from_suggestions(db_conn, {}, dry_run=False)
    assert len(result["admitted"]) == 1
    task = db_conn.execute(
        "SELECT status FROM tasks WHERE task_id=?", (result["admitted"][0],)
    ).fetchone()
    assert task["status"] == "approved"


def test_duplicate_task_skipped(db_conn):
    fp = _seed_suggestion(db_conn)
    _seed_issue_record(db_conn, "suggestion", fp, "published")
    # Admit once
    admit_from_suggestions(db_conn, {}, dry_run=False)
    # Admit again — task_admission_records already has entry → skipped
    result = admit_from_suggestions(db_conn, {}, dry_run=False)
    assert len(result["admitted"]) == 0
    assert fp in result["skipped"]


def test_admit_high_severity_bug(db_conn):
    bug_id = _seed_bug(db_conn, severity="high")
    _seed_issue_record(db_conn, "bug", bug_id, "published")
    result = admit_from_bugs(db_conn, {}, dry_run=False)
    assert len(result["admitted"]) == 1
    task = db_conn.execute(
        "SELECT task_type, status FROM tasks WHERE task_id=?", (result["admitted"][0],)
    ).fetchone()
    assert task["task_type"] == "bug_fix"
    assert task["status"] == "approved"


def test_reject_low_severity_bug(db_conn):
    bug_id = _seed_bug(db_conn, severity="low")
    _seed_issue_record(db_conn, "bug", bug_id, "published")
    result = admit_from_bugs(db_conn, {}, dry_run=False)
    assert len(result["admitted"]) == 0
    assert len(result["rejected"]) == 1


def test_dry_run_does_not_create_task(db_conn):
    bug_id = _seed_bug(db_conn, severity="high")
    _seed_issue_record(db_conn, "bug", bug_id, "published")
    result = admit_from_bugs(db_conn, {}, dry_run=True)
    assert len(result["dry_run_would_admit"]) == 1
    task = db_conn.execute("SELECT * FROM tasks LIMIT 1").fetchone()
    assert task is None
