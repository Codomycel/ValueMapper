"""Publish validated suggestions and verified bugs as GitHub issues.

GitHub credentials are never passed to Claude execution. The github_adapter
(GhCliAdapter or MockGithubAdapter) calls gh CLI directly — credentials stay
in the environment of the process that calls this module, not in Claude's env.

Fingerprint-based deduplication prevents double-creation across runs.
Raw Claude prompts, internal task IDs, and credentials are excluded from
issue bodies.
"""
import json
import uuid

from .github_adapter import make_fingerprint_marker, GithubAdapterError
from .quota import _now_ist


def publish_suggestion_issue(
    conn,
    cfg: dict,
    suggestion_fingerprint: str,
    github_adapter,
    dry_run: bool = True,
) -> dict:
    """Publish a validated suggestion as a GitHub issue.

    Returns dict with status: 'published', 'dry_run', 'duplicate',
    'already_published', 'not_found', or 'failed'.
    """
    row = conn.execute(
        "SELECT * FROM suggestions WHERE fingerprint=?", (suggestion_fingerprint,)
    ).fetchone()
    if row is None:
        return {"status": "not_found", "fingerprint": suggestion_fingerprint}

    suggestion = dict(row)

    # Dedup against our own records
    existing = conn.execute(
        "SELECT record_id, issue_number FROM github_issue_records "
        "WHERE source_type='suggestion' AND source_id=? AND status IN ('published','duplicate','dry_run')",
        (suggestion_fingerprint,),
    ).fetchone()
    if existing:
        return {"status": "already_published", "issue_number": existing["issue_number"]}

    # Dedup against live GitHub
    existing_gh = github_adapter.find_issue_by_fingerprint(suggestion_fingerprint)
    if existing_gh:
        _record_issue(conn, "suggestion", suggestion_fingerprint, suggestion_fingerprint,
                      existing_gh.number, None, "duplicate")
        return {"status": "duplicate", "issue_number": existing_gh.number}

    title = suggestion["title"]
    body = _format_suggestion_body(suggestion, suggestion_fingerprint)

    if dry_run:
        _record_issue(conn, "suggestion", suggestion_fingerprint, suggestion_fingerprint,
                      None, None, "dry_run")
        return {"status": "dry_run"}

    try:
        issue = github_adapter.create_issue(title, body)
    except GithubAdapterError as e:
        _record_issue(conn, "suggestion", suggestion_fingerprint, suggestion_fingerprint,
                      None, None, "failed")
        return {"status": "failed", "error": str(e)}

    _record_issue(conn, "suggestion", suggestion_fingerprint, suggestion_fingerprint,
                  issue.number, None, "published")
    return {"status": "published", "issue_number": issue.number, "title": title}


def publish_bug_issue(
    conn,
    cfg: dict,
    bug_id: str,
    github_adapter,
    dry_run: bool = True,
) -> dict:
    """Publish a verified bug as a GitHub issue.

    Returns dict with status: 'published', 'dry_run', 'duplicate',
    'already_published', 'not_found', or 'failed'.
    """
    row = conn.execute("SELECT * FROM bugs WHERE bug_id=?", (bug_id,)).fetchone()
    if row is None:
        return {"status": "not_found", "bug_id": bug_id}

    bug = dict(row)

    existing = conn.execute(
        "SELECT record_id, issue_number FROM github_issue_records "
        "WHERE source_type='bug' AND source_id=? AND status IN ('published','duplicate','dry_run')",
        (bug_id,),
    ).fetchone()
    if existing:
        return {"status": "already_published", "issue_number": existing["issue_number"]}

    existing_gh = github_adapter.find_issue_by_fingerprint(bug_id)
    if existing_gh:
        _record_issue(conn, "bug", bug_id, bug_id, existing_gh.number, None, "duplicate")
        return {"status": "duplicate", "issue_number": existing_gh.number}

    title = f"[Bug] {bug['title']}"
    body = _format_bug_body(bug, bug_id)

    if dry_run:
        _record_issue(conn, "bug", bug_id, bug_id, None, None, "dry_run")
        return {"status": "dry_run"}

    try:
        issue = github_adapter.create_issue(title, body)
    except GithubAdapterError as e:
        _record_issue(conn, "bug", bug_id, bug_id, None, None, "failed")
        return {"status": "failed", "error": str(e)}

    _record_issue(conn, "bug", bug_id, bug_id, issue.number, None, "published")
    return {"status": "published", "issue_number": issue.number, "title": title}


def _format_suggestion_body(suggestion: dict, fingerprint: str) -> str:
    lines = []
    lines.append(f"## {suggestion['title']}")
    lines.append("")
    if suggestion.get("problem"):
        lines.append("### Problem")
        lines.append(suggestion["problem"])
        lines.append("")
    if suggestion.get("solution"):
        lines.append("### Proposed Approach")
        lines.append(suggestion["solution"])
        lines.append("")
    if suggestion.get("user_benefit"):
        lines.append("### User Benefit")
        lines.append(suggestion["user_benefit"])
        lines.append("")
    if suggestion.get("acceptance_criteria"):
        lines.append("### Acceptance Criteria")
        lines.append(suggestion["acceptance_criteria"])
        lines.append("")
    if suggestion.get("affected_modules"):
        lines.append(f"**Affected modules:** {suggestion['affected_modules']}")
    if suggestion.get("priority"):
        lines.append(f"**Priority:** {suggestion['priority']}")
    if suggestion.get("complexity"):
        lines.append(f"**Complexity:** {suggestion['complexity']}")
    lines.append("")
    lines.append(make_fingerprint_marker(fingerprint))
    return "\n".join(lines)


def _format_bug_body(bug: dict, fingerprint: str) -> str:
    lines = []
    lines.append(f"## {bug['title']}")
    lines.append("")
    if bug.get("description"):
        lines.append("### Description")
        lines.append(bug["description"])
        lines.append("")
    lines.append(f"**Severity:** {bug.get('severity', 'unknown')}")
    lines.append(f"**Classification:** {bug.get('classification', 'unknown')}")
    lines.append(f"**Source:** {bug.get('source', 'unknown')}")
    if bug.get("file_path"):
        lines.append(f"**File:** `{bug['file_path']}`")
    evidence_raw = bug.get("evidence", "[]")
    try:
        evidence = json.loads(evidence_raw) if isinstance(evidence_raw, str) else evidence_raw
        if evidence:
            lines.append("")
            lines.append("### Evidence")
            for item in evidence:
                lines.append(f"- {item}")
    except (json.JSONDecodeError, TypeError):
        pass
    lines.append("")
    lines.append(make_fingerprint_marker(fingerprint))
    return "\n".join(lines)


def _record_issue(
    conn,
    source_type: str,
    source_id: str,
    fingerprint: str,
    issue_number,
    issue_url,
    status: str,
) -> None:
    conn.execute(
        "INSERT INTO github_issue_records "
        "(record_id, source_type, source_id, fingerprint, issue_number, issue_url, repo, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (
            str(uuid.uuid4()),
            source_type,
            source_id,
            fingerprint,
            issue_number,
            issue_url,
            "Codomycel/ValueMapper",
            status,
            _now_ist().isoformat(),
        ),
    )
    conn.commit()
