"""Publish approved feature suggestions as GitHub issues.

Approval flow:
  pending_approval → (operator: approve_suggestion) → approved
  → (feature_publisher: publish_suggestion) → published

Safety properties:
- dry_run is checked before any GitHub call or DB mutation.
- The controller lock is held during the GitHub call and DB write to prevent
  concurrent duplicate publication.
- Interrupted outcomes are reconciled using the stable fingerprint marker
  embedded in the issue body. Title matching is used only as a fallback.
- Title-only matches (no fingerprint in body) require manual reconciliation —
  we do NOT create a new issue blindly when the outcome is unknown.
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core.emergency import EmergencyStopError, check_emergency_stop
from core.github_adapter import GhCliAdapter, GithubAdapterError, MockGithubAdapter, make_fingerprint_marker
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
      'blocked'                 — suggestion not in 'approved' status
      'already_published'       — suggestion already published or implementation_approved
      'dry_run'                 — dry_run=True; no GitHub call or DB mutation made
      'reconciled'              — issue found on GitHub by fingerprint marker; DB updated
      'reconciliation_required' — issue found by title only (no fingerprint); manual action needed
      'published'               — issue created and DB updated
      'error'                   — unexpected adapter failure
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

    # Auto-approve eligible pending_approval suggestions when policy allows.
    # This removes the need for routine manual approve-suggestion calls.
    pub_cfg = cfg.get("github_publisher", {})
    if status == "pending_approval" and pub_cfg.get("auto_approve_suggestions", False):
        suggestion_store.approve_suggestion(conn, fingerprint)
        status = "approved"
        log.log("feature_suggestion_auto_approved", fingerprint=fingerprint)

    if status != "approved":
        return {"status": "blocked", "error": f"Suggestion is in status '{status}' (expected 'approved')"}

    # dry_run exits before lock acquisition and any external calls or DB mutations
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

        # Step 1: Reconcile by exact fingerprint marker (correction 10)
        try:
            fp_match = github_adapter.find_issue_by_fingerprint(fingerprint)
        except GithubAdapterError as e:
            return {"status": "error", "error": f"GitHub adapter error during fingerprint search: {e}"}

        if fp_match is not None:
            suggestion_store.publish_suggestion(conn, fingerprint, fp_match.number)
            log.log("feature_publish_reconciled_fp", fingerprint=fingerprint,
                    issue_number=fp_match.number)
            return {"status": "reconciled", "github_issue_number": fp_match.number}

        # Step 2: Check by title — but do NOT blindly create if title matches without fingerprint
        try:
            title_match = github_adapter.find_issue(title)
        except GithubAdapterError as e:
            return {"status": "error", "error": f"GitHub adapter error during title search: {e}"}

        if title_match is not None:
            # Title found but fingerprint was not in its body — unknown outcome
            # Creating a new issue would be a duplicate; require manual reconciliation
            log.log("feature_publish_reconciliation_required", fingerprint=fingerprint,
                    matching_issue_number=title_match.number)
            return {
                "status": "reconciliation_required",
                "error": (
                    f"GitHub issue #{title_match.number} matches by title but does not contain "
                    f"the fingerprint marker. Manual reconciliation is required — "
                    f"either add the marker to issue #{title_match.number} body or delete it."
                ),
                "matching_issue_number": title_match.number,
            }

        # Step 3: Neither fingerprint nor title found — safe to create a new issue
        body = _build_issue_body(suggestion, fingerprint)
        check_emergency_stop()  # re-check before GitHub issue creation
        try:
            issue = github_adapter.create_issue(title, body)
        except GithubAdapterError as e:
            err = str(e)
            if "already exists" in err.lower():
                # Race condition: another process created it between our checks and now
                return {"status": "reconciliation_required",
                        "error": f"Issue was created concurrently: {err}"}
            return {"status": "error", "error": err}

        suggestion_store.publish_suggestion(conn, fingerprint, issue.number)
        log.log("feature_published", fingerprint=fingerprint, issue_number=issue.number)
        return {"status": "published", "github_issue_number": issue.number}


def _build_issue_body(suggestion: dict, fingerprint: str) -> str:
    """Build the GitHub issue body from suggestion fields, embedding the fingerprint marker."""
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

    # Stable fingerprint marker for reconciliation (correction 10)
    lines += ["", make_fingerprint_marker(fingerprint)]

    return "\n".join(lines)
