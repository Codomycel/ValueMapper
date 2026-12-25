"""Suggestion persistence, fingerprinting, and duplicate detection."""
import hashlib
import json
import re
import sqlite3

from .quota import _now_ist


def fingerprint(title: str, problem: str) -> str:
    """Stable 16-hex-char SHA-256 of normalised title + problem."""
    key = _normalize(title) + ":" + _normalize(problem)
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _normalize(text: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _word_tokens(text: str) -> set:
    return set(_normalize(text).split())


def text_similarity(a: str, b: str) -> float:
    """Jaccard similarity on normalised word tokens. Range [0.0, 1.0]."""
    sa, sb = _word_tokens(a), _word_tokens(b)
    if not sa and not sb:
        return 1.0
    intersection = len(sa & sb)
    union = len(sa | sb)
    return intersection / union if union else 0.0


def is_duplicate(
    fp: str,
    title: str,
    existing_fingerprints: set,
    existing_titles: list,
    similarity_threshold: float = 0.7,
) -> bool:
    """True if the suggestion already exists by fingerprint or near-identical title."""
    if fp in existing_fingerprints:
        return True
    for existing_title in existing_titles:
        if text_similarity(title, existing_title) >= similarity_threshold:
            return True
    return False


def get_all_fingerprints(conn: sqlite3.Connection) -> set:
    rows = conn.execute("SELECT fingerprint FROM suggestions").fetchall()
    return {r[0] for r in rows}


def get_weekly_suggestion_count(conn: sqlite3.Connection, week_start: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM suggestions WHERE week_start=?", (week_start,)
    ).fetchone()[0]


def get_daily_suggestion_count(conn: sqlite3.Connection, date_str: str) -> int:
    """Count daily_feature quota_log entries for the given IST date string (YYYY-MM-DD)."""
    return conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_feature'",
        (date_str,),
    ).fetchone()[0]


def get_suggestions_this_week(conn: sqlite3.Connection, week_start: str) -> list:
    rows = conn.execute(
        "SELECT * FROM suggestions WHERE week_start=? ORDER BY created_at",
        (week_start,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_all_suggestion_titles(conn: sqlite3.Connection) -> list:
    rows = conn.execute("SELECT title FROM suggestions").fetchall()
    return [r[0] for r in rows]


def get_suggestion(conn: sqlite3.Connection, fingerprint: str) -> dict | None:
    row = conn.execute("SELECT * FROM suggestions WHERE fingerprint=?", (fingerprint,)).fetchone()
    return dict(row) if row else None


def approve_suggestion(conn: sqlite3.Connection, fingerprint: str) -> None:
    """Transition pending_approval → approved. Raises ValueError on wrong status."""
    row = conn.execute("SELECT status FROM suggestions WHERE fingerprint=?", (fingerprint,)).fetchone()
    if row is None:
        raise ValueError(f"Suggestion not found: {fingerprint!r}")
    if row["status"] != "pending_approval":
        raise ValueError(f"Cannot approve suggestion in status '{row['status']}' (expected 'pending_approval')")
    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE suggestions SET status='approved', created_at=created_at WHERE fingerprint=?",
        (fingerprint,),
    )
    conn.commit()


def publish_suggestion(conn: sqlite3.Connection, fingerprint: str, issue_number: int) -> None:
    """Transition approved → published and persist github_issue_number. Raises ValueError on wrong status."""
    row = conn.execute("SELECT status FROM suggestions WHERE fingerprint=?", (fingerprint,)).fetchone()
    if row is None:
        raise ValueError(f"Suggestion not found: {fingerprint!r}")
    if row["status"] != "approved":
        raise ValueError(f"Cannot publish suggestion in status '{row['status']}' (expected 'approved')")
    conn.execute(
        "UPDATE suggestions SET status='published', github_issue_number=? WHERE fingerprint=?",
        (issue_number, fingerprint),
    )
    conn.commit()


def approve_for_implementation(conn: sqlite3.Connection, fingerprint: str) -> None:
    """Transition published → implementation_approved. Raises ValueError on wrong status."""
    row = conn.execute("SELECT status FROM suggestions WHERE fingerprint=?", (fingerprint,)).fetchone()
    if row is None:
        raise ValueError(f"Suggestion not found: {fingerprint!r}")
    if row["status"] != "published":
        raise ValueError(f"Cannot approve for implementation in status '{row['status']}' (expected 'published')")
    conn.execute(
        "UPDATE suggestions SET status='implementation_approved' WHERE fingerprint=?",
        (fingerprint,),
    )
    conn.commit()


def link_suggestion_task(conn: sqlite3.Connection, fingerprint: str, task_id: str) -> None:
    """Link a suggestion fingerprint to a task_id. Idempotent (INSERT OR IGNORE)."""
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT OR IGNORE INTO suggestion_tasks (fingerprint, task_id, created_at) VALUES (?,?,?)",
        (fingerprint, task_id, now),
    )
    conn.commit()


def get_suggestion_task(conn: sqlite3.Connection, fingerprint: str) -> str | None:
    """Return the task_id linked to this fingerprint, or None."""
    row = conn.execute(
        "SELECT task_id FROM suggestion_tasks WHERE fingerprint=?", (fingerprint,)
    ).fetchone()
    return row["task_id"] if row else None


def save_suggestions(
    conn: sqlite3.Connection,
    session_id: str,
    week_start: str,
    suggestions: list,
) -> int:
    """Insert new suggestions atomically. Returns count actually inserted."""
    now = _now_ist().isoformat()
    count = 0
    for s in suggestions:
        fp = fingerprint(s.title, s.problem)
        conn.execute(
            "INSERT OR IGNORE INTO suggestions "
            "(fingerprint, session_id, week_start, title, category, problem, solution, "
            "user_benefit, evidence, affected_modules, priority, complexity, "
            "acceptance_criteria, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'pending_approval',?)",
            (
                fp, session_id, week_start,
                s.title, s.category, s.problem, s.solution, s.user_benefit,
                json.dumps(s.evidence), json.dumps(s.affected_modules),
                s.priority, s.complexity, json.dumps(s.acceptance_criteria),
                now,
            ),
        )
        if conn.execute("SELECT changes()").fetchone()[0]:
            count += 1
    conn.commit()
    return count
