"""Shared implementation runner for bug fixes (and future feature implementation).

Design principles (from Phase 6 corrections):
- Quota counts distinct tasks, not attempts; retries do not reserve extra slots.
- Quota + attempt creation are atomic (single conn.commit, no independent commits).
- All guards re-checked inside the global ControllerLock (correction 3).
- Worktree is created outside the primary repository (correction 4).
- Failed tasks can be retried once; worktree is reused when present (correction 1).
- Failed second attempt cannot fall through to PR draft creation (correction 10).
- Live execution requires isolation_verified=true; claude binary alone is not enough (correction 9).
- Subprocess environment is allowlisted, not credential-denylist (correction 8).
"""
import os
import shutil
import sys
import uuid

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from dataclasses import dataclass

from core import circuit_breaker as cb_mod
from core import scope_guard, state as state_mod, worktree_manager
from core.build_runner import MockBuildAdapter, SubprocessBuildAdapter
from core.emergency import EmergencyStopError, check_emergency_stop, check_stop_today
from core.bug_store import (
    get_last_attempt_diagnostics,
    save_attempt_diagnostics,
    save_pr_draft,
)
from core.claude_adapter import ClaudeNotInstalledError, MockClaudeAdapter, SubprocessClaudeAdapter
from core.lock import ControllerLock
from core.logger import StructuredLogger
from core.quota import _now_ist, check_quota, ist_date_str, ist_week_start_str
from core import task as task_mod


@dataclass
class ImplResult:
    status: str           # 'dry_run'|'blocked'|'quota_exhausted'|'rate_limited'|'failed'|'exhausted'|'succeeded'
    attempt_id: str | None = None
    worktree_path: str | None = None
    pr_draft_id: str | None = None
    error: str | None = None


def run_implementation(
    conn,
    cfg: dict,
    task_id: str,
    bug_context: dict,
    claude_adapter=None,
    build_adapter=None,
    dry_run: bool | None = None,
) -> ImplResult:
    """
    Run one implementation attempt for an approved task.

    bug_context keys: title, description, evidence (list), acceptance_criteria (str).
    """
    ir_cfg = cfg.get("impl_runner", {})
    cb_cfg = cfg.get("circuit_breaker", {})
    policies = cfg.get("policies", {})
    if dry_run is None:
        dry_run = cfg.get("dry_run", True)

    if claude_adapter is None:
        claude_adapter = SubprocessClaudeAdapter()
    if build_adapter is None:
        build_adapter = SubprocessBuildAdapter()

    log = StructuredLogger(cfg["log_dir"])
    max_attempts = ir_cfg.get("max_attempts_per_task", 2)
    model = ir_cfg.get("model", "claude-sonnet")
    max_turns = ir_cfg.get("max_turns", 12)

    # ── Pre-lock guards (fast-fail) ───────────────────────────────────────────
    task = task_mod.get_task(conn, task_id)
    if task["status"] not in ("approved", "failed"):
        return ImplResult(
            status="blocked",
            error=f"Task '{task_id}' is in status '{task['status']}', not eligible for execution",
        )

    try:
        cb_mod.check_open(conn)
    except cb_mod.CircuitBreakerOpen as e:
        return ImplResult(status="blocked", error=str(e))

    if state_mod.is_paused(conn):
        return ImplResult(status="blocked", error="Controller is paused")

    prior_attempts = task_mod.count_attempts(conn, task_id)
    if prior_attempts >= max_attempts:
        task_mod.update_task_status(conn, task_id, "exhausted")
        return ImplResult(
            status="exhausted",
            error=f"Task '{task_id}' has reached the maximum of {max_attempts} attempts",
        )

    # Emergency stop pre-lock guard
    check_emergency_stop()
    check_stop_today()

    # Dry-run exits before isolation check, quota, and DB writes
    if dry_run:
        log.log("impl_dry_run", task_id=task_id, model=model)
        return ImplResult(status="dry_run")

    # Live execution gate: isolation must be explicitly confirmed
    if not ir_cfg.get("isolation_verified", False):
        return ImplResult(
            status="blocked",
            error=(
                "Live implementation is disabled. "
                "Set impl_runner.isolation_verified=true in config only after "
                "configuring an appropriately isolated execution environment."
            ),
        )

    # Claude binary prerequisite check (before consuming quota)
    if isinstance(claude_adapter, SubprocessClaudeAdapter) and not shutil.which("claude"):
        raise ClaudeNotInstalledError(
            "Claude CLI ('claude') is not installed or not on PATH. "
            "No quota slot was consumed."
        )

    # ── Acquire global ControllerLock ─────────────────────────────────────────
    with ControllerLock(cfg["lock_path"]):
        check_stop_today()

        # Re-check all guards inside the lock (state may have changed)
        task = task_mod.get_task(conn, task_id)
        if task["status"] not in ("approved", "failed"):
            return ImplResult(
                status="blocked",
                error=f"Task status changed to '{task['status']}' before lock was acquired",
            )

        try:
            cb_mod.check_open(conn)
        except cb_mod.CircuitBreakerOpen as e:
            return ImplResult(status="blocked", error=str(e))

        if state_mod.is_paused(conn):
            return ImplResult(status="blocked", error="Controller is paused (re-checked inside lock)")

        # Emergency stop re-check inside lock
        check_emergency_stop()
        check_stop_today()

        prior_attempts = task_mod.count_attempts(conn, task_id)
        if prior_attempts >= max_attempts:
            task_mod.update_task_status(conn, task_id, "exhausted")
            return ImplResult(status="exhausted",
                              error=f"Attempt limit reached for '{task_id}'")

        is_retry = prior_attempts > 0
        attempt_num = prior_attempts + 1

        # Quota check (always, even for retries — but only reserve on first attempt)
        if not is_retry:
            try:
                check_quota(conn, task["task_type"], task["risk_level"], policies)
            except Exception as e:
                return ImplResult(status="quota_exhausted", error=str(e))
        # else: slot was already reserved on attempt 1; do not consume another slot

        # Pre-execution config validation
        config_errors = scope_guard.validate_config(cfg)
        if config_errors:
            return ImplResult(
                status="blocked",
                error="Invalid impl_runner config: " + "; ".join(config_errors),
            )

        # ── Atomic: create attempt record + reserve quota slot ────────────────
        attempt_id = str(uuid.uuid4())
        date_str = ist_date_str()
        week_str = ist_week_start_str()
        now_str = _now_ist().isoformat()

        conn.execute(
            "INSERT INTO attempts (attempt_id, task_id, attempt_num, is_retry, started_at) "
            "VALUES (?,?,?,?,?)",
            (attempt_id, task_id, attempt_num, 1 if is_retry else 0, now_str),
        )
        if not is_retry:
            conn.execute(
                "INSERT INTO quota_log "
                "(date_ist, week_start, counter_type, task_id, recorded_at) VALUES (?,?,?,?,?)",
                (date_str, week_str, "daily_impl", task_id, now_str),
            )
            # task_type stored for reference; daily_impl counter is shared across bug_fix and feature
        conn.commit()  # single commit — both rows or neither

        task_mod.update_task_status(conn, task_id, "running")
        log.log("impl_started", task_id=task_id, attempt_num=attempt_num, is_retry=is_retry)

        # ── Get or create worktree ────────────────────────────────────────────
        task_type = task["task_type"]
        branch_prefixes = ir_cfg.get("branch_prefixes", {})
        branch_prefix = branch_prefixes.get(task_type, ir_cfg.get("branch_prefix", "automation/fix-"))

        existing_wt = worktree_manager.get_existing_worktree(conn, task_id)
        if existing_wt and os.path.isdir(existing_wt["path"]):
            worktree_path = existing_wt["path"]
            base_commit = existing_wt["base_commit"]
        else:
            try:
                worktree_path, _wt_id = worktree_manager.create_worktree(conn, cfg, task_id, branch_prefix=branch_prefix)
                base_commit = conn.execute(
                    "SELECT base_commit FROM worktrees WHERE task_id=? ORDER BY created_at DESC LIMIT 1",
                    (task_id,),
                ).fetchone()["base_commit"]
            except Exception as e:
                _close_attempt(conn, attempt_id, "failure")
                task_mod.update_task_status(conn, task_id, "failed")
                return ImplResult(status="failed", attempt_id=attempt_id,
                                  error=f"Worktree creation failed: {e}")

        # ── Load previous diagnostics for retry context ───────────────────────
        prev_diag = get_last_attempt_diagnostics(conn, task_id) if is_retry else None

        # ── Render prompt ─────────────────────────────────────────────────────
        prompt = _render_prompt(bug_context, worktree_path, prev_diag, ir_cfg, task_type)

        # ── Invoke Claude ─────────────────────────────────────────────────────
        check_emergency_stop()  # re-check before every Claude invocation
        check_stop_today()
        impl_timeout = ir_cfg.get("timeout_seconds", 1200)
        result = claude_adapter.invoke(prompt, model, max_turns, timeout=impl_timeout)

        # Rate limited — no retry; open circuit breaker; preserve worktree
        if result.is_rate_limited(cb_cfg.get("rate_limit_error_patterns", [])):
            _close_attempt(conn, attempt_id, "rate_limited")
            cb_mod.record_outcome(
                conn, "rate_limited",
                cb_cfg.get("rate_limit_error_patterns", []),
                cb_cfg.get("max_consecutive_failures", 3),
                result.error_msg or result.stdout[:200],
            )
            task_mod.update_task_status(conn, task_id, "failed")
            log.log("impl_rate_limited", task_id=task_id, attempt_id=attempt_id)
            return ImplResult(status="rate_limited", attempt_id=attempt_id,
                              worktree_path=worktree_path,
                              error="Claude rate limit — worktree preserved for investigation")

        # Claude invocation failed — no retry here; caller may re-invoke
        if not result.is_success:
            _close_attempt(conn, attempt_id, "failure")
            new_status = _derive_status(attempt_num, max_attempts)
            task_mod.update_task_status(conn, task_id, new_status)
            log.log("impl_claude_failed", task_id=task_id, attempt_id=attempt_id,
                    exit_code=result.returncode)
            return ImplResult(status="failed", attempt_id=attempt_id,
                              worktree_path=worktree_path,
                              error=result.error_msg or "Claude returned non-zero exit code")

        # ── Post-execution scope validation ───────────────────────────────────
        try:
            changed_files = scope_guard.get_changed_files(worktree_path, base_commit)
        except Exception as e:
            _close_attempt(conn, attempt_id, "failure")
            task_mod.update_task_status(conn, task_id, _derive_status(attempt_num, max_attempts))
            return ImplResult(status="failed", attempt_id=attempt_id,
                              worktree_path=worktree_path,
                              error=f"Scope detection failed: {e}")

        scope_result = scope_guard.check_scope(
            changed_files,
            ir_cfg.get("allowed_impl_paths", []),
            ir_cfg.get("protected_paths", []),
            worktree_path,
        )

        if not scope_result.ok:
            save_attempt_diagnostics(
                conn, attempt_id,
                scope_issues=scope_result.violations + scope_result.protected_hits
                             + scope_result.path_traversal_hits,
            )
            _close_attempt(conn, attempt_id, "blocked")
            task_mod.update_task_status(conn, task_id, "blocked")
            log.log("impl_scope_violation", task_id=task_id, attempt_id=attempt_id,
                    violations=len(scope_result.violations),
                    protected=len(scope_result.protected_hits),
                    traversal=len(scope_result.path_traversal_hits),
                    empty=scope_result.empty_implementation)
            return ImplResult(status="blocked", attempt_id=attempt_id,
                              worktree_path=worktree_path,
                              error=_scope_error_msg(scope_result))

        # ── Build validation ──────────────────────────────────────────────────
        check_emergency_stop()  # re-check before build
        check_stop_today()
        build_res = build_adapter.build(worktree_path, "Release")
        if not build_res.succeeded:
            save_attempt_diagnostics(
                conn, attempt_id,
                build_stdout=build_res.stdout, build_stderr=build_res.stderr,
            )
            _close_attempt(conn, attempt_id, "failure")
            new_status = _derive_status(attempt_num, max_attempts)
            task_mod.update_task_status(conn, task_id, new_status)
            log.log("impl_build_failed", task_id=task_id, attempt_id=attempt_id)
            return ImplResult(status="failed", attempt_id=attempt_id,
                              worktree_path=worktree_path,
                              error="Release build failed — worktree preserved")

        # ── Test validation ───────────────────────────────────────────────────
        check_emergency_stop()  # re-check before tests
        check_stop_today()
        test_res = build_adapter.test(worktree_path, "Release")
        save_attempt_diagnostics(
            conn, attempt_id,
            build_stdout=build_res.stdout, build_stderr=build_res.stderr,
            test_stdout=test_res.stdout, test_stderr=test_res.stderr,
        )
        if not test_res.succeeded:
            _close_attempt(conn, attempt_id, "failure")
            new_status = _derive_status(attempt_num, max_attempts)
            task_mod.update_task_status(conn, task_id, new_status)
            log.log("impl_test_failed", task_id=task_id, attempt_id=attempt_id,
                    is_exhausted=(new_status == "exhausted"))
            return ImplResult(status="failed", attempt_id=attempt_id,
                              worktree_path=worktree_path,
                              error="Tests failed — worktree preserved")

        # ── All checks passed: persist PR draft then close success ────────────
        changed_paths = [cf.path for cf in changed_files]
        build_summary = f"Build: OK | Tests: {test_res.stdout[:200]}"
        pr_prefix = "feat" if task_type == "feature" else "fix"
        pr_title = f"{pr_prefix}: {bug_context.get('title', task_id)}"
        pr_body = _render_pr_body(bug_context, changed_paths, build_res, test_res, task_type)
        draft_id = save_pr_draft(
            conn, task_id, attempt_id, changed_paths, build_summary, pr_title, pr_body
        )

        _close_attempt(conn, attempt_id, "success")
        task_mod.update_task_status(conn, task_id, "succeeded")
        cb_mod.record_outcome(
            conn, "success",
            cb_cfg.get("rate_limit_error_patterns", []),
            cb_cfg.get("max_consecutive_failures", 3),
            "",
        )
        log.log("impl_succeeded", task_id=task_id, attempt_id=attempt_id,
                draft_id=draft_id, changed_files=len(changed_paths))
        return ImplResult(
            status="succeeded",
            attempt_id=attempt_id,
            worktree_path=worktree_path,
            pr_draft_id=draft_id,
        )


# ── Internal helpers ──────────────────────────────────────────────────────────

def _close_attempt(conn, attempt_id: str, outcome: str) -> None:
    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE attempts SET completed_at=?, outcome=? WHERE attempt_id=?",
        (now, outcome, attempt_id),
    )
    conn.commit()


def _derive_status(attempt_num: int, max_attempts: int) -> str:
    if attempt_num >= max_attempts:
        return "exhausted"
    return "failed"


def _scope_error_msg(r) -> str:
    parts = []
    if r.empty_implementation:
        parts.append("empty implementation (no files changed)")
    if r.path_traversal_hits:
        parts.append(f"path traversal: {r.path_traversal_hits}")
    if r.protected_hits:
        parts.append(f"protected files: {r.protected_hits}")
    if r.violations:
        parts.append(f"out-of-scope files: {r.violations}")
    return "; ".join(parts)


_PROMPT_TEMPLATES = {
    "bug_fix": "bug_fix.md",
    "feature": "feature_implementation.md",
}

_PROMPT_FALLBACKS = {
    "bug_fix": (
        "Fix the bug: {bug_title}\n"
        "Description: {bug_description}\n"
        "Evidence: {evidence}\n"
        "Criteria: {acceptance_criteria}\n"
        "Worktree: {worktree_path}\n"
        "Previous diagnostics: {diagnostics_history}"
    ),
    "feature": (
        "Implement the feature: {bug_title}\n"
        "Description: {bug_description}\n"
        "Acceptance criteria: {acceptance_criteria}\n"
        "Worktree: {worktree_path}\n"
        "Previous diagnostics: {diagnostics_history}"
    ),
}


def _render_prompt(bug_context: dict, worktree_path: str, prev_diag, ir_cfg: dict,
                   task_type: str = "bug_fix") -> str:
    template_file = _PROMPT_TEMPLATES.get(task_type, "bug_fix.md")
    prompt_path = os.path.join(os.path.dirname(_HERE), "prompts", template_file)
    try:
        with open(prompt_path, encoding="utf-8") as f:
            template = f.read()
    except FileNotFoundError:
        template = _PROMPT_FALLBACKS.get(task_type, _PROMPT_FALLBACKS["bug_fix"])

    history = ""
    if prev_diag:
        parts = []
        if prev_diag.get("build_stderr"):
            parts.append("Build errors:\n" + prev_diag["build_stderr"][:800])
        if prev_diag.get("test_stdout"):
            parts.append("Test output:\n" + prev_diag["test_stdout"][:800])
        if prev_diag.get("scope_issues"):
            parts.append("Scope violations: " + prev_diag["scope_issues"])
        history = "\n\n".join(parts) or "(none)"

    result = template
    result = result.replace("{bug_title}", bug_context.get("title", ""))
    result = result.replace("{feature_title}", bug_context.get("title", ""))
    result = result.replace("{bug_description}", bug_context.get("description", ""))
    result = result.replace("{feature_description}", bug_context.get("description", ""))
    result = result.replace("{evidence}", "\n".join(bug_context.get("evidence", [])))
    result = result.replace("{acceptance_criteria}", bug_context.get("acceptance_criteria", ""))
    result = result.replace("{affected_modules}", bug_context.get("affected_modules", ""))
    result = result.replace("{worktree_path}", worktree_path)
    result = result.replace("{diagnostics_history}", history)
    return result


def _render_pr_body(bug_context: dict, changed_paths: list, build_res, test_res,
                    task_type: str = "bug_fix") -> str:
    section_header = "## Feature implemented" if task_type == "feature" else "## Bug fixed"
    return (
        f"{section_header}\n\n"
        f"**Title**: {bug_context.get('title', '')}\n\n"
        f"**Description**: {bug_context.get('description', '')}\n\n"
        f"## Changes\n\n"
        + "\n".join(f"- {p}" for p in changed_paths)
        + f"\n\n## Validation\n\n"
        f"- Build: {'✓ succeeded' if build_res.succeeded else '✗ failed'}\n"
        f"- Tests: {'✓ passed' if test_res.succeeded else '✗ failed'}\n"
    )
