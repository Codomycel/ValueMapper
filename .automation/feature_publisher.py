"""Publish approved feature suggestions as GitHub issues.

Approval flow:
  pending_approval → (operator: approve_suggestion) → approved
  → (feature_publisher: publish_suggestion) → published

Safety properties:
- dry_run is checked before any GitHub call or DB mutation.
- The controller lock is held during the GitHub call and DB write to prevent
  concurrent duplicate publication.
- Interrupted outcomes are reconciled: if a GitHub issue was created but the
  DB write failed, the next call detects the existing issue by title and
  persists the number without creating a duplicate.
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core.github_adapter import GhCliAdapter, GithubAdapterError, MockGithubAdapter
from core.lock import ControllerLock
from core.logger import StructuredLogger
from core import suggestion_store


def publish_suggestion(
    conn,
    cfg: dict,
    fingerprint: str,
    github_adapter=None,
    dry_run: bool | None = None,
) -> dict:
    """
    Approve a suggestion for publication and create a GitHub issue.

    Returns a dict with 'status' key:
      'blocked'          — suggestion not in 'approved' status
      'already_published'— suggestion already published or implementation_approved
      'dry_run'          — dry_run=True; no GitHub call or DB mutation made
      'duplicate'        — issue with same title already exists on GitHub (not in DB)
      'reconciled'       — issue existed on GitHub from prior interrupted run; DB updated
      'published'        — issue created and DB updated
      'error'            — unexpected adapter failure
    """
    if dry_run is None:
        dry_run = cfg.get("dry_run", True)

    if github_adapter is None:
        github_adapter = GhCliAdapter()

    log = StructuredLogger(cfg["log_dir"])

    # Fast-fail: load suggestion and check status before acquiring the lock
    suggestion = suggestion_store.get_suggestion(conn, fingerprint)
    if suggestion is None:
        return {"status": "blocked", "error": f"Suggestion not found: {fingerprint!r}"}

    status = suggestion["status"]
    if status in ("published", "implementation_approved"):
        return {"status": "already_published", "github_issue_number": suggestion.get("github_issue_number")}
    if status != "approved":
        return {"status": "blocked", "error": f"Suggestion is in status '{status}' (expected 'approved')"}

    # dry_run exits before lock acquisition and any external calls
    if dry_run:
        log.log("feature_publish_dry_run", fingerprint=fingerprint)
        return {"status": "dry_run"}

    with ControllerLock(cfg["lock_path"]):
        # Re-check inside lock (status may have changed)
        suggestion = suggestion_store.get_suggestion(conn, fingerprint)
        status = suggestion["status"]
        if status in ("published", "implementation_approved"):
            return {"status": "already_published", "github_issue_number": suggestion.get("github_issue_number")}
        if status != "approved":
            return {"status": "blocked", "error": f"Suggestion status changed to '{status}' before lock was acquired"}

        title = suggestion["title"]

        # Reconcile: check if a GitHub issue with this title already exists (interrupted prior run)
        try:
            existing_issue = github_adapter.find_issue(title)
        except GithubAdapterError as e:
            return {"status": "error", "error": f"GitHub adapter error during reconciliation: {e}"}

        if existing_issue is not None:
            # Issue exists on GitHub but DB was not updated — reconcile
            suggestion_store.publish_suggestion(conn, fingerprint, existing_issue.number)
            log.log("feature_publish_reconciled", fingerprint=fingerprint,
                    issue_number=existing_issue.number)
            return {"status": "reconciled", "github_issue_number": existing_issue.number}

        # Build issue body from suggestion fields
        body = _build_issue_body(suggestion)

        try:
            issue = github_adapter.create_issue(title, body)
        except GithubAdapterError as e:
            err = str(e)
            if "already exists" in err.lower():
                return {"status": "duplicate", "error": err}
            return {"status": "error", "error": err}

        suggestion_store.publish_suggestion(conn, fingerprint, issue.number)
        log.log("feature_published", fingerprint=fingerprint, issue_number=issue.number)
        return {"status": "published", "github_issue_number": issue.number}


def _build_issue_body(suggestion: dict) -> str:
    """Build the GitHub issue body from suggestion fields."""
    try:
        evidence = json.loads(suggestion.get("evidence", "[]"))
    except (ValueError, TypeError):
        evidence = []
    try:
        affected = json.loads(suggestion.get("affected_modules", "[]"))
    except (ValueError, TypeError):
        affected = []
    try:
        criteria = json.loads(suggestion.get("acceptance_criteria", "[]"))
    except (ValueError, TypeError):
        criteria = []

    lines = [
        f"## {suggestion['title']}",
        "",
        f"**Category**: {suggestion.get('category', '')}  ",
        f"**Priority**: {suggestion.get('priority', '')}  ",
        f"**Complexity**: {suggestion.get('complexity', '')}",
        "",
        "## Problem",
        "",
        suggestion.get("problem", ""),
        "",
        "## Proposed Solution",
        "",
        suggestion.get("solution", ""),
        "",
        "## User Benefit",
        "",
        suggestion.get("user_benefit", ""),
    ]

    if evidence:
        lines += ["", "## Evidence", ""]
        for e in evidence:
            lines.append(f"- {e}")

    if affected:
        lines += ["", "## Affected Modules", ""]
        for m in affected:
            lines.append(f"- `{m}`")

    if criteria:
        lines += ["", "## Acceptance Criteria", ""]
        for c in criteria:
            lines.append(f"- [ ] {c}")

    return "\n".join(lines)
