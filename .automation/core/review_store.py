"""Review persistence: CRUD, diff-fingerprint dedup, invalidation, PR review gate."""
import json
import sqlite3
import uuid

from .quota import _now_ist

VALID_REVIEW_RESULTS = {"passed", "changes_required", "inconclusive"}
VALID_GATE_STATUSES = {
    "review_pending", "review_passed", "review_changes_required",
    "review_skipped", "review_inconclusive",
}


class ReviewNotFound(Exception):
    pass


def save_review(
    conn: sqlite3.Connection,
    diff_fingerprint: str,
    risk_level: str,
    policy_hash: str = "",
    task_id: str | None = None,
    base_commit: str | None = None,
    result: str | None = None,
    findings: list | None = None,
    diagnostics: str | None = None,
    skipped: bool = False,
    model: str | None = None,
    turns_used: int | None = None,
) -> str:
    """Insert a review row. Returns review_id."""
    review_id = str(uuid.uuid4())
    now = _now_ist().isoformat()
    completed_at = now if (result is not None or skipped) else None
    conn.execute(
        "INSERT INTO reviews "
        "(review_id, diff_fingerprint, task_id, base_commit, policy_hash, risk_level, "
        "result, findings, diagnostics, skipped, model, turns_used, "
        "created_at, completed_at, invalidated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
        (
            review_id, diff_fingerprint, task_id, base_commit, policy_hash,
            risk_level,
            result,
            json.dumps(findings) if findings is not None else None,
            diagnostics[:2000] if diagnostics else None,
            1 if skipped else 0,
            model,
            turns_used,
            now,
            completed_at,
        ),
    )
    conn.commit()
    return review_id


def complete_review(
    conn: sqlite3.Connection,
    review_id: str,
    result: str,
    findings: list | None = None,
    diagnostics: str | None = None,
    turns_used: int | None = None,
) -> None:
    """Mark an in-progress review as complete with its validated result."""
    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE reviews SET result=?, findings=?, diagnostics=?, turns_used=?, completed_at=? "
        "WHERE review_id=?",
        (
            result,
            json.dumps(findings) if findings is not None else None,
            diagnostics[:2000] if diagnostics else None,
            turns_used,
            now,
            review_id,
        ),
    )
    conn.commit()


def get_active_review(conn: sqlite3.Connection, diff_fingerprint: str) -> dict | None:
    """
    Return a completed, non-invalidated review for this fingerprint, or None.

    Correction 5: incomplete, inconclusive, interrupted, or invalidated reviews
    are NOT returned — they must not satisfy the required review gate.
    Only returns: completed reviews (passed/changes_required) OR explicit skips.
    """
    row = conn.execute(
        "SELECT * FROM reviews "
        "WHERE diff_fingerprint=? AND invalidated_at IS NULL AND completed_at IS NOT NULL "
        "AND (skipped=1 OR result IN ('passed', 'changes_required')) "
        "ORDER BY created_at DESC LIMIT 1",
        (diff_fingerprint,),
    ).fetchone()
    return dict(row) if row else None


def invalidate_reviews(conn: sqlite3.Connection, diff_fingerprint: str) -> int:
    """Mark all active reviews for this fingerprint as invalidated. Returns count."""
    now = _now_ist().isoformat()
    cur = conn.execute(
        "UPDATE reviews SET invalidated_at=? WHERE diff_fingerprint=? AND invalidated_at IS NULL",
        (now, diff_fingerprint),
    )
    conn.commit()
    return cur.rowcount


def get_review(conn: sqlite3.Connection, review_id: str) -> dict | None:
    row = conn.execute("SELECT * FROM reviews WHERE review_id=?", (review_id,)).fetchone()
    return dict(row) if row else None


# ── PR review gate ────────────────────────────────────────────────────────────

def upsert_pr_review_gate(
    conn: sqlite3.Connection,
    draft_id: str,
    review_status: str,
    review_id: str | None = None,
) -> None:
    """Create or update the review gate for a PR draft."""
    if review_status not in VALID_GATE_STATUSES:
        raise ValueError(f"Invalid gate status '{review_status}'")
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO pr_review_gates (draft_id, review_status, review_id, updated_at) "
        "VALUES (?,?,?,?) "
        "ON CONFLICT(draft_id) DO UPDATE SET review_status=excluded.review_status, "
        "review_id=excluded.review_id, updated_at=excluded.updated_at",
        (draft_id, review_status, review_id, now),
    )
    conn.commit()


def get_pr_review_gate(conn: sqlite3.Connection, draft_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM pr_review_gates WHERE draft_id=?", (draft_id,)
    ).fetchone()
    return dict(row) if row else None


_GATE_ALLOW_ALWAYS = {"review_passed"}
_GATE_ALLOW_SKIPPED = {"review_skipped"}
_ALLOW_SKIP_RISK_LEVELS = {"low", "medium"}


def is_pr_review_satisfied(conn: sqlite3.Connection, draft_id: str) -> bool:
    """
    Return True only when the review gate explicitly allows PR readiness.

    Rules (Phase 9.1 correction 2):
      review_passed            → allow
      review_skipped + low/medium risk → allow
      review_skipped + high risk       → block (high-risk diffs must not skip review)
      review_changes_required  → block
      review_inconclusive      → block
      review_pending           → block
      no gate row              → block
    """
    gate = get_pr_review_gate(conn, draft_id)
    if gate is None:
        return False
    status = gate["review_status"]
    if status in _GATE_ALLOW_ALWAYS:
        return True
    if status in _GATE_ALLOW_SKIPPED:
        review_id = gate.get("review_id")
        if not review_id:
            return False
        review = get_review(conn, review_id)
        if review is None:
            return False
        return review["risk_level"] in _ALLOW_SKIP_RISK_LEVELS
    return False
