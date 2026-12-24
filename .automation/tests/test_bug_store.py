"""Tests for bug_store — CRUD, dedup, PR draft, attempt diagnostics."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from core.db import get_connection, init_schema, init_schema_v3, init_schema_v7
from core.bug_store import (
    BugNotApproved,
    BugNotFound,
    approve_bug,
    get_all_bug_fingerprints,
    get_bug,
    get_last_attempt_diagnostics,
    get_pr_draft,
    list_bugs,
    save_attempt_diagnostics,
    save_bug,
    save_pr_draft,
    set_bug_task_id,
    update_bug_status,
)
from core.diagnostic_parser import RawFinding


@pytest.fixture
def conn(tmp_path):
    c = get_connection(str(tmp_path / "test.db"))
    init_schema(c)
    init_schema_v3(c)
    init_schema_v7(c)
    yield c
    c.close()


def _make_finding(**kw):
    defaults = dict(
        source="build", classification="confirmed", severity="high",
        title="Build error CS8625", description="Cannot convert null literal",
        file_path="ValueMapper.cs", evidence=["line1"],
    )
    defaults.update(kw)
    return RawFinding(**defaults)


def test_save_new_bug_returns_id(conn):
    bug_id = save_bug(conn, _make_finding())
    assert bug_id is not None
    assert len(bug_id) == 16


def test_duplicate_fingerprint_rejected(conn):
    f = _make_finding()
    id1 = save_bug(conn, f)
    id2 = save_bug(conn, f)
    assert id1 is not None
    assert id2 is None


def test_get_bug_returns_correct_row(conn):
    bug_id = save_bug(conn, _make_finding(title="Unique bug title"))
    bug = get_bug(conn, bug_id)
    assert bug["title"] == "Unique bug title"
    assert bug["status"] == "pending_approval"
    assert bug["classification"] == "confirmed"


def test_get_bug_raises_not_found(conn):
    with pytest.raises(BugNotFound):
        get_bug(conn, "nonexistent")


def test_approve_bug_changes_status(conn):
    bug_id = save_bug(conn, _make_finding())
    approve_bug(conn, bug_id)
    assert get_bug(conn, bug_id)["status"] == "approved"


def test_approve_already_approved_raises(conn):
    bug_id = save_bug(conn, _make_finding())
    approve_bug(conn, bug_id)
    with pytest.raises(BugNotApproved):
        approve_bug(conn, bug_id)


def test_set_bug_task_id_idempotent(conn):
    bug_id = save_bug(conn, _make_finding())
    set_bug_task_id(conn, bug_id, "task-001")
    set_bug_task_id(conn, bug_id, "task-001")
    assert get_bug(conn, bug_id)["task_id"] == "task-001"


def test_update_bug_status_transitions(conn):
    bug_id = save_bug(conn, _make_finding())
    update_bug_status(conn, bug_id, "in_progress")
    assert get_bug(conn, bug_id)["status"] == "in_progress"
    update_bug_status(conn, bug_id, "succeeded")
    assert get_bug(conn, bug_id)["status"] == "succeeded"


def test_list_bugs_filters_by_status(conn):
    save_bug(conn, _make_finding(title="Bug A", description="desc A"))
    save_bug(conn, _make_finding(title="Bug B", description="desc B"))
    id_c = save_bug(conn, _make_finding(title="Bug C", description="desc C"))
    approve_bug(conn, id_c)

    pending = list_bugs(conn, status="pending_approval")
    approved = list_bugs(conn, status="approved")
    assert len(pending) == 2
    assert len(approved) == 1


def test_get_all_bug_fingerprints(conn):
    save_bug(conn, _make_finding(title="B1", description="d1"))
    save_bug(conn, _make_finding(title="B2", description="d2"))
    fps = get_all_bug_fingerprints(conn)
    assert len(fps) == 2


def test_save_pr_draft_persists(conn):
    draft_id = save_pr_draft(
        conn, "task-1", "attempt-1",
        ["ValueMapper.cs"], "Build OK", "fix: null warning", "## Summary"
    )
    assert draft_id is not None
    draft = get_pr_draft(conn, "task-1")
    assert draft["title"] == "fix: null warning"
    assert draft["task_id"] == "task-1"


def test_get_pr_draft_returns_none_when_absent(conn):
    assert get_pr_draft(conn, "no-such-task") is None


def test_save_and_retrieve_attempt_diagnostics(conn):
    # Need an attempt row for the FK
    from core.db import init_schema
    conn.execute(
        "INSERT INTO tasks (task_id, title, task_type, risk_level, status, created_at, updated_at) "
        "VALUES ('t1','title','bug_fix','low','approved','2024-01-01','2024-01-01')"
    )
    conn.execute(
        "INSERT INTO attempts (attempt_id, task_id, attempt_num, is_retry, started_at) "
        "VALUES ('a1','t1',1,0,'2024-01-01')"
    )
    conn.commit()

    save_attempt_diagnostics(conn, "a1", build_stderr="error CS8625: ...", test_stdout="Passed: 0")
    diag = get_last_attempt_diagnostics(conn, "t1")
    assert diag is not None
    assert "CS8625" in diag["build_stderr"]
    assert "Passed: 0" in diag["test_stdout"]
