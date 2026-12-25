"""Task model, stable ID computation, eligibility checks."""
import hashlib
import sqlite3
import uuid

from .quota import _now_ist

VALID_TASK_TYPES = {"feature", "bug_fix", "review"}
VALID_RISK_LEVELS = {"low", "high"}
VALID_STATUSES = {"pending", "approved", "running", "succeeded", "failed", "exhausted", "cancelled", "blocked", "patch_proposed", "reviewed"}


class DuplicateTask(Exception):
    pass


class TaskNotFound(Exception):
    pass


class TaskNotEligible(Exception):
    pass


def compute_task_id(task_type: str, title: str) -> str:
    key = f"{task_type}:{title.lower().strip()}"
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def submit_task(
    conn: sqlite3.Connection,
    task_type: str,
    title: str,
    risk_level: str = "low",
    approve: bool = False,
) -> str:
    if task_type not in VALID_TASK_TYPES:
        raise ValueError(f"task_type must be one of {VALID_TASK_TYPES}")
    if risk_level not in VALID_RISK_LEVELS:
        raise ValueError(f"risk_level must be one of {VALID_RISK_LEVELS}")

    task_id = compute_task_id(task_type, title)
    existing = conn.execute(
        "SELECT status FROM tasks WHERE task_id=?", (task_id,)
    ).fetchone()
    if existing:
        raise DuplicateTask(
            f"Task '{task_id}' already exists with status '{existing['status']}'"
        )

    now = _now_ist().isoformat()
    status = "approved" if approve else "pending"
    conn.execute(
        "INSERT INTO tasks (task_id, title, task_type, risk_level, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (task_id, title, task_type, risk_level, status, now, now),
    )
    conn.commit()
    return task_id


def get_task(conn: sqlite3.Connection, task_id: str) -> dict:
    row = conn.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
    if row is None:
        raise TaskNotFound(f"No task with id '{task_id}'")
    return dict(row)


def approve_task(conn: sqlite3.Connection, task_id: str) -> None:
    task = get_task(conn, task_id)
    if task["status"] not in ("pending",):
        raise TaskNotEligible(
            f"Cannot approve task in status '{task['status']}'"
        )
    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE tasks SET status='approved', updated_at=? WHERE task_id=?",
        (now, task_id),
    )
    conn.commit()


def update_task_status(conn: sqlite3.Connection, task_id: str, status: str) -> None:
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid status '{status}'")
    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE tasks SET status=?, updated_at=? WHERE task_id=?",
        (status, now, task_id),
    )
    conn.commit()


def count_attempts(conn: sqlite3.Connection, task_id: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE task_id=?", (task_id,)
    ).fetchone()[0]


def get_last_attempt(conn: sqlite3.Connection, task_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM attempts WHERE task_id=? ORDER BY attempt_num DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    return dict(row) if row else None


def create_attempt(conn: sqlite3.Connection, task_id: str, attempt_num: int, is_retry: bool) -> str:
    attempt_id = str(uuid.uuid4())
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO attempts (attempt_id, task_id, attempt_num, is_retry, started_at) "
        "VALUES (?,?,?,?,?)",
        (attempt_id, task_id, attempt_num, 1 if is_retry else 0, now),
    )
    conn.commit()
    return attempt_id


def close_attempt(conn: sqlite3.Connection, attempt_id: str, outcome: str) -> None:
    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE attempts SET completed_at=?, outcome=? WHERE attempt_id=?",
        (now, outcome, attempt_id),
    )
    conn.commit()


def derive_task_status(outcome: str, attempt_num: int, max_retries: int) -> str:
    if outcome == "success":
        return "succeeded"
    if outcome in ("failure",):
        # attempt_num is 1-based; total allowed = max_retries + 1
        if attempt_num > max_retries:
            return "exhausted"
        return "failed"
    if outcome == "rate_limited":
        return "failed"
    # interrupted / unknown — leave as running so operator investigates
    return "running"


def list_tasks(conn: sqlite3.Connection, limit: int = 20) -> list:
    rows = conn.execute(
        "SELECT task_id, task_type, risk_level, status, created_at "
        "FROM tasks ORDER BY created_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]
