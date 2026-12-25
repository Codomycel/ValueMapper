"""Bug persistence: CRUD, fingerprinting, dedup, PR draft and attempt diagnostics."""
import json
import sqlite3
import uuid

from .diagnostic_parser import RawFinding, fingerprint_finding
from .quota import _now_ist

VALID_BUG_STATUSES = {
    "pending_approval", "approved", "in_progress",
    "succeeded", "failed", "blocked", "exhausted",
}


class BugNotFound(Exception):
    pass


class BugNotApproved(Exception):
    pass


def save_bug(conn: sqlite3.Connection, finding: RawFinding) -> str | None:
    """Insert a new bug. Returns bug_id, or None if already exists (dedup by fingerprint)."""
    bug_id = fingerprint_finding(finding.source, finding.title, finding.description)
    existing = conn.execute(
        "SELECT bug_id FROM bugs WHERE bug_id=?", (bug_id,)
    ).fetchone()
    if existing:
        return None

    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO bugs "
        "(bug_id, source, classification, severity, title, description, file_path, evidence, "
        "status, task_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            bug_id,
            finding.source,
            finding.classification,
            finding.severity,
            finding.title,
            finding.description,
            finding.file_path,
            json.dumps(finding.evidence),
            "pending_approval",
            None,
            now,
            now,
        ),
    )
    conn.commit()
    return bug_id


def get_bug(conn: sqlite3.Connection, bug_id: str) -> dict:
    row = conn.execute("SELECT * FROM bugs WHERE bug_id=?", (bug_id,)).fetchone()
    if row is None:
        raise BugNotFound(f"No bug with id '{bug_id}'")
    return dict(row)


def approve_bug(conn: sqlite3.Connection, bug_id: str) -> None:
    """Mark a bug as approved for implementation."""
    bug = get_bug(conn, bug_id)
    if bug["status"] != "pending_approval":
        raise BugNotApproved(
            f"Bug '{bug_id}' cannot be approved from status '{bug['status']}'"
        )
    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE bugs SET status='approved', updated_at=? WHERE bug_id=?", (now, bug_id)
    )
    conn.commit()


def set_bug_task_id(conn: sqlite3.Connection, bug_id: str, task_id: str) -> None:
    """Associate a bug with its implementation task (idempotent)."""
    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE bugs SET task_id=?, updated_at=? WHERE bug_id=?", (task_id, now, bug_id)
    )
    conn.commit()


def update_bug_status(
    conn: sqlite3.Connection,
    bug_id: str,
    status: str,
    task_id: str | None = None,
) -> None:
    if status not in VALID_BUG_STATUSES:
        raise ValueError(f"Invalid bug status '{status}'")
    now = _now_ist().isoformat()
    if task_id is not None:
        conn.execute(
            "UPDATE bugs SET status=?, task_id=?, updated_at=? WHERE bug_id=?",
            (status, task_id, now, bug_id),
        )
    else:
        conn.execute(
            "UPDATE bugs SET status=?, updated_at=? WHERE bug_id=?",
            (status, now, bug_id),
        )
    conn.commit()


def list_bugs(conn: sqlite3.Connection, status: str | None = None) -> list[dict]:
    if status:
        rows = conn.execute(
            "SELECT * FROM bugs WHERE status=? ORDER BY created_at DESC", (status,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM bugs ORDER BY created_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_all_bug_fingerprints(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT bug_id FROM bugs").fetchall()
    return {r[0] for r in rows}


def save_pr_draft(
    conn: sqlite3.Connection,
    task_id: str,
    attempt_id: str,
    changed_files: list[str],
    build_summary: str,
    title: str,
    body: str,
) -> str:
    draft_id = str(uuid.uuid4())
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO pr_drafts "
        "(draft_id, task_id, attempt_id, title, body, changed_files, build_summary, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (draft_id, task_id, attempt_id, title, body,
         json.dumps(changed_files), build_summary, now),
    )
    conn.commit()
    return draft_id


def get_pr_draft(conn: sqlite3.Connection, task_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM pr_drafts WHERE task_id=? ORDER BY created_at DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    return dict(row) if row else None


def get_pr_draft_by_id(conn: sqlite3.Connection, draft_id: str) -> dict | None:
    """Look up a PR draft by its primary key."""
    row = conn.execute(
        "SELECT * FROM pr_drafts WHERE draft_id=?", (draft_id,)
    ).fetchone()
    return dict(row) if row else None


def save_attempt_diagnostics(
    conn: sqlite3.Connection,
    attempt_id: str,
    build_stdout: str = "",
    build_stderr: str = "",
    test_stdout: str = "",
    test_stderr: str = "",
    scope_issues: list | None = None,
    build_exit_code: int | None = None,
    test_exit_code: int | None = None,
) -> None:
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT OR REPLACE INTO attempt_diagnostics "
        "(attempt_id, build_stdout, build_stderr, test_stdout, test_stderr, "
        "scope_issues, build_exit_code, test_exit_code, recorded_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (
            attempt_id,
            build_stdout[:8000],
            build_stderr[:4000],
            test_stdout[:8000],
            test_stderr[:4000],
            json.dumps(scope_issues or []),
            build_exit_code,
            test_exit_code,
            now,
        ),
    )
    conn.commit()


def get_last_attempt_diagnostics(conn: sqlite3.Connection, task_id: str) -> dict | None:
    """Return diagnostics from the most recent attempt for a task."""
    row = conn.execute(
        "SELECT ad.* FROM attempt_diagnostics ad "
        "JOIN attempts a ON a.attempt_id = ad.attempt_id "
        "WHERE a.task_id=? ORDER BY a.attempt_num DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    return dict(row) if row else None
