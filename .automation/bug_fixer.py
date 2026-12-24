"""Bug fix orchestrator — gates on explicit approval, delegates to impl_runner."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core.bug_store import BugNotApproved, BugNotFound, get_bug, set_bug_task_id, update_bug_status
from core.impl_runner import ImplResult, run_implementation
from core.logger import StructuredLogger
from core import task as task_mod


def run_bug_fix(
    conn,
    cfg: dict,
    bug_id: str,
    claude_adapter=None,
    build_adapter=None,
    dry_run: bool | None = None,
) -> dict:
    """
    Orchestrate an approved bug fix.

    Approval flow:
    1. Bug must have status='approved' (set by operator via bug approve <bug_id>).
    2. If no task_id: creates a task (status='pending') and returns, asking operator
       to approve the task before re-invoking.
    3. If task exists and is 'approved' (or 'failed' for retry): run impl_runner.

    Returns dict with 'status', optional 'task_id', 'attempt_id', 'pr_draft_id', 'error'.
    """
    if dry_run is None:
        dry_run = cfg.get("dry_run", True)
    log = StructuredLogger(cfg["log_dir"])

    try:
        bug = get_bug(conn, bug_id)
    except BugNotFound as e:
        return {"status": "error", "error": str(e)}

    # Gate: bug must be explicitly approved
    if bug["status"] not in ("approved", "in_progress", "failed"):
        return {
            "status": "blocked",
            "error": (
                f"Bug '{bug_id}' is in status '{bug['status']}'. "
                "Run 'bug approve <bug_id>' before fixing."
            ),
        }

    # Idempotent task creation
    task_id = bug.get("task_id")
    if not task_id:
        risk = "high" if bug["classification"] == "security" else "low"
        task_id = task_mod.submit_task(conn, "bug_fix", bug["title"], risk_level=risk)
        set_bug_task_id(conn, bug_id, task_id)
        log.log("bug_task_created", bug_id=bug_id, task_id=task_id)
        return {
            "status": "pending_approval",
            "task_id": task_id,
            "error": (
                f"Task '{task_id}' created with status 'pending'. "
                "Approve it with: controller approve " + task_id
            ),
        }

    # Load task and verify it is eligible
    try:
        task = task_mod.get_task(conn, task_id)
    except task_mod.TaskNotFound as e:
        return {"status": "error", "error": str(e)}

    if task["status"] == "pending":
        return {
            "status": "blocked",
            "task_id": task_id,
            "error": f"Task '{task_id}' is pending approval. Run: controller approve {task_id}",
        }

    if task["status"] not in ("approved", "failed"):
        return {
            "status": "blocked",
            "task_id": task_id,
            "error": f"Task '{task_id}' is in status '{task['status']}', not eligible for execution",
        }

    # Build bug_context for the prompt
    import json as _json
    evidence_raw = bug.get("evidence", "[]")
    try:
        evidence = _json.loads(evidence_raw) if isinstance(evidence_raw, str) else evidence_raw
    except Exception:
        evidence = [str(evidence_raw)]

    bug_context = {
        "title": bug["title"],
        "description": bug["description"],
        "evidence": evidence,
        "acceptance_criteria": _derive_criteria(bug),
    }

    # Delegate to shared impl_runner
    result: ImplResult = run_implementation(
        conn=conn,
        cfg=cfg,
        task_id=task_id,
        bug_context=bug_context,
        claude_adapter=claude_adapter,
        build_adapter=build_adapter,
        dry_run=dry_run,
    )

    # Reflect result back onto the bug record
    bug_terminal_map = {
        "succeeded": "succeeded",
        "exhausted": "exhausted",
        "blocked": "blocked",
        "failed": "failed",
        "rate_limited": "failed",
    }
    if result.status in bug_terminal_map:
        update_bug_status(conn, bug_id, bug_terminal_map[result.status], task_id)
    elif result.status == "dry_run":
        pass  # no DB change for dry_run
    else:
        update_bug_status(conn, bug_id, "in_progress", task_id)

    log.log("bug_fix_result", bug_id=bug_id, task_id=task_id, status=result.status)
    return {
        "status": result.status,
        "task_id": task_id,
        "attempt_id": result.attempt_id,
        "pr_draft_id": result.pr_draft_id,
        "worktree_path": result.worktree_path,
        "error": result.error,
    }


def _derive_criteria(bug: dict) -> str:
    cls = bug.get("classification", "")
    if cls == "confirmed":
        return (
            "The reported error no longer occurs. "
            "A new regression test covers the fixed scenario and passes. "
            "All existing tests continue to pass."
        )
    if cls == "security":
        return (
            "The vulnerable dependency or code path is remediated. "
            "No new vulnerabilities are introduced. All tests pass."
        )
    return (
        "The described behaviour is corrected or clearly documented. "
        "All existing tests pass."
    )
