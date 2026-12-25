"""Policy-based automatic task admission from published GitHub issues.

Replaces manual approve-task for eligible items. All decisions are logged
in task_admission_records for audit. No Claude calls — purely deterministic.
"""
import uuid

from .quota import _now_ist
from .task import submit_task, DuplicateTask

_PROTECTED_TOKENS = (
    ".csproj",
    ".sln",
    "AssemblyInfo",
    "global.json",
    "Directory.Build",
)


def admit_from_suggestions(conn, cfg: dict, dry_run: bool = True) -> dict:
    """Admit eligible published suggestions as auto-approved feature tasks.

    Returns {admitted, rejected, skipped, dry_run_would_admit}.
    """
    rows = conn.execute(
        "SELECT source_id FROM github_issue_records "
        "WHERE source_type='suggestion' AND status IN ('published','dry_run')"
    ).fetchall()

    admitted = []
    rejected = []
    skipped = []
    dry_run_would_admit = []

    for row in rows:
        fp = row["source_id"]

        # Skip if already processed
        already = conn.execute(
            "SELECT decision FROM task_admission_records WHERE source_type='suggestion' AND source_id=?",
            (fp,),
        ).fetchone()
        if already:
            skipped.append(fp)
            continue

        suggestion = conn.execute(
            "SELECT * FROM suggestions WHERE fingerprint=?", (fp,)
        ).fetchone()
        if suggestion is None:
            skipped.append(fp)
            continue

        suggestion = dict(suggestion)
        evaluation = _evaluate_suggestion(suggestion, conn, cfg)

        if not evaluation["eligible"]:
            _record_admission(conn, "suggestion", fp, None, "rejected", evaluation["reason"])
            rejected.append({"source_id": fp, "reason": evaluation["reason"]})
            continue

        risk = evaluation["risk_level"]
        title = suggestion["title"]

        if dry_run:
            dry_run_would_admit.append({"source_id": fp, "title": title, "risk": risk})
            _record_admission(conn, "suggestion", fp, None, "skipped",
                              "dry_run — would admit")
            continue

        try:
            task_id = submit_task(conn, "feature", title, risk_level=risk, approve=True)
            _record_admission(conn, "suggestion", fp, task_id, "admitted",
                              f"policy: {evaluation['reason']}")
            admitted.append(task_id)
        except DuplicateTask:
            _record_admission(conn, "suggestion", fp, None, "duplicate",
                              "task already exists")
            skipped.append(fp)

    return {
        "admitted": admitted,
        "rejected": rejected,
        "skipped": skipped,
        "dry_run_would_admit": dry_run_would_admit,
    }


def admit_from_bugs(conn, cfg: dict, dry_run: bool = True) -> dict:
    """Admit eligible published bugs as auto-approved bug_fix tasks.

    Returns {admitted, rejected, skipped, dry_run_would_admit}.
    """
    rows = conn.execute(
        "SELECT source_id FROM github_issue_records "
        "WHERE source_type='bug' AND status IN ('published','dry_run')"
    ).fetchall()

    admitted = []
    rejected = []
    skipped = []
    dry_run_would_admit = []

    for row in rows:
        bug_id = row["source_id"]

        already = conn.execute(
            "SELECT decision FROM task_admission_records WHERE source_type='bug' AND source_id=?",
            (bug_id,),
        ).fetchone()
        if already:
            skipped.append(bug_id)
            continue

        bug = conn.execute("SELECT * FROM bugs WHERE bug_id=?", (bug_id,)).fetchone()
        if bug is None:
            skipped.append(bug_id)
            continue

        bug = dict(bug)
        evaluation = _evaluate_bug(bug, conn, cfg)

        if evaluation.get("skip"):
            skipped.append(bug_id)
            continue

        if not evaluation["eligible"]:
            _record_admission(conn, "bug", bug_id, None, "rejected", evaluation["reason"])
            rejected.append({"source_id": bug_id, "reason": evaluation["reason"]})
            continue

        risk = evaluation["risk_level"]
        title = bug["title"]

        if dry_run:
            dry_run_would_admit.append({"source_id": bug_id, "title": title, "risk": risk})
            _record_admission(conn, "bug", bug_id, None, "skipped", "dry_run — would admit")
            continue

        try:
            task_id = submit_task(conn, "bug_fix", title, risk_level=risk, approve=True)
            _record_admission(conn, "bug", bug_id, task_id, "admitted",
                              f"policy: {evaluation['reason']}")
            admitted.append(task_id)
        except DuplicateTask:
            _record_admission(conn, "bug", bug_id, None, "duplicate", "task already exists")
            skipped.append(bug_id)

    return {
        "admitted": admitted,
        "rejected": rejected,
        "skipped": skipped,
        "dry_run_would_admit": dry_run_would_admit,
    }


def _evaluate_suggestion(suggestion: dict, conn, cfg: dict) -> dict:
    """Return eligibility decision for a suggestion."""
    admitter_cfg = cfg.get("task_admitter", {})
    title = suggestion.get("title", "")
    problem = suggestion.get("problem", "")
    combined = f"{title} {problem}"

    if _mentions_protected_files(combined):
        return {
            "eligible": False,
            "risk_level": "low",
            "priority": "low",
            "reason": "references protected files (.csproj/.sln/etc.)",
        }

    risk_level = suggestion.get("risk_level") or "low"
    if risk_level == "high" and not admitter_cfg.get("admit_high_risk_features", False):
        return {
            "eligible": False,
            "risk_level": risk_level,
            "priority": "low",
            "reason": "high-risk feature admission disabled (admit_high_risk_features=false)",
        }

    return {
        "eligible": True,
        "risk_level": risk_level,
        "priority": suggestion.get("priority", "medium"),
        "reason": "policy: eligible feature suggestion",
    }


def _evaluate_bug(bug: dict, conn, cfg: dict) -> dict:
    """Return eligibility decision for a bug."""
    classification = bug.get("classification", "")
    severity = bug.get("severity", "")
    status = bug.get("status", "")
    title = bug.get("title", "")
    description = bug.get("description", "")
    combined = f"{title} {description}"

    if status not in ("pending_approval", "approved"):
        return {"eligible": False, "skip": True, "risk_level": "low",
                "priority": "low", "reason": f"bug status '{status}' — already handled"}

    if classification in ("noise", "false_positive"):
        return {
            "eligible": False,
            "risk_level": "low",
            "priority": "low",
            "reason": f"classification '{classification}' — not actionable",
        }

    if _mentions_protected_files(combined):
        return {
            "eligible": False,
            "risk_level": "low",
            "priority": "low",
            "reason": "references protected files (.csproj/.sln/etc.)",
        }

    if severity in ("critical", "high"):
        return {
            "eligible": True,
            "risk_level": "high",
            "priority": "high",
            "reason": f"severity '{severity}' — priority fix",
        }

    if severity == "medium":
        return {
            "eligible": True,
            "risk_level": "low",
            "priority": "medium",
            "reason": "severity 'medium' — standard fix",
        }

    return {
        "eligible": False,
        "risk_level": "low",
        "priority": "low",
        "reason": f"severity '{severity}' — below admission threshold",
    }


def _mentions_protected_files(text: str) -> bool:
    lower = text.lower()
    return any(token.lower() in lower for token in _PROTECTED_TOKENS)


def _record_admission(
    conn,
    source_type: str,
    source_id: str,
    task_id,
    decision: str,
    reason: str,
) -> None:
    conn.execute(
        "INSERT INTO task_admission_records "
        "(record_id, source_type, source_id, task_id, decision, reason, created_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (
            str(uuid.uuid4()),
            source_type,
            source_id,
            task_id,
            decision,
            reason,
            _now_ist().isoformat(),
        ),
    )
    conn.commit()
