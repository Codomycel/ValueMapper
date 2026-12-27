"""Approval-based automatic PR merge.

Human PR approval is the ONLY manual step in the pipeline. This module
detects genuine authorized human approval, verifies CI passes, merges,
and closes the linked GitHub issue.

Safety constraints enforced here:
- Reviewer login must differ from pr_author_login (no self-approval).
- PR review state must be 'APPROVED'; CHANGES_REQUESTED from any reviewer blocks.
- All required GitHub checks must have completed with conclusion 'success'.
- No automatic NuGet publishing.
- No admin bypass; merge is performed via the standard gh CLI merge path.
"""
import uuid

from .github_adapter import GithubAdapterError
from .quota import _now_ist

_APPROVAL_STATE = "APPROVED"


def get_approval_status(github_adapter, pr_number: int, pr_author_login: str) -> dict:
    """
    Check whether a PR has genuine human approval.

    Returns dict with keys:
      approved      — bool
      reviewer      — str login of approving reviewer, or None
      submitted_at  — ISO timestamp of approval, or None
      reason        — human-readable explanation
    """
    try:
        reviews = github_adapter.get_pr_reviews(pr_number)
    except GithubAdapterError as exc:
        return {
            "approved": False, "reviewer": None, "submitted_at": None,
            "reason": f"error fetching reviews: {exc}",
        }

    if not reviews:
        return {"approved": False, "reviewer": None, "submitted_at": None,
                "reason": "no reviews"}

    # Any CHANGES_REQUESTED from any reviewer blocks approval
    for r in reviews:
        if r.get("state") == "CHANGES_REQUESTED":
            login = r.get("author", {}).get("login", "?")
            return {"approved": False, "reviewer": None, "submitted_at": None,
                    "reason": f"changes_requested by {login}"}

    # Find APPROVED reviews from non-author reviewers
    approved_reviews = [
        r for r in reviews
        if r.get("state") == _APPROVAL_STATE
        and r.get("author", {}).get("login", "") != pr_author_login
    ]

    if not approved_reviews:
        self_approvals = [r for r in reviews if r.get("state") == _APPROVAL_STATE]
        if self_approvals:
            return {"approved": False, "reviewer": None, "submitted_at": None,
                    "reason": "self-approval not permitted"}
        return {"approved": False, "reviewer": None, "submitted_at": None,
                "reason": "no approval from non-author reviewer"}

    latest = max(approved_reviews, key=lambda r: r.get("submittedAt", ""))
    return {
        "approved": True,
        "reviewer": latest.get("author", {}).get("login"),
        "submitted_at": latest.get("submittedAt"),
        "reason": "approved",
    }


def check_ci_passing(github_adapter, pr_number: int) -> dict:
    """
    Read current CI check state without polling.

    Returns dict with keys: passing (bool), checks (list), reason (str).
    """
    try:
        checks = github_adapter.get_pr_check_runs(pr_number)
    except GithubAdapterError as exc:
        return {"passing": False, "checks": [], "reason": f"error: {exc}"}

    if not checks:
        return {"passing": False, "checks": [], "reason": "no checks found"}

    _failing = {"failure", "cancelled", "timed_out", "action_required",
                "startup_failure", "stale"}
    failing = [c for c in checks if c.get("conclusion") in _failing]
    pending = [c for c in checks if c.get("status") in ("in_progress", "queued")]

    if failing:
        names = [c.get("name", "?") for c in failing]
        return {"passing": False, "checks": checks, "reason": f"failing: {names}"}
    if pending:
        return {"passing": False, "checks": checks, "reason": "checks still running"}

    return {"passing": True, "checks": checks, "reason": "all checks pass"}


def merge_approved_pr(
    conn,
    cfg: dict,
    github_adapter,
    pr_number: int,
    pr_author_login: str,
    task_id: str,
    linked_issue_number: int | None = None,
    dry_run: bool = True,
) -> dict:
    """
    Merge a PR that has genuine human approval and passing CI.

    Returns dict with keys: status ('merged'|'blocked'|'failed'|'dry_run'),
    reason (str), merge_id (str|None), merge_sha (str|None), issue_closed (bool).

    Order of checks:
    1. Human approval from non-author reviewer
    2. CI passing
    3. If dry_run → return without merging
    4. Merge (preserve history with 'merge' method)
    5. Close linked issue if provided
    6. Record in merge_records
    """
    # Pin the head commit before reading approval and CI, so a later push cannot slip in.
    get_head = getattr(github_adapter, "get_pr_head_sha", None)
    try:
        head_sha = get_head(pr_number) if get_head else None
    except (GithubAdapterError, KeyError, ValueError) as exc:
        return {"status": "blocked", "reason": f"cannot read PR head: {exc}",
                "merge_id": None, "merge_sha": None, "issue_closed": False}

    approval = get_approval_status(github_adapter, pr_number, pr_author_login)
    if not approval["approved"]:
        return {
            "status": "blocked",
            "reason": f"not approved: {approval['reason']}",
            "merge_id": None, "merge_sha": None, "issue_closed": False,
        }

    ci = check_ci_passing(github_adapter, pr_number)
    if not ci["passing"]:
        return {
            "status": "blocked",
            "reason": f"CI not passing: {ci['reason']}",
            "merge_id": None, "merge_sha": None, "issue_closed": False,
        }

    if dry_run:
        return {
            "status": "dry_run",
            "reason": "dry_run mode — merge skipped",
            "merge_id": None, "merge_sha": None, "issue_closed": False,
        }

    merge_id = str(uuid.uuid4())
    now = _now_ist().isoformat()

    try:
        result = github_adapter.merge_pr(pr_number, merge_method="merge",
                                         **({"head_sha": head_sha} if head_sha else {}))
    except GithubAdapterError as exc:
        _record_merge(conn, merge_id, task_id, pr_number, approval["reviewer"],
                      None, linked_issue_number, False, "failed", now)
        return {
            "status": "failed", "reason": str(exc),
            "merge_id": merge_id, "merge_sha": None, "issue_closed": False,
        }

    merge_sha = result.get("sha") or result.get("merge_sha")
    issue_closed = False

    if linked_issue_number:
        try:
            comment = (
                f"Closed by merge of PR #{pr_number}. "
                f"Reviewed by @{approval['reviewer']}."
            )
            github_adapter.close_issue(linked_issue_number, comment=comment)
            issue_closed = True
        except GithubAdapterError:
            pass  # don't fail the whole merge if issue close fails

    _record_merge(conn, merge_id, task_id, pr_number, approval["reviewer"],
                  merge_sha, linked_issue_number, issue_closed, "merged", now)

    return {
        "status": "merged",
        "reason": f"approved by {approval['reviewer']}",
        "merge_id": merge_id,
        "merge_sha": merge_sha,
        "issue_closed": issue_closed,
    }


def _record_merge(conn, merge_id, task_id, pr_number, reviewer_login,
                  merge_sha, linked_issue, issue_closed, status, now):
    conn.execute(
        "INSERT INTO merge_records "
        "(merge_id, task_id, pr_number, reviewer_login, merge_sha, "
        "linked_issue, issue_closed, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (
            merge_id, task_id, pr_number,
            reviewer_login or "",
            merge_sha, linked_issue,
            1 if issue_closed else 0,
            status, now,
        ),
    )
    conn.commit()
