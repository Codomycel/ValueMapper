"""Orchestrate approved feature implementation via impl_runner.

Approval flow:
  implementation_approved → (feature_fixer: create task) → pending task
  → (operator: approve task) → approved task
  → (feature_fixer: run impl) → impl_runner

Complexity and vagueness gate (correction 6):
  high-complexity, missing acceptance criteria, or vague problem/solution → blocked

Risk classification (correction 7):
  Uses cfg["risk_classification"] rules against affected_modules and category,
  not a hardcoded "security only" check.

Task creation is idempotent (correction 4):
  If the task already exists (DuplicateTask), its id is computed and the
  suggestion_tasks link is upserted. If a task exists but is not linked,
  the link is added.
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core import impl_runner, suggestion_store, task as task_mod
from core.logger import StructuredLogger


def run_feature_fix(
    conn,
    cfg: dict,
    fingerprint: str,
    claude_adapter=None,
    build_adapter=None,
    dry_run: bool | None = None,
) -> dict:
    """
    Gate feature implementation behind approval and complexity checks,
    then delegate to impl_runner.

    Returns a dict with 'status' key:
      'blocked'           — suggestion not implementation_approved, task wrong status,
                            or complexity/vagueness gate triggered
      'pending_approval'  — task created; operator must approve before impl runs
      'dry_run'           — dry_run=True forwarded from impl_runner
      'quota_exhausted'   — daily impl quota hit
      'rate_limited'      — Claude rate limit
      'failed'            — impl attempt failed
      'exhausted'         — both attempts failed
      'succeeded'         — impl succeeded; pr_draft_id included
    """
    if dry_run is None:
        dry_run = cfg.get("dry_run", True)

    log = StructuredLogger(cfg["log_dir"])

    suggestion = suggestion_store.get_suggestion(conn, fingerprint)
    if suggestion is None:
        return {"status": "blocked", "error": f"Suggestion not found: {fingerprint!r}"}

    status = suggestion["status"]
    if status != "implementation_approved":
        return {
            "status": "blocked",
            "error": f"Suggestion is in status '{status}' (expected 'implementation_approved')",
        }

    # Complexity and vagueness gate (corrections 5, 6)
    block_reason = _validate_implementable(suggestion, cfg)
    if block_reason:
        return {"status": "blocked", "error": block_reason}

    # Idempotent task creation (correction 4)
    task_id = suggestion_store.get_suggestion_task(conn, fingerprint)
    if task_id is None:
        risk = _compute_risk(suggestion, cfg)
        try:
            task_id = task_mod.submit_task(conn, "feature", suggestion["title"], risk_level=risk)
        except task_mod.DuplicateTask:
            # Task exists but not yet linked — recover by computing the deterministic ID
            task_id = task_mod.compute_task_id("feature", suggestion["title"])
        # Link is idempotent (INSERT OR IGNORE)
        suggestion_store.link_suggestion_task(conn, fingerprint, task_id)
        log.log("feature_task_created", fingerprint=fingerprint, task_id=task_id, risk=risk)
        return {
            "status": "pending_approval",
            "task_id": task_id,
            "message": "Task created; approve it with 'controller approve <task_id>' before running the fix",
        }

    # Task already exists — check eligibility
    task = task_mod.get_task(conn, task_id)
    if task["status"] not in ("approved", "failed"):
        return {
            "status": "blocked",
            "error": f"Task '{task_id}' is in status '{task['status']}' (expected 'approved' or 'failed')",
        }

    # Build impl_context from suggestion fields (matches bug_context dict shape)
    try:
        evidence = json.loads(suggestion.get("evidence", "[]"))
    except (ValueError, TypeError):
        evidence = []
    try:
        criteria_list = json.loads(suggestion.get("acceptance_criteria", "[]"))
    except (ValueError, TypeError):
        criteria_list = []
    try:
        affected = json.loads(suggestion.get("affected_modules", "[]"))
    except (ValueError, TypeError):
        affected = []

    acceptance_criteria = "\n".join(f"- {c}" for c in criteria_list) if criteria_list else ""
    impl_context = {
        "title": suggestion["title"],
        "description": f"{suggestion.get('problem', '')}\n\nSolution: {suggestion.get('solution', '')}",
        "evidence": evidence,
        "acceptance_criteria": acceptance_criteria,
        "affected_modules": ", ".join(affected),
    }

    result = impl_runner.run_implementation(
        conn, cfg, task_id, impl_context,
        claude_adapter=claude_adapter,
        build_adapter=build_adapter,
        dry_run=dry_run,
    )

    log.log("feature_fix_result", fingerprint=fingerprint, task_id=task_id,
            status=result.status)
    return {
        "status": result.status,
        "task_id": task_id,
        "attempt_id": result.attempt_id,
        "worktree_path": result.worktree_path,
        "pr_draft_id": result.pr_draft_id,
        "error": result.error,
    }


def _validate_implementable(suggestion: dict, cfg: dict) -> str | None:
    """Return an error message if the suggestion cannot be auto-implemented, else None."""
    fi_cfg = cfg.get("feature_impl", {})
    block_level = fi_cfg.get("complexity_block_level", "high")
    min_problem = fi_cfg.get("min_problem_chars", 20)
    min_solution = fi_cfg.get("min_solution_chars", 20)

    if suggestion.get("complexity") == block_level:
        return f"{block_level}-complexity suggestions are not auto-implemented"

    # Acceptance criteria required
    ac_raw = suggestion.get("acceptance_criteria", "[]")
    try:
        ac_list = json.loads(ac_raw) if isinstance(ac_raw, str) else ac_raw
    except (ValueError, TypeError):
        ac_list = []
    if not ac_list or all(not str(c).strip() for c in ac_list):
        return "missing acceptance criteria — cannot auto-implement without measurable criteria"

    # Vague requirements check
    problem = (suggestion.get("problem") or "").strip()
    if len(problem) < min_problem:
        return f"problem description too vague (under {min_problem} characters)"

    solution = (suggestion.get("solution") or "").strip()
    if len(solution) < min_solution:
        return f"solution description too vague (under {min_solution} characters)"

    return None


def _compute_risk(suggestion: dict, cfg: dict) -> str:
    """Derive risk level using existing cfg risk_classification rules."""
    risk_cfg = cfg.get("risk_classification", {})
    high_risk_paths = risk_cfg.get("high_risk_paths", [])
    high_risk_types = risk_cfg.get("high_risk_task_types", [])

    # Security category is always high risk
    if "security" in (suggestion.get("category") or "").lower():
        return "high"

    # Check affected modules against configured high-risk paths
    try:
        affected = json.loads(suggestion.get("affected_modules", "[]"))
    except (ValueError, TypeError):
        affected = []

    for module in affected:
        for hrp in high_risk_paths:
            norm_hrp = hrp.rstrip("/")
            norm_module = module.rstrip("/")
            if norm_module.startswith(norm_hrp) or norm_hrp in norm_module:
                return "high"

    # Check if category matches high-risk task types
    category = (suggestion.get("category") or "").lower()
    for hrt in high_risk_types:
        if hrt.lower() in category:
            return "high"

    return "low"
