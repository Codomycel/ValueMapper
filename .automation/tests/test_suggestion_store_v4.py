"""Tests for Phase 7 suggestion_store additions: approve, publish, approve_for_implementation,
link_suggestion_task, get_suggestion_task, and init_schema_v4."""
import json
import pytest

from core.db import init_schema_v2, init_schema_v4, get_connection, init_schema
from core import suggestion_store


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def full_conn(tmp_path):
    """Connection with all schema versions applied."""
    conn = get_connection(str(tmp_path / "v4.db"))
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v4(conn)
    yield conn
    conn.close()


def _insert_session(conn, session_id="sess1", week_start="2026-12-22"):
    conn.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES (?,?,'completed',?)",
        (session_id, week_start, "2026-12-22T00:00:00+05:30"),
    )
    conn.commit()


def _insert_suggestion(conn, fingerprint="fp01", status="pending_approval",
                       session_id="sess1", week_start="2026-12-22",
                       complexity="low", problem="A real problem here",
                       solution="A concrete solution here",
                       acceptance_criteria=None):
    ac = json.dumps(acceptance_criteria or ["criterion one"])
    conn.execute(
        "INSERT INTO suggestions "
        "(fingerprint, session_id, week_start, title, category, problem, solution, "
        "user_benefit, evidence, affected_modules, priority, complexity, "
        "acceptance_criteria, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            fingerprint, session_id, week_start, f"Feature {fingerprint}", "performance",
            problem, solution, "Better UX",
            json.dumps(["evidence line"]), json.dumps(["ValueMapper/ValueMapperCore/"]),
            "medium", complexity, ac, status,
            "2026-12-22T00:00:00+05:30",
        ),
    )
    conn.commit()


# ── Schema idempotency ─────────────────────────────────────────────────────────

def test_init_schema_v4_idempotent(full_conn):
    """Running init_schema_v4 twice must not raise."""
    init_schema_v4(full_conn)  # second run


def test_suggestion_tasks_table_created(full_conn):
    row = full_conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='suggestion_tasks'"
    ).fetchone()
    assert row is not None


# ── approve_suggestion ─────────────────────────────────────────────────────────

def test_approve_suggestion_transitions_status(full_conn):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="pending_approval")
    suggestion_store.approve_suggestion(full_conn, "fp01")
    row = suggestion_store.get_suggestion(full_conn, "fp01")
    assert row["status"] == "approved"


def test_approve_suggestion_wrong_status_raises(full_conn):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="published")
    with pytest.raises(ValueError, match="published"):
        suggestion_store.approve_suggestion(full_conn, "fp01")


def test_approve_suggestion_not_found_raises(full_conn):
    with pytest.raises(ValueError, match="not found"):
        suggestion_store.approve_suggestion(full_conn, "doesnotexist")


# ── publish_suggestion ─────────────────────────────────────────────────────────

def test_publish_suggestion_transitions_status_and_persists_number(full_conn):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="approved")
    suggestion_store.publish_suggestion(full_conn, "fp01", issue_number=42)
    row = suggestion_store.get_suggestion(full_conn, "fp01")
    assert row["status"] == "published"
    assert row["github_issue_number"] == 42


def test_publish_suggestion_wrong_status_raises(full_conn):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="pending_approval")
    with pytest.raises(ValueError, match="pending_approval"):
        suggestion_store.publish_suggestion(full_conn, "fp01", 1)


# ── approve_for_implementation ─────────────────────────────────────────────────

def test_approve_for_implementation_transitions_status(full_conn):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="published")
    suggestion_store.approve_for_implementation(full_conn, "fp01")
    row = suggestion_store.get_suggestion(full_conn, "fp01")
    assert row["status"] == "implementation_approved"


def test_approve_for_implementation_wrong_status_raises(full_conn):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="approved")
    with pytest.raises(ValueError, match="approved"):
        suggestion_store.approve_for_implementation(full_conn, "fp01")


# ── link_suggestion_task / get_suggestion_task ─────────────────────────────────

def test_link_and_get_suggestion_task(full_conn):
    _insert_session(full_conn)
    _insert_suggestion(full_conn)
    suggestion_store.link_suggestion_task(full_conn, "fp01", "task_abc123")
    assert suggestion_store.get_suggestion_task(full_conn, "fp01") == "task_abc123"


def test_link_suggestion_task_idempotent(full_conn):
    _insert_session(full_conn)
    _insert_suggestion(full_conn)
    suggestion_store.link_suggestion_task(full_conn, "fp01", "task_abc123")
    suggestion_store.link_suggestion_task(full_conn, "fp01", "task_abc123")  # second call must not raise
    rows = full_conn.execute(
        "SELECT COUNT(*) FROM suggestion_tasks WHERE fingerprint='fp01'"
    ).fetchone()[0]
    assert rows == 1


def test_get_suggestion_task_returns_none_when_unlinked(full_conn):
    _insert_session(full_conn)
    _insert_suggestion(full_conn)
    assert suggestion_store.get_suggestion_task(full_conn, "fp01") is None
