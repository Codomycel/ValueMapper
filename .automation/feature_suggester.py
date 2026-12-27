"""Weekly feature suggestion session orchestrator."""
import os
import shutil
import sys
import uuid

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core import circuit_breaker as cb_mod
from core import state as state_mod
from core.claude_adapter import ClaudeNotInstalledError, SubprocessClaudeAdapter
from core.context_builder import build_context, render_context
from core.github_adapter import GhCliAdapter
from core.emergency import EmergencyStopError, check_emergency_stop, check_stop_today
from core.lock import ControllerLock
from core.logger import StructuredLogger
from core.quota import _now_ist, ist_date_str, ist_week_start_str
from core.suggestion_store import (
    fingerprint as make_fp,
    get_all_fingerprints,
    get_all_suggestion_titles,
    get_daily_suggestion_count,
    is_duplicate,
    save_suggestions,
)
from core.suggestion_validator import ValidationError, validate_response


def run_daily_suggestion(
    conn,
    cfg: dict,
    claude_adapter=None,
    github_adapter=None,
) -> dict:
    """
    Run one daily feature suggestion session.

    Returns a dict with 'status' and optional 'error', 'suggestions_saved',
    'suggestions_skipped', 'context_chars' keys.
    """
    fs_cfg = cfg.get("feature_suggester", {})
    cb_cfg = cfg["circuit_breaker"]
    dry_run = cfg.get("dry_run", True)
    log = StructuredLogger(cfg["log_dir"])
    date_str = ist_date_str()
    week_start = ist_week_start_str()

    if claude_adapter is None:
        claude_adapter = SubprocessClaudeAdapter()
    if github_adapter is None:
        github_adapter = GhCliAdapter()

    # 1. Circuit breaker
    try:
        cb_mod.check_open(conn)
    except cb_mod.CircuitBreakerOpen as e:
        log.log("feature_suggest_blocked", reason="circuit_breaker_open")
        return {"status": "blocked", "error": str(e)}

    # 2. Pause
    if state_mod.is_paused(conn):
        log.log("feature_suggest_blocked", reason="paused")
        return {"status": "blocked", "error": "Controller is paused"}

    # 3. Daily analysis quota (1 session per day).
    # Also count legacy weekly_analysis entries recorded on this date to prevent
    # duplicate sessions on the migration day (correction 10).
    max_sessions = fs_cfg.get("max_daily_sessions", 1)
    used_sessions = conn.execute(
        "SELECT COUNT(*) FROM quota_log "
        "WHERE date_ist=? AND counter_type IN ('daily_analysis', 'weekly_analysis')",
        (date_str,),
    ).fetchone()[0]
    if used_sessions >= max_sessions:
        log.log("feature_suggest_blocked", reason="daily_analysis_quota_exhausted")
        return {"status": "quota_exhausted", "error": "Daily analysis session already used today"}

    with ControllerLock(cfg["lock_path"]):
        check_stop_today()

        # Re-check under the lock: a run that waited must see the other run's reservation.
        used_sessions = conn.execute(
            "SELECT COUNT(*) FROM quota_log "
            "WHERE date_ist=? AND counter_type IN ('daily_analysis', 'weekly_analysis')",
            (date_str,),
        ).fetchone()[0]
        if used_sessions >= max_sessions:
            log.log("feature_suggest_blocked", reason="daily_analysis_quota_exhausted")
            return {"status": "quota_exhausted", "error": "Daily analysis session already used today"}

        # 4. Build context
        last_session = conn.execute(
            "SELECT scan_commit FROM suggestion_sessions "
            "WHERE status='succeeded' ORDER BY started_at DESC LIMIT 1"
        ).fetchone()
        last_commit = last_session["scan_commit"] if last_session else None
        ctx = build_context(cfg, last_scan_commit=last_commit)

        # 5. Skip if no meaningful repository changes
        if not ctx.is_meaningful:
            log.log("feature_suggest_skipped", reason="no_meaningful_changes",
                    context_chars=ctx.total_chars)
            return {"status": "skipped", "error": "No meaningful repository changes detected"}

        # 6. Load dedup data
        existing_fps = get_all_fingerprints(conn)
        existing_db_titles = get_all_suggestion_titles(conn)
        try:
            gh_issues = github_adapter.list_issues(
                fs_cfg.get("issue_label", "ai-suggested")
            )
            gh_titles = [i.title for i in gh_issues]
        except Exception as e:
            log.log("github_list_failed", error=str(type(e).__name__))
            gh_titles = []

        all_existing_titles = existing_db_titles + gh_titles

        # 7. Daily suggestion budget (max 1 per day)
        max_per_day = min(fs_cfg.get("max_suggestions_per_session", 1), 7)
        policies = cfg.get("policies", {})
        max_daily = policies.get("max_daily_feature_suggestions", 1)
        max_per_day = min(max_per_day, max_daily)
        daily_count = get_daily_suggestion_count(conn, date_str)
        remaining_budget = max_per_day - daily_count
        if remaining_budget <= 0:
            log.log("feature_suggest_blocked", reason="daily_suggestion_budget_exhausted")
            return {"status": "quota_exhausted",
                    "error": f"Daily suggestion budget ({max_per_day}) already reached"}

        # 8. Dry-run exits here — no quota reserved, no Claude call
        if dry_run:
            log.log("feature_suggest_dry_run", context_chars=ctx.total_chars,
                    is_meaningful=ctx.is_meaningful, remaining_budget=remaining_budget)
            return {"status": "dry_run", "context_chars": ctx.total_chars,
                    "remaining_budget": remaining_budget}

        # 9. Prerequisite: Claude CLI must be installed before consuming quota
        if isinstance(claude_adapter, SubprocessClaudeAdapter) and not shutil.which("claude"):
            log.log("feature_suggest_blocked", reason="claude_not_installed")
            return {
                "status": "prerequisite_error",
                "error": (
                    "Claude CLI ('claude') is not installed or not on PATH. "
                    "Install Claude Code CLI before running live feature analysis. "
                    "No quota slot was consumed."
                ),
            }

        # 10. Reserve daily_analysis quota slot (1 per day).
        # Historical weekly_analysis entries are preserved alongside new daily_analysis entries.
        now_str = _now_ist().isoformat()
        session_id = str(uuid.uuid4())
        conn.execute(
            "INSERT INTO quota_log "
            "(date_ist, week_start, counter_type, task_id, recorded_at) "
            "VALUES (?,?,?,?,?)",
            (date_str, week_start, "daily_analysis", session_id, now_str),
        )

        # 11. Create session record
        conn.execute(
            "INSERT INTO suggestion_sessions "
            "(session_id, week_start, status, scan_commit, started_at) "
            "VALUES (?,?,?,?,?)",
            (session_id, week_start, "running", ctx.head_commit, now_str),
        )
        conn.commit()
        log.log("feature_suggest_started", session_id=session_id,
                context_chars=ctx.total_chars)

        # 12. Render prompt
        prompt_text = _render_prompt(ctx, all_existing_titles, fs_cfg)

        # 13. Invoke Claude
        check_emergency_stop()  # re-check before every Claude invocation
        check_stop_today()
        result = claude_adapter.invoke(
            prompt=prompt_text,
            model=fs_cfg.get("model", "haiku"),
            max_turns=fs_cfg.get("max_turns", 6),
        )

        # 14. Rate limit
        if result.is_rate_limited(cb_cfg.get("rate_limit_error_patterns", [])):
            _close_session(conn, session_id, "rate_limited", outcome="rate_limited")
            cb_mod.record_outcome(
                conn, "rate_limited",
                cb_cfg["rate_limit_error_patterns"],
                cb_cfg["max_consecutive_failures"],
                result.error_msg or result.stdout[:200],
            )
            log.log("feature_suggest_rate_limited", session_id=session_id)
            return {"status": "rate_limited", "error": "Claude rate limit encountered"}

        # 15. Claude failure
        if not result.is_success:
            _close_session(conn, session_id, "failed", outcome="invocation_failed")
            log.log("feature_suggest_failed", session_id=session_id)
            return {"status": "failed",
                    "error": result.error_msg or "Claude invocation returned non-zero exit code"}

        # 16. Validate (capped at remaining daily budget, max 7)
        cap = min(remaining_budget, 7)
        response_chars = len(result.stdout or "")
        try:
            suggestions = validate_response(result.stdout, max_suggestions=cap)
        except ValidationError as e:
            _close_session(conn, session_id, "failed", outcome="validation_failed",
                           response_chars=response_chars)
            log.log("feature_suggest_validation_error", session_id=session_id,
                    error=str(e)[:200])
            return {"status": "failed", "error": f"Validation error: {e}"}

        parsed = len(suggestions)

        # 17. Dedup against fingerprints + all existing titles (DB + GitHub)
        new_suggestions = []
        skipped = 0
        seen_fps = set(existing_fps)
        seen_titles = list(all_existing_titles)
        for s in suggestions:
            fp = make_fp(s.title, s.problem)
            if is_duplicate(fp, s.title, seen_fps, seen_titles):
                skipped += 1
            else:
                new_suggestions.append(s)
                seen_fps.add(fp)
                seen_titles.append(s.title)

        # 18. Persist before any publication step
        saved = save_suggestions(conn, session_id, week_start, new_suggestions)

        # 18b. Record daily_feature quota slots for each saved suggestion.
        # This prevents a second session on the same day from exceeding the budget
        # even if the first session's suggestions are later discarded.
        for s in new_suggestions[:saved]:
            fp = make_fp(s.title, s.problem)
            conn.execute(
                "INSERT INTO quota_log "
                "(date_ist, week_start, counter_type, task_id, recorded_at) "
                "VALUES (?,?,?,?,?)",
                (date_str, week_start, "daily_feature", fp, _now_ist().isoformat()),
            )
        conn.commit()

        if saved:
            outcome = "persisted"
        elif parsed:
            outcome = "duplicate"
        else:
            outcome = "no_suggestion"

        _close_session(conn, session_id, "succeeded", suggestion_count=saved, outcome=outcome,
                       response_chars=response_chars, suggestions_parsed=parsed,
                       suggestions_skipped=skipped)

        log.log("feature_suggest_completed", session_id=session_id, outcome=outcome,
                response_chars=response_chars, suggestions_parsed=parsed,
                suggestions_saved=saved, suggestions_skipped=skipped)
        return {"status": "succeeded", "outcome": outcome, "response_chars": response_chars,
                "suggestions_parsed": parsed, "suggestions_saved": saved,
                "suggestions_skipped": skipped}


def _close_session(conn, session_id: str, status: str, suggestion_count: int = 0,
                   outcome: str | None = None, response_chars: int = 0,
                   suggestions_parsed: int = 0, suggestions_skipped: int = 0) -> None:
    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE suggestion_sessions "
        "SET status=?, completed_at=?, suggestion_count=?, outcome=?, response_chars=?, "
        "suggestions_parsed=?, suggestions_skipped=? WHERE session_id=?",
        (status, now, suggestion_count, outcome, response_chars,
         suggestions_parsed, suggestions_skipped, session_id),
    )
    conn.commit()


def _render_prompt(ctx, existing_titles: list, fs_cfg: dict) -> str:
    prompt_path = os.path.join(_HERE, "prompts", "feature_suggestion.md")
    try:
        with open(prompt_path, encoding="utf-8") as f:
            template = f.read()
    except FileNotFoundError:
        template = (
            "Return a JSON array of up to {max_suggestions} feature suggestions. "
            "Context:\n{context}\nExisting:\n{existing_titles}"
        )

    context_text = render_context(ctx)
    max_sugg = min(fs_cfg.get("max_suggestions_per_session", 1), 7)
    titles_text = "\n".join(f"- {t}" for t in existing_titles) or "(none)"

    # Simple placeholder substitution avoids escaping issues with str.format
    result = template
    result = result.replace("{context}", context_text)
    result = result.replace("{max_suggestions}", str(max_sugg))
    result = result.replace("{existing_titles}", titles_text)
    return result


# Backward-compatible alias — existing callers and tests use the old name.
run_weekly_suggestion = run_daily_suggestion
