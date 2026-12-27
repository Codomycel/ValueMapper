"""Supervised code review pilot for proposed patches.

Design:
- Reuses PilotClaudeAdapter with model=IMPL_PILOT_MODEL (Sonnet).
- Consumes one daily_review quota slot under the global ControllerLock.
- Compiler evidence (new warnings) blocks PR readiness independently of AI result.
- Saves review via review_store (save_review / complete_review).
- Sets task status to 'reviewed'.
- Bypasses isolation_verified gate intentionally (like impl pilot bypasses
  impl_runner.isolation_verified); this is a manually-triggered one-shot command.
- global dry_run=true and isolation_verified=false are unchanged.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from code_reviewer import ReviewParseError, parse_review_output
from core import circuit_breaker as cb_mod
from core import review_store
from core import state as state_mod
from core import task as task_mod
from core.bug_store import get_pr_draft
from core.claude_adapter import (
    IMPL_PILOT_MODEL,
    PilotClaudeAdapter,
    PilotRestrictionError,
    resolve_claude_executable,
    verify_pilot_cli,
    verify_subscription_auth,
)
from core.diff_classifier import diff_fingerprint
from core.emergency import check_emergency_stop, check_stop_today
from core.lock import ControllerLock
from core.logger import StructuredLogger
from core.quota import QuotaExceeded, _now_ist, check_quota, reserve_slot


REVIEW_PILOT_MAX_TURNS = 1
REVIEW_PILOT_MAX_PROMPT_CHARS = 16000
REVIEW_PILOT_TIMEOUT_SECONDS = 300


def build_review_prompt(diff_text: str, compiler_evidence: dict) -> str:
    warnings = compiler_evidence.get("warnings", [])
    warning_lines = "\n".join(f"  - {w}" for w in warnings) if warnings else "  (none)"
    test_count = compiler_evidence.get("test_count", 0)
    return (
        "You are a C# code reviewer. Review the following unified diff for correctness, "
        "null-safety, thread safety, and backward compatibility.\n\n"
        "## Compiler Evidence\n"
        f"Build: {'succeeded' if compiler_evidence.get('build_ok') else 'failed'}\n"
        f"Tests: {test_count}/25 passing\n"
        f"New compiler warnings introduced by this diff:\n{warning_lines}\n\n"
        "## Diff\n"
        "```diff\n"
        f"{diff_text.rstrip()}\n"
        "```\n\n"
        "## Instructions\n"
        "Output ONLY a JSON object with these keys:\n"
        '  "result": "passed" | "changes_required" | "inconclusive"\n'
        '  "summary": string (one-paragraph summary)\n'
        '  "findings": array of {severity, file, line, description, evidence, recommendation}\n\n'
        "severity values: critical | major | minor | info\n"
        "If new compiler warnings are present, result MUST be 'changes_required'.\n"
    )


def _findings_to_json(findings) -> list:
    return [
        {
            "severity": f.severity,
            "file": f.file,
            "line": f.line,
            "description": f.description,
            "evidence": f.evidence,
            "recommendation": f.recommendation,
        }
        for f in findings
    ]


def run_review_pilot(
    conn,
    cfg: dict,
    task_id: str,
    patch_id: str,
    compiler_evidence: dict,
    adapter=None,
) -> dict:
    """
    Run a supervised AI code review for a proposed patch.

    compiler_evidence: {build_ok: bool, test_count: int, warnings: list[str]}

    Returns dict:
      status: reviewed | failed | blocked | quota_exhausted
      review_id, ai_result, warnings_blocked, pr_ready, gate, findings, summary, error
    """
    policies = cfg.get("policies", {})
    log = StructuredLogger(cfg["log_dir"])

    def _blocked(msg: str) -> dict:
        return {
            "status": "blocked", "review_id": None, "ai_result": None,
            "warnings_blocked": False, "pr_ready": False, "gate": None, "error": msg,
        }

    # Pre-lock guards
    check_emergency_stop()
    check_stop_today()

    try:
        task = task_mod.get_task(conn, task_id)
    except task_mod.TaskNotFound as e:
        return _blocked(str(e))

    if task["status"] != "patch_proposed":
        return _blocked(
            f"Task is in status '{task['status']}', expected 'patch_proposed'"
        )

    try:
        cb_mod.check_open(conn)
    except cb_mod.CircuitBreakerOpen as e:
        return _blocked(str(e))

    if state_mod.is_paused(conn):
        return _blocked("Controller is paused")

    # Load patch diff
    row = conn.execute(
        "SELECT diff_text FROM proposed_patches WHERE patch_id=? AND task_id=?",
        (patch_id, task_id),
    ).fetchone()
    if row is None:
        return _blocked(f"Patch not found: patch_id={patch_id} task_id={task_id}")
    diff_text = row["diff_text"]

    # Resolve executable before consuming quota
    if adapter is None:
        exe = resolve_claude_executable()
        if not exe:
            return _blocked("Claude CLI not found; no quota slot consumed")
        try:
            verify_pilot_cli(exe)
            verify_subscription_auth(exe)
        except PilotRestrictionError as e:
            return _blocked(str(e))
        adapter = PilotClaudeAdapter(exe, model=IMPL_PILOT_MODEL)

    # Acquire global ControllerLock
    with ControllerLock(cfg["lock_path"]):

        check_emergency_stop()
        check_stop_today()

        task = task_mod.get_task(conn, task_id)
        if task["status"] != "patch_proposed":
            return _blocked(
                f"Task status changed to '{task['status']}' before lock"
            )

        try:
            cb_mod.check_open(conn)
        except cb_mod.CircuitBreakerOpen as e:
            return _blocked(str(e))

        if state_mod.is_paused(conn):
            return _blocked("Controller is paused (re-checked inside lock)")

        # Quota check and reserve
        try:
            check_quota(conn, "review", "high", policies)
        except QuotaExceeded as e:
            return {
                "status": "quota_exhausted", "review_id": None, "ai_result": None,
                "warnings_blocked": False, "pr_ready": False, "gate": None,
                "error": str(e),
            }
        reserve_slot(conn, task_id, "review", policies)

        # Build prompt and check length
        prompt = build_review_prompt(diff_text, compiler_evidence)
        if len(prompt) > REVIEW_PILOT_MAX_PROMPT_CHARS:
            return {
                "status": "failed", "review_id": None, "ai_result": None,
                "warnings_blocked": False, "pr_ready": False, "gate": None,
                "error": f"Prompt too long: {len(prompt)} chars",
            }

        # Save review record (pending completion)
        import sqlite3 as _sqlite3
        fp = diff_fingerprint(diff_text)
        try:
            review_id = review_store.save_review(
                conn,
                diff_fingerprint=fp,
                risk_level="high",
                task_id=task_id,
                model=IMPL_PILOT_MODEL,
            )
        except _sqlite3.OperationalError as exc:
            # Quota slot already reserved; do NOT invoke Claude — return error so
            # the operator can inspect and no AI call is silently dropped or duplicated.
            return {
                "status": "failed", "review_id": None, "ai_result": None,
                "warnings_blocked": False, "pr_ready": False, "gate": None,
                "error": f"DB error saving review record (quota consumed): {exc}",
            }

        # One invocation, no retries
        check_emergency_stop()
        check_stop_today()
        result = adapter.invoke(
            prompt=prompt,
            model=IMPL_PILOT_MODEL,
            max_turns=REVIEW_PILOT_MAX_TURNS,
            timeout=REVIEW_PILOT_TIMEOUT_SECONDS,
        )

        if not result.is_success:
            diag = f"Claude exit {result.returncode}: {result.error_msg[:500]}"
            try:
                review_store.complete_review(conn, review_id, "inconclusive", diagnostics=diag)
            except _sqlite3.OperationalError as exc:
                return {
                    "status": "persistence_failed",
                    "review_id": review_id,
                    "ai_result": "inconclusive",
                    "warnings_blocked": False,
                    "pr_ready": False,
                    "gate": None,
                    "error": (
                        f"DB error persisting invocation failure — quota consumed, "
                        f"inference already ran. Reconciliation: review_id={review_id} row "
                        f"exists but is incomplete; re-run review-pilot to consume another "
                        f"quota slot, or inspect the reviews table manually. Cause: {exc}"
                    ),
                }
            return {
                "status": "failed", "review_id": review_id, "ai_result": "inconclusive",
                "warnings_blocked": False, "pr_ready": False, "gate": None, "error": diag,
            }

        # Parse structured output
        try:
            review_output = parse_review_output(result.stdout)
        except ReviewParseError as e:
            diag = f"Parse error: {str(e)[:500]}"
            try:
                review_store.complete_review(conn, review_id, "inconclusive", diagnostics=diag)
            except _sqlite3.OperationalError as exc:
                return {
                    "status": "persistence_failed",
                    "review_id": review_id,
                    "ai_result": "inconclusive",
                    "warnings_blocked": False,
                    "pr_ready": False,
                    "gate": None,
                    "error": (
                        f"DB error persisting parse failure — quota consumed, "
                        f"inference already ran. Reconciliation: review_id={review_id} row "
                        f"exists but is incomplete; re-run review-pilot to consume another "
                        f"quota slot, or inspect the reviews table manually. Cause: {exc}"
                    ),
                }
            return {
                "status": "failed", "review_id": review_id, "ai_result": "inconclusive",
                "warnings_blocked": False, "pr_ready": False, "gate": None, "error": diag,
            }

        validated_findings = _findings_to_json(review_output.findings)
        try:
            review_store.complete_review(
                conn, review_id,
                result=review_output.result,
                findings=validated_findings,
                diagnostics=f"summary: {review_output.summary[:500]}",
                turns_used=REVIEW_PILOT_MAX_TURNS,
            )
        except _sqlite3.OperationalError as exc:
            return {
                "status": "persistence_failed",
                "review_id": review_id,
                "ai_result": review_output.result,
                "warnings_blocked": False,
                "pr_ready": False,
                "gate": None,
                "error": (
                    f"DB error persisting review result — quota consumed, inference already ran. "
                    f"Reconciliation: review_id={review_id} row exists but result not stored; "
                    f"re-run review-pilot to consume another quota slot, or update the reviews "
                    f"table manually with result='{review_output.result}'. Cause: {exc}"
                ),
            }

        # Warning gate: new compiler warnings block PR readiness independently of AI
        warnings = compiler_evidence.get("warnings", [])
        warnings_blocked = len(warnings) > 0

        if warnings_blocked:
            final_gate = "review_changes_required"
            pr_ready = False
        else:
            gate_map = {
                "passed": "review_passed",
                "changes_required": "review_changes_required",
                "inconclusive": "review_pending",
            }
            final_gate = gate_map.get(review_output.result, "review_pending")
            pr_ready = review_output.result == "passed"

        # Update PR review gate if a PR draft exists for this task
        draft = get_pr_draft(conn, task_id)
        if draft is not None:
            review_store.upsert_pr_review_gate(
                conn, draft["draft_id"], final_gate, review_id
            )

        # Advance task status
        task_mod.update_task_status(conn, task_id, "reviewed")

        log.log(
            "review_pilot_completed",
            task_id=task_id,
            patch_id=patch_id,
            review_id=review_id,
            ai_result=review_output.result,
            warnings_blocked=warnings_blocked,
            pr_ready=pr_ready,
            gate=final_gate,
        )

        return {
            "status": "reviewed",
            "review_id": review_id,
            "ai_result": review_output.result,
            "warnings_blocked": warnings_blocked,
            "pr_ready": pr_ready,
            "gate": final_gate,
            "findings": validated_findings,
            "summary": review_output.summary,
            "error": None,
        }
