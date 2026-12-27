"""
Automation controller CLI for ValueMapper.

Usage:
  python controller.py suggest [--trigger manual|scheduled]
  python controller.py suggest --pilot-suggest-once   (one live Haiku call; global dry_run stays true)
  python controller.py show-patch <patch_id> [--no-diff]
  python controller.py review-pilot <task_id> --patch-id <patch_id> [--test-count N] [--warning W ...]
  python controller.py scan-bugs [--trigger manual|scheduled]
  python controller.py suggestions [--status STATUS] [--json]
  python controller.py bugs [--status STATUS] [--json]
  python controller.py approve-suggestion <fingerprint>
  python controller.py publish-suggestion <fingerprint> [--trigger manual|scheduled]
  python controller.py approve-feature <fingerprint>
  python controller.py approve-bug <bug_id>
  python controller.py submit <task_type> <title> [--risk high|low] [--approve]
  python controller.py approve <task_id>
  python controller.py run <task_id> [--dry-run] [--trigger manual|scheduled]
  python controller.py run-queue [--dry-run] [--trigger manual|scheduled]
  python controller.py review <task_id> [--trigger manual|scheduled]
  python controller.py drafts [--json]
  python controller.py publish-pr <draft_id> [--dry-run] [--trigger manual|scheduled]
  python controller.py status [--json]
  python controller.py history [--limit N] [--json]
  python controller.py pause
  python controller.py resume
  python controller.py reset-circuit-breaker

Dry-run is active when config.dry_run is true OR --dry-run flag is passed.
The --dry-run flag and AUTOMATION_DRY_RUN env var can enable dry-run, but
cannot disable it when config.dry_run is true.
"""
import argparse
import copy
import json
import os
import subprocess
import sys
import uuid

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core.db import (
    get_connection, init_schema, init_schema_v2, init_schema_v3,
    init_schema_v4, init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8,
    init_schema_v9, init_schema_v10, init_schema_v11, recover_incomplete_attempts,
)
from core.impl_pilot import run_impl_pilot
from core.review_pilot import run_review_pilot
from core.patch_validator import run_patch_validator
from core.issue_publisher import publish_suggestion_issue, publish_bug_issue
from core.task_admitter import admit_from_suggestions, admit_from_bugs
from core.ci_poller import get_ci_result, ci_result_summary
from core.pr_merger import merge_approved_pr, get_approval_status, check_ci_passing
from core import circuit_breaker as cb_mod
from core import state as state_mod
from core.lock import ControllerLock, LockAcquisitionError
from core.logger import StructuredLogger
from core.quota import _now_ist, check_quota, reserve_slot, get_quota_status, QuotaExceeded, ist_date_str
from core.task import (
    submit_task, get_task, approve_task, update_task_status,
    count_attempts, get_last_attempt, create_attempt, close_attempt,
    derive_task_status, list_tasks, DuplicateTask, TaskNotFound, TaskNotEligible,
)
from core import suggestion_store, bug_store as bug_store_mod, scope_guard
from core.bug_store import BugNotFound, BugNotApproved, approve_bug, list_bugs, get_pr_draft
from core.github_adapter import GhCliAdapter, MockGithubAdapter
from core.git_pr_adapter import MockGitPrAdapter
from core.claude_adapter import MockClaudeAdapter
from core import claude_adapter as claude_mod
from core import runtime_paths
from core.github_identity import apply_gh_env, verify_push_remote, verify_write_identity
from core.docs_impact import affected_docs
from core.subscription_quota import is_stopped_today
import feature_suggester as fs_mod
import bug_detector as bd_mod
import feature_publisher as fp_mod
import feature_fixer as ff_mod
import bug_fixer as bf_mod
import code_reviewer as cr_mod
import pr_publisher as prp_mod
import scheduler as sched_mod
import preflight as pf_mod
from core.emergency import (
    EMERGENCY_STOP_FILE as _EMERGENCY_STOP_FILE,
    EmergencyStopError,
    StopTodayError,
    check_stop_today,
    check_emergency_stop as _check_emergency_stop,
)

_DEFAULT_CONFIG = os.path.join(_HERE, "config.json")

# Commands that remain accessible during emergency stop
_EMERGENCY_EXEMPT_COMMANDS = frozenset({
    "status", "report", "history", "emergency-clear", "preflight",
    "suggestions", "bugs", "drafts", "schedule-list",
    "adaptive-status", "deferred-tasks", "docs-affected",
})


# Commands that call a model or write to GitHub; blocked while Stop Today is active
_STOP_TODAY_BLOCKED_COMMANDS = frozenset({
    "suggest", "publish-suggestion", "publish-issues", "run", "run-queue", "impl-pilot",
    "review", "review-pilot", "review-queue", "publish-pr", "auto-publish-ready",
    "push-candidate", "push-candidates", "merge-ready",
})


def load_config(path: str = _DEFAULT_CONFIG, trigger: str = "manual") -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    for key in ("db_path", "lock_path", "log_dir"):
        cfg[key] = runtime_paths.resolve_runtime_path(cfg[key])
    schedules = cfg.get("scheduling", {})
    if "schedules_dir" in schedules:
        schedules["schedules_dir"] = runtime_paths.resolve_runtime_path(schedules["schedules_dir"])
    # Pilot mode: cap daily_impl at 1 across every entry point.
    # Deactivate explicitly with: python controller.py pilot-mode off
    if cfg.get("pilot_mode", True):
        cfg["policies"]["max_daily_impl_tasks"] = 1
    # Testing allowance — date-gated; expires automatically when date_ist != today IST.
    # manual_only=true means scheduled runs are unaffected; only manual pilot invocations
    # get the extra quota. Bumps inference-session cap (max_daily_sessions) for analysis
    # sessions; max_suggestions_per_session stays at 1 (only 1 suggestion saved per session).
    ta = cfg.get("testing_allowance", {})
    allowance_applies = (
        ta
        and ta.get("date_ist") == ist_date_str()
        and (not ta.get("manual_only", False) or trigger == "manual")
    )
    if allowance_applies:
        p = cfg["policies"]
        p["max_daily_impl_tasks"] = p.get("max_daily_impl_tasks", 1) + ta.get("extra_daily_impl_tasks", 0)
        p["max_daily_ai_reviews"] = p.get("max_daily_ai_reviews", 1) + ta.get("extra_daily_ai_reviews", 0)
        # extra_daily_analysis_sessions bumps inference sessions only; saved-suggestion cap unchanged.
        fs = cfg.setdefault("feature_suggester", {})
        fs["max_daily_sessions"] = fs.get("max_daily_sessions", 1) + ta.get("extra_daily_analysis_sessions", 0)
    return cfg


def _resolve_policy(cfg: dict) -> dict:
    """Return the effective policies dict (pilot_mode already applied by load_config)."""
    return cfg["policies"]


def _db(cfg: dict) -> object:
    conn = get_connection(cfg["db_path"])
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v3(conn)
    init_schema_v4(conn)
    init_schema_v5(conn)
    init_schema_v6(conn)
    init_schema_v7(conn)
    init_schema_v8(conn)
    init_schema_v9(conn)
    init_schema_v10(conn)
    init_schema_v11(conn)
    recover_incomplete_attempts(conn)
    return conn


def _resolve_dry_run(cfg: dict, args) -> bool:
    """dry_run is True if config says so OR if CLI/env requests it.
    CLI cannot bypass a configured dry_run=True."""
    config_dry = cfg.get("dry_run", True)
    args_dry = getattr(args, "dry_run", False)
    env_dry = os.environ.get("AUTOMATION_DRY_RUN", "").lower() in ("1", "true", "yes")
    return config_dry or args_dry or env_dry


def _trigger_source(args) -> str:
    trigger_arg = getattr(args, "trigger", None)
    if trigger_arg == "scheduled":
        return "scheduled"
    if os.environ.get("AUTOMATION_TRIGGER", "").lower() == "scheduled":
        return "scheduled"
    return "manual"


def _scheduled_live_allowed(cfg: dict, capability: str) -> bool:
    """Return True when the per-capability scheduled live flag is explicitly enabled.

    Capabilities:
      "suggest" — Haiku text generation (feature suggestions). Text-only; no code applied.
      "impl"    — Sonnet patch generation (run_impl_pilot). Diff text stored pending human
                  approval; never applied automatically. Text-only output.
      "review"  — Sonnet code review (run_review_pilot). Review text stored; no code applied.

    isolation_verified is NOT checked here. That flag gates code-execution operations
    (validate-patch, auto-publish) where generated code runs in a worktree. Text-generation
    paths produce output that is stored and reviewed by a human before any code runs.

    All capability flags default to false in config.json and must be explicitly enabled.
    Manual-only testing allowances are never applied to scheduled runs (see load_config).
    """
    cap = {
        "suggest": cfg.get("feature_suggester", {}).get("scheduled_live_enabled", False),
        "impl": cfg.get("impl_runner", {}).get("scheduled_impl_enabled", False),
        "review": cfg.get("code_reviewer", {}).get("scheduled_review_enabled", False),
    }
    return bool(cap.get(capability, False))


def _make_review_adapter(cfg: dict):
    """Return a restricted PilotClaudeAdapter for scheduled code review (Sonnet model)."""
    exe = cfg.get("claude_exe", "claude")
    return claude_mod.PilotClaudeAdapter(exe, model="sonnet")


def _log_execution(
    conn,
    command: str,
    trigger_source: str,
    task_id: str | None = None,
    outcome: str | None = None,
    detail: str | None = None,
) -> None:
    log_id = str(uuid.uuid4())
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO execution_log "
        "(log_id, command, trigger_source, task_id, outcome, detail, recorded_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (log_id, command, trigger_source, task_id, outcome, detail, now),
    )
    conn.commit()


def _get_worktree_diff(conn, task_id: str):
    """Return (diff_text, base_commit) using the canonical full-worktree diff.

    Uses scope_guard.get_full_worktree_diff() to include staged, unstaged and
    untracked changes alongside committed changes — producing the same fingerprint
    as the code reviewer and pr_publisher (correction 2).
    """
    row = conn.execute(
        "SELECT path, base_commit FROM worktrees "
        "WHERE task_id=? AND removed_at IS NULL "
        "ORDER BY created_at DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    if row is None:
        return None, None
    worktree_path = row["path"]
    base_commit = row["base_commit"]
    if not os.path.isdir(worktree_path):
        return None, base_commit
    try:
        diff_text = scope_guard.get_full_worktree_diff(worktree_path, base_commit)
        return diff_text, base_commit
    except Exception:
        return None, base_commit


def _queue_approved_tasks(conn) -> list:
    """Return approved tasks ordered: bug_fix by severity first, then features."""
    rows = conn.execute(
        "SELECT t.task_id, t.task_type, t.risk_level, t.title, "
        "       b.severity AS bug_severity, b.bug_id "
        "FROM tasks t "
        "LEFT JOIN bugs b ON b.task_id = t.task_id "
        "WHERE t.status = 'approved' "
        "ORDER BY "
        "  CASE t.task_type WHEN 'bug_fix' THEN 0 ELSE 1 END, "
        "  CASE COALESCE(b.severity, 'low') "
        "    WHEN 'critical' THEN 0 WHEN 'high' THEN 1 "
        "    WHEN 'medium' THEN 2 ELSE 3 END, "
        "  t.created_at"
    ).fetchall()
    return [dict(r) for r in rows]


# ── Command handlers ──────────────────────────────────────────────────────────

def _pilot_config(cfg: dict) -> dict:
    """Copy of cfg with live suggestion overrides. The original cfg (global dry_run) is untouched."""
    pilot = copy.deepcopy(cfg)
    pilot["dry_run"] = False
    fs_cfg = pilot.setdefault("feature_suggester", {})
    fs_cfg["model"] = claude_mod.PILOT_MODEL
    fs_cfg["max_turns"] = claude_mod.PILOT_MAX_TURNS
    fs_cfg["max_context_chars"] = min(
        fs_cfg.get("max_context_chars", claude_mod.PILOT_MAX_CONTEXT_CHARS),
        claude_mod.PILOT_MAX_CONTEXT_CHARS,
    )
    return pilot


def _run_pilot_suggest(conn, cfg: dict, trigger: str) -> None:
    if os.environ.get("AUTOMATION_DRY_RUN", "").lower() in ("1", "true", "yes"):
        print("ERROR: AUTOMATION_DRY_RUN is set; refusing live pilot", file=sys.stderr)
        sys.exit(1)

    exe = claude_mod.resolve_claude_executable()
    if exe is None:
        print("ERROR: Claude CLI not found on PATH or at %USERPROFILE%\\.local\\bin\\claude.exe. "
              "No quota slot was consumed.", file=sys.stderr)
        sys.exit(1)
    try:
        claude_mod.verify_pilot_cli(exe)
        auth = claude_mod.verify_subscription_auth(exe)
    except claude_mod.PilotRestrictionError as e:
        print(f"ERROR: {e}. No quota slot was consumed.", file=sys.stderr)
        sys.exit(1)

    adapter = claude_mod.PilotClaudeAdapter(exe)
    result = fs_mod.run_daily_suggestion(
        conn, _pilot_config(cfg),
        claude_adapter=adapter,
        github_adapter=GhCliAdapter(),
    )
    _log_execution(conn, "suggest-pilot", trigger, outcome=result.get("status"),
                   detail=result.get("error"))

    report = {
        "status": result.get("status"),
        "model": claude_mod.PILOT_MODEL,
        "max_turns": claude_mod.PILOT_MAX_TURNS,
        "max_context_chars": claude_mod.PILOT_MAX_CONTEXT_CHARS,
        "ai_calls": adapter.calls,
        "auth": auth,
        "meta": adapter.last_meta,
        "suggestions_saved": result.get("suggestions_saved", 0),
        "error": result.get("error"),
        "remaining_daily_suggestion_sessions": max(
            0, cfg.get("feature_suggester", {}).get("max_daily_sessions", 1)
            - conn.execute(
                "SELECT COUNT(*) FROM quota_log WHERE date_ist=? "
                "AND counter_type IN ('daily_analysis','weekly_analysis')",
                (ist_date_str(),),
            ).fetchone()[0]
        ),
    }
    if result.get("status") == "succeeded" and report["suggestions_saved"]:
        row = conn.execute(
            "SELECT title, category, priority, complexity, problem, status "
            "FROM suggestions ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        report["suggestion"] = dict(row) if row else None
    print(json.dumps(report, indent=2, default=str))
    if result.get("status") not in ("succeeded", "skipped", "dry_run"):
        sys.exit(1)


def cmd_runtime_migrate(args, cfg):
    canonical_db = cfg["db_path"]
    rel_db = os.path.relpath(canonical_db, runtime_paths.REPO_ROOT)
    rel_logs = os.path.relpath(cfg["log_dir"], runtime_paths.REPO_ROOT)
    legacy_db = os.path.join(runtime_paths.AUTOMATION_DIR, rel_db)
    legacy_logs = os.path.join(runtime_paths.AUTOMATION_DIR, rel_logs)
    backup_dir = os.path.join(os.path.dirname(canonical_db), "backups")

    plan = runtime_paths.plan_legacy_migration(canonical_db, legacy_db)
    plan["legacy_logs"] = legacy_logs
    plan["canonical_logs"] = cfg["log_dir"]
    if not args.apply or plan["action"] != "migrate":
        print(json.dumps(plan, indent=2))
        if plan["action"] == "conflict":
            print("ERROR: both databases hold state; nothing changed. Merge manually.", file=sys.stderr)
            sys.exit(1)
        if args.apply and plan["action"] != "migrate":
            print("Nothing to migrate.")
        return
    try:
        outcome = runtime_paths.apply_legacy_migration(
            plan, legacy_logs, cfg["log_dir"], backup_dir,
        )
    except runtime_paths.MigrationConflict as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    print(json.dumps({"plan": plan, "result": outcome}, indent=2))


def cmd_suggest(args, cfg):
    _check_emergency_stop()
    conn = _db(cfg)
    trigger = _trigger_source(args)
    # Live Haiku path: --pilot-suggest-once (manual supervised) OR
    # scheduled when isolation_verified=true AND feature_suggester.scheduled_live_enabled=true.
    if getattr(args, "pilot_suggest_once", False) or \
            (trigger == "scheduled" and _scheduled_live_allowed(cfg, "suggest")):
        _run_pilot_suggest(conn, cfg, trigger)
        return
    # Mock path: isolation_verified=false or scheduled_live_enabled=false.
    # Scheduled suggestions stay deterministic (quota-check only) until explicitly enabled.
    result = fs_mod.run_daily_suggestion(
        conn, cfg,
        claude_adapter=MockClaudeAdapter(),
        github_adapter=MockGithubAdapter(),
    )
    _log_execution(conn, "suggest", trigger, outcome=result.get("status"),
                   detail=result.get("error"))
    if result.get("status") == "blocked":
        print(f"ERROR: {result.get('error')}", file=sys.stderr)
        sys.exit(1)
    elif result.get("status") == "quota_exhausted":
        print(f"ERROR: {result.get('error')}", file=sys.stderr)
        sys.exit(1)
    else:
        saved = result.get("suggestions_saved", 0)
        print(f"Suggest: {result.get('status')} — {saved} suggestion(s) saved")


def cmd_scan_bugs(args, cfg):
    """Run deterministic bug scan. No Claude adapter is used — scanning is static analysis only."""
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    result = bd_mod.run_bug_scan(
        conn, cfg,
        github_adapter=MockGithubAdapter(),
        dry_run=dry_run,
    )
    _log_execution(conn, "scan-bugs", trigger, outcome=result.get("status"),
                   detail=result.get("error"))
    if result.get("status") == "blocked":
        print(f"ERROR: {result.get('error')}", file=sys.stderr)
        sys.exit(1)
    new_bugs = result.get("new_bugs", 0)
    skipped = result.get("skipped_duplicates", 0)
    prefix = "[DRY RUN] " if dry_run else ""
    print(f"{prefix}Scan: {result.get('status')} — {new_bugs} new bug(s), {skipped} duplicate(s) skipped")


def cmd_suggestions(args, cfg):
    conn = _db(cfg)
    status_filter = getattr(args, "status", None)
    if status_filter:
        rows = conn.execute(
            "SELECT fingerprint, title, category, priority, status, created_at "
            "FROM suggestions WHERE status=? ORDER BY created_at DESC",
            (status_filter,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT fingerprint, title, category, priority, status, created_at "
            "FROM suggestions ORDER BY created_at DESC"
        ).fetchall()
    items = [dict(r) for r in rows]
    if getattr(args, "json_out", False):
        print(json.dumps(items, indent=2))
        return
    if not items:
        print("No suggestions found.")
        return
    print(f"Suggestions ({len(items)}):")
    for s in items:
        print(f"  {s['fingerprint']}  [{s['status']:20}] [{s['priority']:6}] {s['title']}")


def cmd_bugs(args, cfg):
    conn = _db(cfg)
    status_filter = getattr(args, "status", None)
    bugs = list_bugs(conn, status=status_filter)
    if getattr(args, "json_out", False):
        print(json.dumps(bugs, indent=2))
        return
    if not bugs:
        print("No bugs found.")
        return
    print(f"Bugs ({len(bugs)}):")
    for b in bugs:
        print(f"  {b['bug_id']}  [{b['status']:20}] [{b['severity']:8}] {b['title']}")


def cmd_approve_suggestion(args, cfg):
    conn = _db(cfg)
    trigger = _trigger_source(args)
    try:
        suggestion_store.approve_suggestion(conn, args.fingerprint)
        _log_execution(conn, "approve-suggestion", trigger, outcome="approved",
                       detail=args.fingerprint)
        print(f"Suggestion {args.fingerprint} approved")
    except ValueError as e:
        _log_execution(conn, "approve-suggestion", trigger, outcome="error", detail=str(e))
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_publish_suggestion(args, cfg):
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    result = fp_mod.publish_suggestion(
        conn, cfg, args.fingerprint,
        github_adapter=MockGithubAdapter(),
        dry_run=dry_run,
    )
    _log_execution(conn, "publish-suggestion", trigger, outcome=result.get("status"),
                   detail=result.get("error"))
    status = result.get("status")
    if status in ("blocked", "error"):
        print(f"ERROR: {result.get('error')}", file=sys.stderr)
        sys.exit(1)
    prefix = "[DRY RUN] " if dry_run else ""
    print(f"{prefix}Publish: {status}")


def cmd_approve_feature(args, cfg):
    """Approve a feature suggestion for implementation (published → implementation_approved)."""
    conn = _db(cfg)
    trigger = _trigger_source(args)
    try:
        suggestion_store.approve_for_implementation(conn, args.fingerprint)
        _log_execution(conn, "approve-feature", trigger, outcome="implementation_approved",
                       detail=args.fingerprint)
        print(f"Suggestion {args.fingerprint} approved for implementation")
    except ValueError as e:
        _log_execution(conn, "approve-feature", trigger, outcome="error", detail=str(e))
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_approve_bug(args, cfg):
    """Approve a detected bug for implementation (pending_approval → approved)."""
    conn = _db(cfg)
    trigger = _trigger_source(args)
    try:
        approve_bug(conn, args.bug_id)
        _log_execution(conn, "approve-bug", trigger, outcome="approved",
                       detail=args.bug_id)
        print(f"Bug {args.bug_id} approved")
    except (BugNotFound, BugNotApproved) as e:
        _log_execution(conn, "approve-bug", trigger, outcome="error", detail=str(e))
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_submit(args, cfg):
    conn = _db(cfg)
    try:
        task_id = submit_task(
            conn,
            task_type=args.task_type,
            title=args.title,
            risk_level=args.risk,
            approve=args.approve,
        )
        status = "approved" if args.approve else "pending"
        print(f"Submitted task {task_id} [{status}]")
    except DuplicateTask as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_approve(args, cfg):
    conn = _db(cfg)
    try:
        approve_task(conn, args.task_id)
        print(f"Task {args.task_id} approved")
    except (TaskNotFound, TaskNotEligible) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_run(args, cfg):
    """Run a single approved task via its orchestrator."""
    _check_emergency_stop()
    log = StructuredLogger(cfg["log_dir"])
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    conn = _db(cfg)

    try:
        task = get_task(conn, args.task_id)
    except TaskNotFound as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    task_type = task["task_type"]
    task_id = args.task_id

    if task_type == "bug_fix":
        bug_row = conn.execute(
            "SELECT bug_id FROM bugs WHERE task_id=?", (task_id,)
        ).fetchone()
        if bug_row:
            result = bf_mod.run_bug_fix(
                conn, cfg, bug_row["bug_id"],
                claude_adapter=MockClaudeAdapter(),
                dry_run=dry_run,
            )
        else:
            bug_context = {"title": task["title"], "description": task["title"],
                           "evidence": [], "acceptance_criteria": ""}
            from core.impl_runner import run_implementation
            ir = run_implementation(conn, cfg, task_id, bug_context,
                                    claude_adapter=MockClaudeAdapter(), dry_run=dry_run)
            result = {"status": ir.status, "error": ir.error}

    elif task_type == "feature":
        fp_row = conn.execute(
            "SELECT fingerprint FROM suggestion_tasks WHERE task_id=?", (task_id,)
        ).fetchone()
        if fp_row:
            result = ff_mod.run_feature_fix(
                conn, cfg, fp_row["fingerprint"],
                claude_adapter=MockClaudeAdapter(),
                dry_run=dry_run,
            )
        else:
            bug_context = {"title": task["title"], "description": task["title"],
                           "evidence": [], "acceptance_criteria": ""}
            from core.impl_runner import run_implementation
            ir = run_implementation(conn, cfg, task_id, bug_context,
                                    claude_adapter=MockClaudeAdapter(), dry_run=dry_run)
            result = {"status": ir.status, "error": ir.error}
    else:
        result = {"status": "blocked", "error": f"Unsupported task_type '{task_type}' for run"}

    _log_execution(conn, "run", trigger, task_id=task_id,
                   outcome=result.get("status"), detail=result.get("error"))

    status = result.get("status")
    if status in ("blocked", "quota_exhausted"):
        print(f"ERROR: {result.get('error')}", file=sys.stderr)
        sys.exit(1)
    prefix = "[DRY RUN] " if status == "dry_run" else ""
    print(f"{prefix}Task {task_id}: {status}")
    if result.get("error"):
        print(f"  Detail: {result['error']}")


def cmd_run_queue(args, cfg):
    """Execute all approved tasks sequentially: bugs by severity first, then features.

    When isolation_verified=true and impl_runner.scheduled_impl_enabled=true, each task
    is processed via run_impl_pilot (restricted Sonnet, patch saved for human review).
    Otherwise (default) tasks run with MockClaudeAdapter — quota and locking still apply.
    Generated patches always remain pending human approval (patch_proposed status).
    Unattended code application is disabled: auto_publish_enabled=false.
    """
    _check_emergency_stop()
    log = StructuredLogger(cfg["log_dir"])
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    conn = _db(cfg)
    use_pilot = _scheduled_live_allowed(cfg, "impl") and not dry_run

    tasks = _queue_approved_tasks(conn)
    if not tasks:
        print("Queue is empty — no approved tasks.")
        return

    attempted = 0
    skipped = 0
    for t in tasks:
        check_stop_today()
        task_id = t["task_id"]
        task_type = t["task_type"]

        if use_pilot:
            # Restricted Sonnet generates patch; task transitions to patch_proposed.
            # Human must review and run validate-patch before it can be published.
            # Pass previous review findings when retrying so the prompt includes them.
            previous_review = None
            rev_row = conn.execute(
                "SELECT result, findings, diagnostics FROM reviews "
                "WHERE task_id=? AND invalidated_at IS NULL AND completed_at IS NOT NULL "
                "ORDER BY created_at DESC LIMIT 1",
                (task_id,),
            ).fetchone()
            if rev_row:
                findings = json.loads(rev_row["findings"] or "[]")
                diag = rev_row["diagnostics"] or ""
                summary_text = diag[len("summary: "):] if diag.startswith("summary: ") else diag
                previous_review = {
                    "result": rev_row["result"],
                    "summary": summary_text,
                    "findings": findings,
                    "new_warnings": [],
                }
            result = run_impl_pilot(conn, cfg, task_id, previous_review=previous_review)
        elif task_type == "bug_fix":
            if t.get("bug_id"):
                result = bf_mod.run_bug_fix(
                    conn, cfg, t["bug_id"],
                    claude_adapter=MockClaudeAdapter(),
                    dry_run=dry_run,
                )
            else:
                bug_context = {"title": t["title"], "description": t["title"],
                               "evidence": [], "acceptance_criteria": ""}
                from core.impl_runner import run_implementation
                ir = run_implementation(conn, cfg, task_id, bug_context,
                                        claude_adapter=MockClaudeAdapter(), dry_run=dry_run)
                result = {"status": ir.status, "error": ir.error}
        elif task_type == "feature":
            fp_row = conn.execute(
                "SELECT fingerprint FROM suggestion_tasks WHERE task_id=?", (task_id,)
            ).fetchone()
            if fp_row:
                result = ff_mod.run_feature_fix(
                    conn, cfg, fp_row["fingerprint"],
                    claude_adapter=MockClaudeAdapter(),
                    dry_run=dry_run,
                )
            else:
                bug_context = {"title": t["title"], "description": t["title"],
                               "evidence": [], "acceptance_criteria": ""}
                from core.impl_runner import run_implementation
                ir = run_implementation(conn, cfg, task_id, bug_context,
                                        claude_adapter=MockClaudeAdapter(), dry_run=dry_run)
                result = {"status": ir.status, "error": ir.error}
        else:
            result = {"status": "skipped", "error": f"Unsupported task_type '{task_type}'"}

        status = result.get("status", "unknown")
        _log_execution(conn, "run-queue", trigger, task_id=task_id,
                       outcome=status, detail=result.get("error"))

        if status in ("quota_exhausted", "rate_limited"):
            skipped += 1
            print(f"  SKIP {task_id} ({task_type}): {status} — stopping queue")
            break
        elif status in ("stale", "no_change_needed"):
            skipped += 1
            print(f"  PARKED {task_id} ({task_type}): {result.get('error')}")
        elif status == "blocked":
            skipped += 1
            print(f"  SKIP {task_id} ({task_type}): blocked — {result.get('error')}")
        elif status == "patch_generated":
            attempted += 1
            patch_id = result.get("patch_id", "")
            print(f"  {task_id} ({task_type}): patch_generated — awaiting human review")
            print(f"    python controller.py show-patch {patch_id}")
        else:
            attempted += 1
            prefix = "[DRY RUN] " if status == "dry_run" else ""
            print(f"  {prefix}{task_id} ({task_type}): {status}")

    print(f"\nQueue done: {attempted} attempted, {skipped} skipped.")


def cmd_review(args, cfg):
    """Run code review for a task's PR diff."""
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    task_id = args.task_id

    try:
        task = get_task(conn, task_id)
    except TaskNotFound as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    pr_draft = get_pr_draft(conn, task_id)
    if pr_draft is None and not dry_run:
        print(f"ERROR: No PR draft found for task {task_id}. Run the task first.", file=sys.stderr)
        sys.exit(1)

    diff_text, base_commit = _get_worktree_diff(conn, task_id)

    if not dry_run and not diff_text:
        print(f"ERROR: Could not obtain diff for task {task_id}. "
              "Worktree may be missing.", file=sys.stderr)
        sys.exit(1)

    # For dry_run with no real worktree, provide a minimal sentinel diff
    if dry_run and not diff_text:
        diff_text = "--- a/placeholder\n+++ b/placeholder\n@@ -0,0 +1 @@\n+dry-run\n"
        base_commit = base_commit or "HEAD~1"

    result = cr_mod.run_code_review(
        conn, cfg,
        diff_text=diff_text,
        task_id=task_id,
        base_commit=base_commit,
        claude_adapter=MockClaudeAdapter(),
        dry_run=dry_run,
    )

    _log_execution(conn, "review", trigger, task_id=task_id,
                   outcome=result.get("status"), detail=result.get("error"))

    status = result.get("status")
    if status in ("blocked",):
        print(f"ERROR: {result.get('error')}", file=sys.stderr)
        sys.exit(1)
    prefix = "[DRY RUN] " if status == "dry_run" else ""
    print(f"{prefix}Review: {status}")
    if result.get("risk_level"):
        print(f"  Risk:   {result['risk_level']}")
    if result.get("error"):
        print(f"  Detail: {result['error']}")


def cmd_publish_issues(args, cfg):
    """Publish validated suggestions and verified bugs as GitHub issues.

    Gated by github_publisher.publish_suggestions_enabled and
    github_publisher.publish_bugs_enabled in config.json (both default false).
    GitHub credentials remain in the calling process environment — never passed
    to Claude execution.
    """
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    pub_cfg = cfg.get("github_publisher", {})

    sugg_enabled = pub_cfg.get("publish_suggestions_enabled", False)
    bugs_enabled = pub_cfg.get("publish_bugs_enabled", False)

    if not sugg_enabled and not bugs_enabled:
        print("Issue publishing disabled. Set in config.json under github_publisher.")
        _log_execution(conn, "publish-issues", trigger, outcome="disabled")
        return

    # GhCliAdapter calls gh CLI directly; credentials stay in this process's env.
    github_adapter = MockGithubAdapter() if dry_run else GhCliAdapter()

    published = 0
    skipped = 0
    failed = 0

    if sugg_enabled:
        rows = conn.execute(
            "SELECT fingerprint FROM suggestions "
            "WHERE status IN ('approved', 'pending_approval') ORDER BY created_at LIMIT 50"
        ).fetchall()
        for row in rows:
            fp = row["fingerprint"]
            result = publish_suggestion_issue(conn, cfg, fp, github_adapter, dry_run=dry_run)
            status = result.get("status")
            if status in ("published", "dry_run"):
                published += 1
                prefix = "[DRY RUN] " if status == "dry_run" else ""
                print(f"  {prefix}suggestion {fp[:8]}…: {status}")
            elif status == "already_published":
                skipped += 1
            elif status == "duplicate":
                skipped += 1
                print(f"  suggestion {fp[:8]}…: duplicate (issue #{result.get('issue_number')})")
            elif status == "failed":
                failed += 1
                print(f"  suggestion {fp[:8]}…: FAILED — {result.get('error')}", file=sys.stderr)

    if bugs_enabled:
        rows = conn.execute(
            "SELECT bug_id FROM bugs "
            "WHERE status IN ('pending_approval', 'approved') ORDER BY created_at LIMIT 50"
        ).fetchall()
        for row in rows:
            bug_id = row["bug_id"]
            result = publish_bug_issue(conn, cfg, bug_id, github_adapter, dry_run=dry_run)
            status = result.get("status")
            if status in ("published", "dry_run"):
                published += 1
                prefix = "[DRY RUN] " if status == "dry_run" else ""
                print(f"  {prefix}bug {bug_id[:8]}…: {status}")
            elif status == "already_published":
                skipped += 1
            elif status == "duplicate":
                skipped += 1
                print(f"  bug {bug_id[:8]}…: duplicate (issue #{result.get('issue_number')})")
            elif status == "failed":
                failed += 1
                print(f"  bug {bug_id[:8]}…: FAILED — {result.get('error')}", file=sys.stderr)

    _log_execution(conn, "publish-issues", trigger,
                   outcome="ok" if not failed else "partial",
                   detail=f"published={published} skipped={skipped} failed={failed}")
    print(f"\nPublish done: {published} published, {skipped} skipped, {failed} failed.")


def cmd_admit_tasks(args, cfg):
    """Admit eligible published issues as auto-approved implementation tasks.

    Gated by task_admitter.auto_admit_enabled in config.json (default false).
    Decisions are logged in task_admission_records for audit.
    Does not consume impl quota — the queue run does.
    """
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    admitter_cfg = cfg.get("task_admitter", {})

    if not admitter_cfg.get("auto_admit_enabled", False):
        print("Auto task admission disabled. Set task_admitter.auto_admit_enabled=true in config.json.")
        _log_execution(conn, "admit-tasks", trigger, outcome="disabled")
        return

    sugg_result = admit_from_suggestions(conn, cfg, dry_run=dry_run)
    bug_result = admit_from_bugs(conn, cfg, dry_run=dry_run)

    all_admitted = sugg_result["admitted"] + bug_result["admitted"]
    all_rejected = sugg_result["rejected"] + bug_result["rejected"]
    all_would_admit = sugg_result["dry_run_would_admit"] + bug_result["dry_run_would_admit"]

    _log_execution(conn, "admit-tasks", trigger,
                   outcome="ok",
                   detail=f"admitted={len(all_admitted)} rejected={len(all_rejected)}")

    if dry_run:
        print(f"[DRY RUN] Would admit {len(all_would_admit)} tasks:")
        for item in all_would_admit:
            print(f"  {item['source_id'][:8]}… — {item['title'][:60]} (risk={item['risk']})")
    else:
        for task_id in all_admitted:
            print(f"  admitted: {task_id}")
    for item in all_rejected:
        print(f"  rejected: {item['source_id'][:8]}… — {item['reason']}")
    print(f"\nAdmit done: {len(all_admitted)} admitted, {len(all_rejected)} rejected.")


def cmd_push_candidate(args, cfg):
    """Push a scope-validated patch to a candidate branch for CI validation.

    Gated by impl_runner.push_candidates_enabled (default: false).
    Branch name: automation/candidate/{task_id}.
    Requires a proposed_patches row with scope_ok=1.
    Never pushes to main or master. Records in candidate_branches table.
    Generated code is validated by GitHub Actions CI in an isolated environment —
    not executed on the credential-bearing Windows controller machine.
    """
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    impl_cfg = cfg.get("impl_runner", {})

    if not impl_cfg.get("push_candidates_enabled", False):
        print("push_candidates_enabled=false. Set impl_runner.push_candidates_enabled=true to enable.")
        _log_execution(conn, "push-candidate", trigger, outcome="disabled")
        return

    patch_id = args.patch_id
    patch = conn.execute(
        "SELECT * FROM proposed_patches WHERE patch_id=?", (patch_id,)
    ).fetchone()
    if not patch:
        print(f"ERROR: Patch '{patch_id}' not found.", file=sys.stderr)
        sys.exit(1)
    if not patch["scope_ok"]:
        print(f"ERROR: Patch '{patch_id}' failed scope validation (scope_ok=0). Cannot push.",
              file=sys.stderr)
        sys.exit(1)

    task_id = patch["task_id"]
    branch_name = f"automation/candidate/{task_id}"
    branch_id = str(uuid.uuid4())
    now = _now_ist().isoformat()

    if dry_run:
        print(f"[DRY RUN] Would push branch '{branch_name}' for task {task_id}")
        _log_execution(conn, "push-candidate", trigger, task_id=task_id, outcome="dry_run")
        return

    result = _apply_and_push_candidate(
        patch["diff_text"], branch_name, _get_worktree_base(impl_cfg), patch_id, task_id,
    )
    if result["status"] != "pushed":
        _record_push_failure(conn, "push-candidate", trigger, task_id, result)
        print(f"ERROR: Push failed: {result.get('error')}", file=sys.stderr)
        sys.exit(1)

    conn.execute(
        "INSERT INTO candidate_branches "
        "(branch_id, task_id, patch_id, branch_name, commit_sha, pushed_at, ci_status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (branch_id, task_id, patch_id, branch_name, result.get("commit_sha"), now, "pending", now),
    )
    conn.commit()
    _log_execution(conn, "push-candidate", trigger, task_id=task_id, outcome="pushed")
    print(f"Pushed '{branch_name}'. CI will validate at GitHub Actions.")
    print(f"Monitor: python controller.py poll-ci --task-id {task_id}")


def _record_push_failure(conn, command: str, trigger: str, task_id: str, result: dict) -> None:
    """A patch that no longer applies is parked; other failures stay retryable."""
    if result["status"] == "stale_patch":
        update_task_status(conn, task_id, "blocked")
    _log_execution(conn, command, trigger, task_id=task_id,
                   outcome=result["status"], detail=result.get("error"))


def cmd_push_pending_candidates(args, cfg):
    """Apply and push all scope-validated patches to candidate branches for CI.

    Scheduled companion to run-queue. Finds every proposed_patches row with
    scope_ok=1 that has no entry in candidate_branches, applies the diff to
    a git worktree (file manipulation only — no local build or test execution),
    commits, and pushes to GitHub where CI handles build, test, and warning
    comparison in an isolated environment.

    Gated by impl_runner.push_candidates_enabled (default: false).
    Does not require isolation_verified=true — no generated code is executed
    locally; execution happens on GitHub's runners.
    """
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    impl_cfg = cfg.get("impl_runner", {})

    if not impl_cfg.get("push_candidates_enabled", False):
        print("push_candidates_enabled=false. Set impl_runner.push_candidates_enabled=true to enable.")
        _log_execution(conn, "push-candidates", trigger, outcome="disabled")
        return

    # Find all scope-ok patches without a candidate branch entry
    pending = conn.execute("""
        SELECT p.patch_id, p.task_id, p.diff_text, p.risk_level
        FROM proposed_patches p
        LEFT JOIN candidate_branches c ON c.task_id = p.task_id
        WHERE p.scope_ok = 1 AND c.task_id IS NULL
          AND p.task_id NOT IN (SELECT task_id FROM tasks WHERE status = 'blocked')
        ORDER BY p.created_at
    """).fetchall()

    if not pending:
        print("No pending candidates to push.")
        _log_execution(conn, "push-candidates", trigger, outcome="empty")
        return

    pushed = 0
    skipped = 0
    worktree_base = _get_worktree_base(impl_cfg)

    with ControllerLock(cfg["lock_path"]):
        check_stop_today()
        for row in pending:
            check_stop_today()
            patch_id = row["patch_id"]
            task_id = row["task_id"]
            diff_text = row["diff_text"]
            branch_name = f"automation/candidate/{task_id}"
            branch_id = str(uuid.uuid4())
            now = _now_ist().isoformat()

            if dry_run:
                print(f"  [DRY RUN] Would apply and push '{branch_name}'")
                skipped += 1
                continue

            result = _apply_and_push_candidate(
                diff_text, branch_name, worktree_base, patch_id, task_id,
            )
            if result["status"] == "pushed":
                conn.execute(
                    "INSERT INTO candidate_branches "
                    "(branch_id, task_id, patch_id, branch_name, commit_sha, "
                    "pushed_at, ci_status, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (branch_id, task_id, patch_id, branch_name,
                     result.get("commit_sha"), now, "pending", now),
                )
                conn.commit()
                _log_execution(conn, "push-candidates", trigger, task_id=task_id,
                               outcome="pushed")
                print(f"  {task_id}: pushed '{branch_name}' (CI pending)")
                pushed += 1
            else:
                _record_push_failure(conn, "push-candidates", trigger, task_id, result)
                print(f"  {task_id}: FAILED — {result.get('error')}", file=sys.stderr)
                skipped += 1

    if dry_run:
        print(f"\nDry run: would push {len(pending)} candidates.")
    else:
        print(f"\nPush-candidates done: {pushed} pushed, {skipped} skipped.")


def _get_worktree_base(impl_cfg: dict) -> str:
    from core.runtime_paths import REPO_ROOT
    return os.path.abspath(os.path.join(
        os.path.dirname(REPO_ROOT),
        impl_cfg.get("worktree_base", "ValueMapper-Automation-Worktrees"),
    ))


def _apply_and_push_candidate(
    diff_text: str,
    branch_name: str,
    worktree_base: str,
    patch_id: str,
    task_id: str,
) -> dict:
    """Apply diff on current origin/main in a temp worktree, commit, push, clean up.

    Returns {status, commit_sha, error}; status 'stale_patch' means the diff no
    longer applies and retrying cannot help.
    """
    from core.runtime_paths import REPO_ROOT

    worktree_dir = os.path.join(worktree_base, f"cand-{patch_id[:8]}")
    created = False
    try:
        verify_write_identity()
        verify_push_remote(REPO_ROOT)
        os.makedirs(worktree_base, exist_ok=True)

        rc, _, err = _git(["fetch", "origin", "main"], cwd=REPO_ROOT)
        if rc != 0:
            return {"status": "failed", "error": f"git fetch: {err.strip()}"}

        # Base on origin/main, never on whatever the local checkout happens to be.
        rc, _, err = _git(["worktree", "add", "-b", branch_name, worktree_dir, "origin/main"],
                          cwd=REPO_ROOT)
        if rc != 0:
            return {"status": "failed", "error": f"worktree add: {err.strip()}"}
        created = True

        # Write diff to a temp file and apply it (file manipulation only — no build/test)
        # Use newline='\n' to force LF line endings; git apply requires LF-only patches.
        diff_path = os.path.join(worktree_dir, "_candidate.patch")
        with open(diff_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(diff_text)

        rc, _, err = _git(["apply", "--index", "_candidate.patch"], cwd=worktree_dir)
        if rc != 0:
            return {"status": "stale_patch", "error": f"git apply: {err.strip()}"}

        os.remove(diff_path)

        rc, _, err = _git(
            ["commit", "-m", f"automation: candidate patch for task {task_id}",
             "--no-verify"],
            cwd=worktree_dir,
        )
        if rc != 0:
            return {"status": "failed", "error": f"git commit: {err.strip()}"}

        # Get commit SHA
        rc, sha_out, _ = _git(["rev-parse", "HEAD"], cwd=worktree_dir)
        commit_sha = sha_out.strip() if rc == 0 else None

        _check_emergency_stop()
        check_stop_today()
        rc, _, err = _git(["push", "origin", branch_name], cwd=worktree_dir)
        if rc != 0:
            return {"status": "failed", "error": f"git push: {err.strip()}"}

        return {"status": "pushed", "commit_sha": commit_sha}

    except EmergencyStopError:
        raise
    except Exception as exc:
        return {"status": "failed", "error": str(exc)}
    finally:
        # Remove the worktree and the local branch so a retry can recreate them.
        if created:
            _git(["worktree", "remove", "--force", worktree_dir], cwd=REPO_ROOT)
            _git(["branch", "-D", branch_name], cwd=REPO_ROOT)


def _git(args: list, cwd: str) -> tuple[int, str, str]:
    """Run a git command. Returns (returncode, stdout, stderr)."""
    import subprocess
    try:
        r = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True,
            text=True, timeout=60, encoding="utf-8", errors="replace",
        )
        return r.returncode, r.stdout, r.stderr
    except Exception as exc:
        return -1, "", str(exc)


def cmd_poll_ci(args, cfg):
    """Poll GitHub Actions CI for a task's candidate branch PR.

    Non-blocking: reads current check state without long polling.
    Use --wait to poll until checks complete (up to --timeout seconds).
    Updates ci_status in candidate_branches table.
    """
    _check_emergency_stop()
    conn = _db(cfg)
    trigger = _trigger_source(args)
    task_id = getattr(args, "task_id", None)
    pr_number = getattr(args, "pr_number", None)
    wait = getattr(args, "wait", False)
    timeout_s = getattr(args, "timeout", 300)

    if not task_id and not pr_number:
        print("ERROR: Provide --task-id or --pr-number.", file=sys.stderr)
        sys.exit(1)

    github_adapter = GhCliAdapter()

    if wait and pr_number:
        result = get_ci_result(github_adapter, int(pr_number), timeout_s=timeout_s)
    elif pr_number:
        checks = github_adapter.get_pr_check_runs(int(pr_number))
        failing = {"failure", "cancelled", "timed_out", "action_required",
                   "startup_failure", "stale"}
        pending = {c.get("status") for c in checks} & {"in_progress", "queued"}
        status = "pending" if pending else ("failing" if any(
            c.get("conclusion") in failing for c in checks) else "passing")
        result = {"status": status, "checks": checks, "error": None}
    else:
        cb_row = conn.execute(
            "SELECT * FROM candidate_branches WHERE task_id=? ORDER BY created_at DESC LIMIT 1",
            (task_id,),
        ).fetchone()
        if not cb_row:
            print(f"ERROR: No candidate branch found for task {task_id}.", file=sys.stderr)
            sys.exit(1)
        branch_name = cb_row["branch_name"]
        commit_sha = cb_row["commit_sha"] or ""
        print(f"Branch: {branch_name}  commit: {commit_sha[:7] if commit_sha else '?'}")
        # Poll GitHub Actions on the fork by branch+SHA — no PR required
        runs = github_adapter.get_branch_actions_runs(branch_name, commit_sha or None)
        if not runs:
            print("No CI runs found for this branch/commit — CI may still be queued.")
            result = {"status": "pending", "checks": [], "error": None}
        else:
            run = runs[0]  # most-recent matching run
            conclusion = run.get("conclusion") or ""
            run_status = run.get("status", "")
            _FAILING = {"failure", "cancelled", "timed_out", "action_required",
                        "startup_failure", "stale"}
            if run_status in ("in_progress", "queued") or not conclusion:
                ci_status = "pending"
            elif conclusion in _FAILING:
                ci_status = "failing"
            else:
                ci_status = "passing"
            print(f"CI run #{run.get('id')} status={run_status} conclusion={conclusion}")
            result = {"status": ci_status, "checks": [run], "error": None}
        # Update DB with real GitHub status (never manually set to passing)
        conn.execute(
            "UPDATE candidate_branches SET ci_status=?, ci_checked_at=? "
            "WHERE task_id=?",
            (result["status"], _now_ist().isoformat(), task_id),
        )
        conn.commit()

    summary = ci_result_summary(result)
    print(summary)

    if task_id and pr_number:
        conn.execute(
            "UPDATE candidate_branches SET ci_status=?, ci_checked_at=? "
            "WHERE task_id=? ORDER BY created_at DESC LIMIT 1",
            (result["status"], _now_ist().isoformat(), task_id),
        )
        conn.commit()

    _log_execution(conn, "poll-ci", trigger, task_id=task_id, outcome=result["status"])


def cmd_merge_ready(args, cfg):
    """Merge PRs where: human approval received + CI passing.

    Gated by impl_runner.auto_merge_enabled (default: false).
    Reviewer identity is verified (not same as pr_author_login).
    Records all merge decisions in merge_records table.
    NuGet publishing is NOT performed automatically.
    """
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    impl_cfg = cfg.get("impl_runner", {})

    if not impl_cfg.get("auto_merge_enabled", False):
        print("auto_merge_enabled=false. Set impl_runner.auto_merge_enabled=true to enable.")
        _log_execution(conn, "merge-ready", trigger, outcome="disabled")
        return

    pr_author_login = impl_cfg.get("pr_author_login", "")
    if not pr_author_login:
        print("ERROR: impl_runner.pr_author_login must be set to the GitHub login "
              "that creates PRs. Without it, self-approval cannot be detected.",
              file=sys.stderr)
        _log_execution(conn, "merge-ready", trigger, outcome="blocked",
                       detail="pr_author_login not configured")
        sys.exit(1)

    github_adapter = GhCliAdapter() if not dry_run else MockGithubAdapter()

    # Find all published (non-failed) PR publications
    rows = conn.execute("""
        SELECT p.pr_number, p.task_id, p.draft_id,
               g.issue_number AS linked_issue
        FROM pr_publications p
        LEFT JOIN task_admission_records a
            ON a.task_id = p.task_id AND a.decision = 'admitted'
        LEFT JOIN github_issue_records g
            ON g.source_type = a.source_type AND g.source_id = a.source_id
            AND g.status = 'published'
        WHERE p.status = 'published'
          AND p.pr_number IS NOT NULL
        ORDER BY p.published_at
    """).fetchall()

    if not rows:
        print("No published PRs to check.")
        _log_execution(conn, "merge-ready", trigger, outcome="empty")
        return

    merged = 0
    blocked = 0
    for row in rows:
        pr_number = row["pr_number"]
        task_id = row["task_id"]
        linked_issue = row["linked_issue"]

        result = merge_approved_pr(
            conn, cfg, github_adapter,
            pr_number=pr_number,
            pr_author_login=pr_author_login,
            task_id=task_id,
            linked_issue_number=linked_issue,
            dry_run=dry_run,
        )

        status = result["status"]
        _log_execution(conn, "merge-ready", trigger, task_id=task_id,
                       outcome=status, detail=result.get("reason"))

        if status == "merged":
            merged += 1
            print(f"  PR #{pr_number} ({task_id}): merged — {result['reason']}")
            if result.get("issue_closed"):
                print(f"    Issue #{linked_issue} closed.")
        elif status == "dry_run":
            print(f"  [DRY RUN] PR #{pr_number}: would merge ({result['reason']})")
        else:
            blocked += 1
            print(f"  PR #{pr_number}: {status} — {result['reason']}")

    print(f"\nMerge-ready done: {merged} merged, {blocked} blocked/failed.")


def cmd_status(args, cfg):
    conn = _db(cfg)
    cb = cb_mod.get_state(conn)
    paused = state_mod.is_paused(conn)
    quota = get_quota_status(conn, cfg["policies"])
    tasks = list_tasks(conn)

    if getattr(args, "json_out", False):
        data = {
            "paused": paused,
            "circuit_breaker": cb,
            "dry_run": cfg.get("dry_run", True),
            "quota": quota,
            "tasks": tasks,
        }
        print(json.dumps(data, indent=2))
        return

    print(f"Paused:          {'YES' if paused else 'no'}")
    print(f"Circuit breaker: {cb['state']} (failures: {cb['failure_count']})")
    print(f"Dry-run:         {'YES' if cfg.get('dry_run') else 'no'}")
    print()
    print(f"Quota ({quota['date_ist']}):")
    print(f"  daily_impl:      {quota['daily_impl']}")
    print(f"  daily_feature:   {quota['daily_feature']}")
    print(f"  daily_analysis:  {quota['daily_analysis']}")
    print(f"  daily_review:    {quota['daily_review']}")
    print()
    print(f"Recent tasks ({len(tasks)}):")
    for t in tasks:
        print(f"  {t['task_id']}  [{t['task_type']:8}] [{t['risk_level']:4}] {t['status']}")


def cmd_history(args, cfg):
    conn = _db(cfg)
    limit = getattr(args, "limit", 20)
    rows = conn.execute(
        "SELECT log_id, command, trigger_source, task_id, outcome, detail, recorded_at "
        "FROM execution_log ORDER BY recorded_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    items = [dict(r) for r in rows]

    if getattr(args, "json_out", False):
        print(json.dumps(items, indent=2))
        return

    if not items:
        print("No execution history.")
        return
    print(f"Execution history (last {len(items)}):")
    for e in items:
        trigger = e["trigger_source"]
        task_ref = f" task={e['task_id']}" if e["task_id"] else ""
        detail = f" — {e['detail']}" if e["detail"] else ""
        print(f"  {e['recorded_at']}  [{trigger:9}] {e['command']:<22} {e['outcome'] or ''}{task_ref}{detail}")


def cmd_drafts(args, cfg):
    """List PR drafts with their review and publication status."""
    conn = _db(cfg)

    rows = conn.execute("""
        SELECT d.draft_id, d.task_id, d.changed_files,
               g.review_status,
               p.status AS pub_status, p.pr_number, p.pr_url,
               t.title, t.task_type, t.risk_level
        FROM pr_drafts d
        LEFT JOIN pr_review_gates g ON g.draft_id = d.draft_id
        LEFT JOIN pr_publications p ON p.draft_id = d.draft_id
        LEFT JOIN tasks t ON t.task_id = d.task_id
        ORDER BY d.created_at DESC
    """).fetchall()

    items = [dict(r) for r in rows]

    if getattr(args, "json_out", False):
        print(json.dumps(items, indent=2))
        return

    if not items:
        print("No PR drafts found.")
        return

    print(f"PR drafts ({len(items)}):")
    for d in items:
        review = d.get("review_status") or "not_reviewed"
        pub = d.get("pub_status") or "unpublished"
        pr_ref = f" PR#{d['pr_number']}" if d.get("pr_number") else ""
        print(f"  {d['draft_id']}  [{d['task_type']:8}] [{d['risk_level']:4}] "
              f"review={review:<18} pub={pub:<12}{pr_ref}  {d['title'] or ''}")


def cmd_publish_pr(args, cfg):
    """Publish a PR draft as a GitHub draft pull request."""
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    draft_id = args.draft_id

    result = prp_mod.publish_pr_draft(
        conn, cfg, draft_id,
        github_adapter=MockGithubAdapter(),
        git_adapter=MockGitPrAdapter(),
        dry_run=dry_run,
    )

    status = result.get("status")
    _log_execution(conn, "publish-pr", trigger, task_id=result.get("task_id"),
                   outcome=status, detail=result.get("error") or result.get("reason"))

    if status in ("blocked", "error"):
        print(f"ERROR: {result.get('error') or result.get('reason')}", file=sys.stderr)
        sys.exit(1)

    prefix = "[DRY RUN] " if status == "dry_run" else ""
    print(f"{prefix}Draft {draft_id}: {status}")
    if status == "published":
        print(f"  PR #{result.get('pr_number')}: {result.get('pr_url')}")
    elif result.get("reason"):
        print(f"  {result['reason']}")


def cmd_review_queue(args, cfg):
    """Run code review on all tasks that need a review.

    Two evidence sources accepted:
    1. Local validate-patch: pr_drafts row with populated build_summary.
    2. GitHub CI: candidate_branches row with ci_status='passing' and a
       proposed_patches row (diff text used directly, no local worktree needed).

    When code_reviewer.scheduled_review_enabled=true, the live restricted
    Sonnet adapter is used. Without build evidence from either source, the task
    is skipped — not silently downgraded to mock. Auto-publish remains disabled.
    """
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    use_live = _scheduled_live_allowed(cfg, "review") and not dry_run

    # Find tasks with pr_drafts that have no satisfied review gate (local path)
    draft_rows = conn.execute("""
        SELECT d.draft_id, d.task_id, d.build_summary
        FROM pr_drafts d
        LEFT JOIN pr_review_gates g ON g.draft_id = d.draft_id
        WHERE g.review_status IS NULL OR g.review_status = 'review_pending'
        ORDER BY d.created_at
    """).fetchall()

    # Find tasks with passing CI and no review yet (CI path)
    ci_rows = conn.execute("""
        SELECT cb.task_id, cb.commit_sha, pp.patch_id, pp.diff_text
        FROM candidate_branches cb
        JOIN proposed_patches pp ON pp.task_id = cb.task_id
        LEFT JOIN pr_drafts d ON d.task_id = cb.task_id
        LEFT JOIN reviews r ON r.task_id = cb.task_id
        WHERE cb.ci_status = 'passing'
          AND d.draft_id IS NULL         -- no local validate-patch run yet
          AND (r.review_id IS NULL OR r.invalidated_at IS NOT NULL)
        ORDER BY cb.created_at
    """).fetchall()

    all_pending = list(draft_rows) + list(ci_rows)
    if not all_pending:
        print("No pending reviews in queue.")
        _log_execution(conn, "review-queue", trigger, outcome="empty")
        return

    reviewed = 0
    skipped = 0

    # -- Process draft-path tasks --
    for row in draft_rows:
        check_stop_today()
        task_id = row["task_id"]
        draft_id = row["draft_id"]
        build_summary_raw = row["build_summary"]

        if use_live:
            if not build_summary_raw:
                print(f"  SKIP {task_id}: no build_summary — run validate-patch first")
                _log_execution(conn, "review-queue", trigger, task_id=task_id,
                               outcome="skipped", detail="no build evidence")
                skipped += 1
                continue

            patch_row = conn.execute(
                "SELECT patch_id FROM proposed_patches WHERE task_id=? LIMIT 1", (task_id,)
            ).fetchone()
            if not patch_row:
                print(f"  SKIP {task_id}: no proposed patch — patch fingerprint required")
                _log_execution(conn, "review-queue", trigger, task_id=task_id,
                               outcome="skipped", detail="no patch fingerprint")
                skipped += 1
                continue

            adapter = _make_review_adapter(cfg)
        else:
            adapter = MockClaudeAdapter()

        try:
            diff_text, base_commit = _get_worktree_diff(conn, task_id)
            result = cr_mod.run_code_review(
                conn, cfg, task_id, diff_text or "", base_commit or "",
                claude_adapter=adapter, dry_run=dry_run,
            )
            status = result.get("status")
            _log_execution(conn, "review-queue", trigger, task_id=task_id,
                           outcome=status, detail=result.get("error"))
            if status == "quota_exhausted":
                skipped += 1
                print(f"  SKIP {task_id}: quota exhausted — stopping review queue")
                break
            reviewed += 1
            prefix = "[DRY RUN] " if status == "dry_run" else ""
            live_tag = " [live]" if use_live else ""
            print(f"  {prefix}{task_id}: {status}{live_tag}")
        except (EmergencyStopError, LockAcquisitionError):
            raise
        except TaskNotFound as e:
            print(f"  SKIP {task_id}: {e}", file=sys.stderr)
            skipped += 1

    # -- Process CI-path tasks --
    for row in ci_rows:
        check_stop_today()
        task_id = row["task_id"]
        diff_text = row["diff_text"]
        base_commit = row["commit_sha"] or ""

        if use_live:
            adapter = _make_review_adapter(cfg)
        else:
            adapter = MockClaudeAdapter()

        try:
            result = cr_mod.run_code_review(
                conn, cfg, task_id, diff_text or "", base_commit,
                claude_adapter=adapter, dry_run=dry_run,
            )
            status = result.get("status")
            _log_execution(conn, "review-queue", trigger, task_id=task_id,
                           outcome=status, detail=result.get("error"))
            if status == "quota_exhausted":
                skipped += 1
                print(f"  SKIP {task_id}: quota exhausted — stopping review queue")
                break
            reviewed += 1
            prefix = "[DRY RUN] " if status == "dry_run" else ""
            live_tag = " [live]" if use_live else ""
            print(f"  {prefix}{task_id}: {status}{live_tag}")
        except (EmergencyStopError, LockAcquisitionError):
            raise
        except TaskNotFound as e:
            print(f"  SKIP {task_id}: {e}", file=sys.stderr)
            skipped += 1

    print(f"\nReview queue done: {reviewed} reviewed, {skipped} skipped.")


def cmd_auto_publish_ready(args, cfg):
    """Publish drafts where review gate is satisfied and no publication row exists.

    Disabled by default. Enable with 'auto_publish_enabled: true' in config.json.
    Reconciles interrupted/failed publications before retrying.
    Preserves all Phase 9.3 validation and review gates.
    """
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)

    if not cfg.get("auto_publish_enabled", False):
        print("Auto-publish is disabled. Set auto_publish_enabled=true in config.json to enable.")
        _log_execution(conn, "auto-publish-ready", trigger, outcome="disabled")
        return

    # Find eligible drafts: review satisfied, no published row
    rows = conn.execute("""
        SELECT d.draft_id, d.task_id
        FROM pr_drafts d
        LEFT JOIN pr_publications p ON p.draft_id = d.draft_id
        WHERE (p.status IS NULL OR p.status IN ('failed', 'interrupted'))
        ORDER BY d.created_at
    """).fetchall()

    eligible = []
    from core import review_store
    for row in rows:
        if review_store.is_pr_review_satisfied(conn, row["draft_id"]):
            eligible.append(row)

    if not eligible:
        print("No eligible drafts for auto-publication.")
        _log_execution(conn, "auto-publish-ready", trigger, outcome="none_eligible")
        return

    published = 0
    skipped = 0
    for row in eligible:
        check_stop_today()
        draft_id = row["draft_id"]
        result = prp_mod.publish_pr_draft(
            conn, cfg, draft_id,
            github_adapter=GhCliAdapter() if not dry_run else MockGithubAdapter(),
            git_adapter=MockGitPrAdapter(),
            dry_run=dry_run,
        )
        status = result.get("status")
        _log_execution(conn, "auto-publish-ready", trigger, task_id=row["task_id"],
                       outcome=status, detail=result.get("error"))
        if status in ("blocked", "error"):
            skipped += 1
            print(f"  SKIP {draft_id}: {result.get('error')}", file=sys.stderr)
        else:
            published += 1
            prefix = "[DRY RUN] " if status == "dry_run" else ""
            print(f"  {prefix}{draft_id}: {status}")

    print(f"\nAuto-publish done: {published} published, {skipped} skipped.")


def cmd_schedule_list(args, cfg):
    """List the schedule specs (always readable; no schtasks calls)."""
    specs = sched_mod.SCHEDULE_SPECS
    if getattr(args, "json_out", False):
        print(json.dumps(specs, indent=2))
        return
    print(f"Scheduled tasks ({len(specs)}):")
    for s in specs:
        print(f"  {s['name']:<32}  UTC {s['utc_time']}  args: {' '.join(s['args'])}")


def cmd_schedule_install(args, cfg):
    """Write schedule XML files to the schedules directory. Never registers tasks."""
    dry_run = _resolve_dry_run(cfg, args)
    output_dir = os.path.abspath(cfg.get("scheduling", {}).get(
        "schedules_dir", os.path.join(_HERE, "schedules")
    ))
    python_exe, controller_path, working_dir, log_dir = sched_mod._resolve_paths(cfg)
    written = sched_mod.write_schedule_xmls(
        output_dir, python_exe, controller_path, working_dir, log_dir
    )
    # Always dry-run here: never register tasks
    for path in written:
        print(f"  Written: {path}")
    print(f"\nXML files written to: {output_dir}")
    print("To register tasks, run install.ps1 after setting dry_run=false.")


def cmd_schedule_remove(args, cfg):
    """Write removal script notes. Never calls schtasks in dry_run mode."""
    dry_run = _resolve_dry_run(cfg, args)
    results = sched_mod.remove_all(dry_run=True)  # always dry_run here
    for r in results:
        print(f"  {r}")
    if dry_run:
        print("\nNo tasks removed (dry_run=true). Use uninstall.ps1 when ready.")


def cmd_report(args, cfg):
    """Daily/weekly execution summary — no Claude calls."""
    conn = _db(cfg)
    trigger = _trigger_source(args)

    from core import review_store
    cb = cb_mod.get_state(conn)
    paused = state_mod.is_paused(conn)
    emergency = os.path.exists(_EMERGENCY_STOP_FILE)
    quota = get_quota_status(conn, _resolve_policy(cfg))
    tasks = list_tasks(conn)
    pilot = cfg.get("pilot_mode", True)

    # Task breakdown
    succeeded = sum(1 for t in tasks if t.get("status") == "succeeded")
    failed = sum(1 for t in tasks if t.get("status") in ("failed", "attempts_exhausted"))
    blocked = sum(1 for t in tasks if t.get("status") == "blocked")
    pending = sum(1 for t in tasks if t.get("status") in ("approved", "pending"))
    running = sum(1 for t in tasks if t.get("status") == "running")

    # PR draft / publication stats
    drafts = conn.execute("SELECT COUNT(*) FROM pr_drafts").fetchone()[0]
    published = conn.execute(
        "SELECT COUNT(*) FROM pr_publications WHERE status='published'"
    ).fetchone()[0]
    pubs_pending = conn.execute(
        "SELECT COUNT(*) FROM pr_publications WHERE status IN ('pending','publishing','interrupted')"
    ).fetchone()[0]

    # Today's scheduled execution count
    from core.quota import ist_date_str
    date_str = ist_date_str()
    sched_runs_today = conn.execute(
        "SELECT COUNT(*) FROM execution_log WHERE trigger_source='scheduled' AND recorded_at LIKE ?",
        (f"{date_str}%",),
    ).fetchone()[0]

    if getattr(args, "json_out", False):
        data = {
            "date_ist": date_str,
            "controller_state": "EMERGENCY_STOP" if emergency else ("paused" if paused else "running"),
            "circuit_breaker": cb,
            "dry_run": cfg.get("dry_run", True),
            "pilot_mode": pilot,
            "quota": quota,
            "tasks": {
                "total": len(tasks), "succeeded": succeeded, "failed": failed,
                "blocked": blocked, "pending": pending, "running": running,
            },
            "pr_drafts": {"total": drafts, "published": published, "pending": pubs_pending},
            "scheduled_runs_today": sched_runs_today,
            "auto_publish_enabled": cfg.get("auto_publish_enabled", False),
        }
        print(json.dumps(data, indent=2))
        _log_execution(conn, "report", trigger, outcome="ok")
        return

    state_str = "EMERGENCY STOP" if emergency else ("PAUSED" if paused else "running")
    print(f"=== Automation Report — {date_str} (IST) ===")
    print(f"Controller:        {state_str}")
    print(f"Circuit breaker:   {cb['state']} (failures: {cb['failure_count']})")
    print(f"Dry-run:           {'YES' if cfg.get('dry_run') else 'no'}")
    print(f"Pilot mode:        {'YES (1 impl/day)' if pilot else 'off (3 impl/day)'}")
    print(f"Auto-publish:      {'enabled' if cfg.get('auto_publish_enabled') else 'DISABLED'}")
    print()
    print(f"Quota today ({date_str} IST):")
    print(f"  Feature suggestions:   {quota['daily_feature']}")
    print(f"  Implementation tasks:  {quota['daily_impl']}")
    print(f"  AI reviews:            {quota['daily_review']}")
    print()
    print(f"Tasks (all):  total={len(tasks)}  succeeded={succeeded}  failed={failed}  "
          f"blocked={blocked}  pending={pending}  running={running}")
    print()
    print(f"PR drafts:   total={drafts}  published={published}  in-progress={pubs_pending}")
    print(f"GitHub issues: (skipped — requires live API)")
    print()
    print(f"Scheduled runs today: {sched_runs_today}")
    _log_execution(conn, "report", trigger, outcome="ok")


def cmd_emergency_stop(args, cfg):
    """Activate emergency stop: sets pause flag and writes sentinel file.

    Clearing emergency stop does NOT auto-resume — an explicit 'resume' command
    is required. Status, report and recovery commands remain accessible.
    """
    conn = _db(cfg)
    os.makedirs(os.path.dirname(_EMERGENCY_STOP_FILE), exist_ok=True)
    # Write sentinel file — do NOT touch controller.lock
    with open(_EMERGENCY_STOP_FILE, "w", encoding="utf-8") as f:
        from core.quota import _now_ist
        f.write(f"Emergency stop activated at {_now_ist().isoformat()}\n")
    state_mod.set_paused(conn, True)
    _log_execution(conn, "emergency-stop", "manual", outcome="activated")
    print("EMERGENCY STOP activated.")
    print("All AI calls, builds, commits, pushes and PR publication are now blocked.")
    print("Run 'python controller.py emergency-clear' then 'python controller.py resume' "
          "to restart.")


def cmd_emergency_clear(args, cfg):
    """Clear the emergency stop sentinel. Does NOT auto-resume automation.

    After this command, run 'python controller.py resume' explicitly to restart.
    """
    conn = _db(cfg)
    removed = False
    if os.path.exists(_EMERGENCY_STOP_FILE):
        os.remove(_EMERGENCY_STOP_FILE)
        removed = True
    _log_execution(conn, "emergency-clear", "manual",
                   outcome="cleared" if removed else "not_active")
    if removed:
        print("Emergency stop sentinel cleared.")
        print("NOTE: Controller is still paused. Run 'python controller.py resume' to restart.")
    else:
        print("No emergency stop was active.")


def cmd_impl_pilot(args, cfg):
    """Generate a proposed patch for an approved task via restricted Sonnet.

    This is a supervised, single-use pilot command. It:
    - Makes exactly one live Sonnet inference call with all tools disabled.
    - Consumes one daily_impl quota slot.
    - Validates the generated diff against scope and risk policy.
    - Saves the patch to proposed_patches for human review.
    - Sets task status to patch_proposed.
    - Does NOT apply, commit, or push the patch.
    - Requires isolation_verified=false and dry_run=true (global flags unchanged).
    """
    _check_emergency_stop()
    conn = _db(cfg)
    trigger = _trigger_source(args)

    previous_review = None
    if getattr(args, "include_prev_review", False):
        rev_row = conn.execute(
            "SELECT review_id, result, findings, diagnostics "
            "FROM reviews "
            "WHERE task_id=? AND invalidated_at IS NULL AND completed_at IS NOT NULL "
            "ORDER BY created_at DESC LIMIT 1",
            (args.task_id,),
        ).fetchone()
        if rev_row:
            findings = json.loads(rev_row["findings"] or "[]")
            # diagnostics stores "summary: <text>" (see review_pilot.py complete_review call)
            diag = rev_row["diagnostics"] or ""
            summary = diag[len("summary: "):] if diag.startswith("summary: ") else diag
            previous_review = {
                "result": rev_row["result"],
                "summary": summary,
                "findings": findings,
                "new_warnings": [],
            }

    result = run_impl_pilot(conn, cfg, args.task_id, previous_review=previous_review)

    _log_execution(conn, "impl-pilot", trigger, task_id=args.task_id,
                   outcome=result.get("status"), detail=result.get("error"))

    status = result["status"]
    if status in ("blocked", "quota_exhausted"):
        print(f"ERROR: {result.get('error')}", file=sys.stderr)
        sys.exit(1)
    if status == "failed":
        print(f"FAILED: {result.get('error')}", file=sys.stderr)
        sys.exit(1)

    # patch_generated
    print(f"patch_generated  patch_id={result['patch_id']}")
    print(f"  scope_ok:    {result['scope_ok']}")
    print(f"  risk_level:  {result['risk_level']}")
    meta = result.get("meta") or {}
    if meta.get("total_cost_usd") is not None:
        print(f"  cost_usd:    {meta['total_cost_usd']}")
    if meta.get("num_turns") is not None:
        print(f"  num_turns:   {meta['num_turns']}")
    print("Review the patch before applying:")
    print(f"  python controller.py show-patch {result['patch_id']}")


def cmd_validate_patch(args, cfg):
    """Apply a proposed patch to a validation worktree and run build/test (requires --human-approved)."""
    _check_emergency_stop()
    conn = _db(cfg)
    trigger = _trigger_source(args)
    task_id = getattr(args, "task_id", None)

    result = run_patch_validator(conn, cfg, args.patch_id, task_id=task_id,
                                 human_approved=args.human_approved)
    _log_execution(conn, "validate-patch", trigger, task_id=task_id,
                   outcome=result.get("status"), detail=result.get("error"))

    status = result["status"]
    if status == "blocked":
        print(f"BLOCKED: {result['error']}", file=sys.stderr)
        sys.exit(1)
    if status == "failed":
        print(f"FAILED: {result['error']}", file=sys.stderr)
        print(f"  build_ok: {result['build_ok']}")
        print(f"  tests: {result['test_count']}/{result['test_total']}")
        if result.get("new_warnings"):
            print(f"  new_warnings ({len(result['new_warnings'])}):")
            for w in result["new_warnings"][:5]:
                print(f"    {w}")
        sys.exit(1)

    print(f"validated  draft_id={result['draft_id']}")
    print(f"  worktree: {result['worktree_path']}")
    print(f"  build:    ok")
    print(f"  tests:    {result['test_count']}/{result['test_total']} passed")
    print(f"  baseline_warnings: {len(result['baseline_warnings'])}")
    print(f"  post_warnings:     {len(result['post_warnings'])}")
    print(f"  new_warnings:      {len(result['new_warnings'])}")
    print(f"  resolved_warnings: {len(result['resolved_warnings'])}")
    if result["new_warnings"]:
        print(f"\nNew warnings introduced:")
        for w in result["new_warnings"]:
            print(f"  {w}")
    if result["resolved_warnings"]:
        print(f"\nResolved warnings:")
        for w in result["resolved_warnings"][:5]:
            print(f"  {w}")
    print(f"\nNext steps:")
    print(f"  1. Run review: {result['review_pilot_cmd']}")
    print(f"  2. If review passes: python controller.py publish-pr {result['draft_id']}")


def cmd_show_patch(args, cfg):
    """Display a proposed patch from the proposed_patches table (read-only)."""
    conn = _db(cfg)
    row = conn.execute(
        "SELECT patch_id, task_id, scope_ok, risk_level, scope_violations, "
        "scope_protected, meta_json, created_at, diff_text "
        "FROM proposed_patches WHERE patch_id=?",
        (args.patch_id,),
    ).fetchone()
    if row is None:
        print(f"ERROR: Patch not found: {args.patch_id}", file=sys.stderr)
        sys.exit(1)

    row = dict(row)
    print(f"patch_id:    {row['patch_id']}")
    print(f"task_id:     {row['task_id']}")
    print(f"created_at:  {row['created_at']}")
    print(f"risk_level:  {row['risk_level']}")
    print(f"scope_ok:    {bool(row['scope_ok'])}")

    violations = json.loads(row["scope_violations"] or "[]")
    if violations:
        print(f"scope_violations: {violations}")

    protected = json.loads(row["scope_protected"] or "[]")
    if protected:
        print(f"scope_protected:  {protected}")

    meta = json.loads(row["meta_json"] or "{}")
    if meta.get("total_cost_usd") is not None:
        print(f"cost_usd:    {meta['total_cost_usd']}")

    # Check whether a review exists for this patch
    task_id = row["task_id"]
    review_rows = conn.execute(
        "SELECT review_id, result, completed_at FROM reviews "
        "WHERE task_id=? AND invalidated_at IS NULL ORDER BY created_at DESC LIMIT 1",
        (task_id,),
    ).fetchall()
    if review_rows:
        r = dict(review_rows[0])
        print(f"review:      {r['result'] or 'pending'} (id={r['review_id']})")

    if not args.no_diff:
        print("\n--- diff ---")
        print(row["diff_text"])


def cmd_review_pilot(args, cfg):
    """Run a supervised AI code review for a proposed patch via restricted Sonnet.

    This is a supervised, single-use pilot command. It:
    - Makes exactly one live Sonnet inference call with all tools disabled.
    - Consumes one daily_review quota slot.
    - Applies a compiler-evidence warning gate: new CS warnings block PR readiness
      independently of the AI review result.
    - Saves the review record via review_store.
    - Sets task status to reviewed.
    - Does NOT apply, commit, push, or publish anything.
    - Bypasses isolation_verified gate (intentional for manual one-shot use).
    """
    _check_emergency_stop()
    conn = _db(cfg)
    trigger = _trigger_source(args)

    # Build compiler evidence from CLI args
    warnings = args.warnings or []
    compiler_evidence = {
        "build_ok": not args.build_failed,
        "test_count": args.test_count,
        "warnings": warnings,
    }

    result = run_review_pilot(conn, cfg, args.task_id, args.patch_id, compiler_evidence)

    _log_execution(conn, "review-pilot", trigger, task_id=args.task_id,
                   outcome=result.get("status"), detail=result.get("error"))

    status = result["status"]
    if status in ("blocked", "quota_exhausted"):
        print(f"ERROR: {result.get('error')}", file=sys.stderr)
        sys.exit(1)
    if status == "failed":
        print(f"FAILED: {result.get('error')}", file=sys.stderr)
        sys.exit(1)

    # reviewed
    print(f"reviewed  review_id={result['review_id']}")
    print(f"  ai_result:        {result['ai_result']}")
    print(f"  warnings_blocked: {result['warnings_blocked']}")
    print(f"  pr_ready:         {result['pr_ready']}")
    print(f"  gate:             {result['gate']}")
    if result.get("summary"):
        print(f"  summary:          {result['summary'][:200]}")
    findings = result.get("findings") or []
    if findings:
        print(f"  findings ({len(findings)}):")
        for f in findings:
            print(f"    [{f['severity']}] {f['file']}:{f['line']} — {f['description'][:120]}")
    if result["warnings_blocked"]:
        print("\nWARNING: PR readiness blocked by new compiler warnings.")
        print("  Resolve CS warnings before this patch can be published.")


def cmd_pilot_mode(args, cfg):
    """Display or update pilot mode setting (dry_run mode: display only)."""
    action = getattr(args, "action", "status")
    if action == "status":
        pilot = cfg.get("pilot_mode", True)
        print(f"Pilot mode: {'ON (1 impl/day)' if pilot else 'OFF (3 impl/day)'}")
        return

    dry_run = cfg.get("dry_run", True)
    if dry_run:
        print(f"[DRY RUN] Would set pilot_mode={'true' if action == 'on' else 'false'}")
        print("dry_run=true: config not modified. Set dry_run=false to change.")
        return

    cfg_path = os.path.join(_HERE, "config.json")
    with open(cfg_path, encoding="utf-8") as f:
        raw = json.load(f)
    raw["pilot_mode"] = (action == "on")
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(raw, f, indent=2)
    print(f"Pilot mode set to {'ON' if action == 'on' else 'OFF'}.")


def cmd_preflight(args, cfg):
    checks = None
    if getattr(args, "check", None):
        checks = [c.strip() for c in args.check.split(",") if c.strip()]
    results = pf_mod.run_preflight(cfg, checks)

    if getattr(args, "json_out", False):
        import json as _json
        print(_json.dumps([
            {"name": r.name, "status": r.status, "detail": r.detail}
            for r in results
        ], indent=2))
    else:
        print("=== Preflight Checks ===")
        for r in results:
            icon = {"pass": "[PASS]", "warn": "[WARN]", "fail": "[FAIL]"}.get(r.status, "[????]")
            print(f"  {icon} {r.name}: {r.detail}")
        failures = [r for r in results if r.status == "fail"]
        warnings = [r for r in results if r.status == "warn"]
        print()
        if failures:
            print(f"RESULT: {len(failures)} check(s) FAILED — resolve before live activation.")
        elif warnings:
            print(f"RESULT: {len(warnings)} warning(s) — review before live activation.")
        else:
            print("RESULT: All checks passed.")

    if any(r.status == "fail" for r in results):
        sys.exit(1)


def cmd_adaptive_status(args, cfg):
    """Display adaptive quota policy, subscription usage, and backlog mode."""
    from core import subscription_quota as sq
    conn = _db(cfg)
    usage = sq.get_subscription_usage(cfg)
    policy = sq.evaluate_adaptive_policy(conn, cfg, usage)
    if getattr(args, "json_out", False):
        print(json.dumps(policy.to_dict(), indent=2, default=str))
        return
    print(f"Adaptive quota mode:  {policy.mode}")
    print(f"AI paused (5h>=70%):  {'YES' if policy.ai_paused else 'no'}")
    print(f"Backlog clearance:    {'YES' if policy.backlog_active else 'no'}")
    print(f"Stop today:           {'YES' if policy.stop_today else 'no'}")
    print(f"Max daily impl tasks: {policy.max_daily_impl_tasks}")
    print(f"Max daily AI reviews: {policy.max_daily_ai_reviews}")
    print()
    u = policy.usage
    if u.is_available:
        print(f"5-hour usage:  {u.five_hour_pct:.1f}%  reset at {u.five_hour_reset_ist}")
        print(f"Weekly usage:  {u.weekly_pct:.1f}%  reset at {u.weekly_reset_ist}")
    else:
        print("Subscription usage: unavailable (Claude Code rate-limit info is not machine-readable")
        print("  in unattended execution). Conservative fallback: allow work, circuit breaker")
        print("  catches actual rate-limit errors.")


def cmd_deferred_tasks(args, cfg):
    """List tasks deferred due to quota exhaustion or paused AI."""
    from core import subscription_quota as sq
    conn = _db(cfg)
    sq._ensure_deferred_table(conn)
    items = sq.get_deferred_tasks(conn)
    if getattr(args, "json_out", False):
        print(json.dumps(items, indent=2, default=str))
        return
    if not items:
        print("No deferred tasks.")
        return
    print(f"Deferred tasks ({len(items)}):")
    for t in items:
        resume = t.get("resume_after") or "when quota resets"
        print(f"  {t['task_id']}  deferred={t['deferred_at']}  reason={t['reason']}")
        print(f"           resume_after={resume}")


def cmd_docs_affected(args, cfg):
    """Deterministic, read-only: which docs a base..head diff may have made outdated."""
    rc, out, err = _git(["diff", "--name-only", f"{args.base}..{args.head}"],
                        cwd=runtime_paths.REPO_ROOT)
    if rc != 0:
        print(f"ERROR: {err.strip()}", file=sys.stderr)
        sys.exit(1)
    docs = affected_docs(out.splitlines())
    print("\n".join(docs) if docs else "No documentation affected.")


def cmd_pause(args, cfg):
    conn = _db(cfg)
    state_mod.set_paused(conn, True)
    print("Controller paused.")


def cmd_resume(args, cfg):
    conn = _db(cfg)
    state_mod.set_paused(conn, False)
    print("Controller resumed.")


def cmd_reset_cb(args, cfg):
    conn = _db(cfg)
    cb_mod.reset(conn)
    print("Circuit breaker reset to closed.")


def main():
    parser = argparse.ArgumentParser(prog="controller")
    sub = parser.add_subparsers(dest="command", required=True)

    # Trigger-aware execution commands share these arguments
    def _add_trigger(p):
        p.add_argument("--trigger", choices=["manual", "scheduled"], default="manual")

    # suggest
    p_suggest = sub.add_parser("suggest", help="Run daily feature suggestion session")
    _add_trigger(p_suggest)
    p_migrate = sub.add_parser("runtime-migrate",
                               help="Plan (default) or apply migration of legacy runtime state")
    p_migrate.add_argument("--apply", action="store_true",
                           help="Back up and copy legacy state into the canonical runtime path")
    p_suggest.add_argument(
        "--pilot-suggest-once", dest="pilot_suggest_once", action="store_true",
        help="One live Haiku suggestion with tools/MCP disabled; global dry_run stays true",
    )

    # scan-bugs
    p_scan = sub.add_parser("scan-bugs", help="Run deterministic bug scan")
    _add_trigger(p_scan)

    # suggestions
    p_suggs = sub.add_parser("suggestions", help="List feature suggestions")
    p_suggs.add_argument("--status", default=None)
    p_suggs.add_argument("--json", dest="json_out", action="store_true")

    # bugs
    p_bugs = sub.add_parser("bugs", help="List detected bugs")
    p_bugs.add_argument("--status", default=None)
    p_bugs.add_argument("--json", dest="json_out", action="store_true")

    # approve-suggestion
    p_app_sugg = sub.add_parser("approve-suggestion", help="Approve suggestion (pending→approved)")
    p_app_sugg.add_argument("fingerprint")
    _add_trigger(p_app_sugg)

    # publish-suggestion
    p_pub = sub.add_parser("publish-suggestion", help="Publish approved suggestion to GitHub")
    p_pub.add_argument("fingerprint")
    _add_trigger(p_pub)

    # approve-feature
    p_app_feat = sub.add_parser("approve-feature", help="Approve suggestion for implementation (published→implementation_approved)")
    p_app_feat.add_argument("fingerprint")
    _add_trigger(p_app_feat)

    # approve-bug
    p_app_bug = sub.add_parser("approve-bug", help="Approve bug for implementation (pending→approved)")
    p_app_bug.add_argument("bug_id")
    _add_trigger(p_app_bug)

    # submit (existing)
    p_submit = sub.add_parser("submit", help="Submit a new implementation task")
    p_submit.add_argument("task_type", choices=["feature", "bug_fix"])
    p_submit.add_argument("title")
    p_submit.add_argument("--risk", choices=["low", "high"], default="low")
    p_submit.add_argument("--approve", action="store_true")

    # approve (existing)
    p_approve = sub.add_parser("approve", help="Approve a pending task")
    p_approve.add_argument("task_id")

    # run (updated)
    p_run = sub.add_parser("run", help="Run a single approved task")
    p_run.add_argument("task_id")
    p_run.add_argument("--dry-run", action="store_true")
    _add_trigger(p_run)

    # run-queue
    p_rq = sub.add_parser("run-queue", help="Execute all approved tasks sequentially")
    p_rq.add_argument("--dry-run", action="store_true")
    _add_trigger(p_rq)

    # review
    p_review = sub.add_parser("review", help="Run code review on task PR diff")
    p_review.add_argument("task_id")
    _add_trigger(p_review)

    # drafts
    p_drafts = sub.add_parser("drafts", help="List PR drafts with review/publication status")
    p_drafts.add_argument("--json", dest="json_out", action="store_true")

    # publish-pr
    p_publish_pr = sub.add_parser("publish-pr", help="Publish a PR draft as a GitHub draft pull request")
    p_publish_pr.add_argument("draft_id")
    p_publish_pr.add_argument("--dry-run", action="store_true")
    _add_trigger(p_publish_pr)

    # status
    p_status = sub.add_parser("status", help="Show controller status")
    p_status.add_argument("--json", dest="json_out", action="store_true")

    # history
    p_hist = sub.add_parser("history", help="Show execution history")
    p_hist.add_argument("--limit", type=int, default=20)
    p_hist.add_argument("--json", dest="json_out", action="store_true")

    # impl-pilot
    p_ip = sub.add_parser(
        "impl-pilot",
        help="Generate a proposed patch for an approved task via restricted Sonnet (supervised, one-shot)",
    )
    p_ip.add_argument("task_id", help="ID of an approved or reviewed bug_fix task")
    p_ip.add_argument(
        "--include-previous-review", dest="include_prev_review", action="store_true",
        help="Include the most recent review findings in the prompt (correction cycle)",
    )
    _add_trigger(p_ip)

    # validate-patch
    p_vp = sub.add_parser(
        "validate-patch",
        help="Apply a proposed patch to a validation worktree and run build/test (requires --human-approved)",
    )
    p_vp.add_argument("patch_id", help="UUID from proposed_patches table")
    p_vp.add_argument("--task-id", dest="task_id", default=None)
    p_vp.add_argument(
        "--human-approved", dest="human_approved", action="store_true",
        help="Confirm you have reviewed the patch and approve running build/test on it",
    )
    _add_trigger(p_vp)

    # show-patch
    p_sp = sub.add_parser(
        "show-patch",
        help="Display a proposed patch (read-only)",
    )
    p_sp.add_argument("patch_id", help="UUID from proposed_patches table")
    p_sp.add_argument("--no-diff", dest="no_diff", action="store_true",
                      help="Omit the diff text (show metadata only)")

    # review-pilot
    p_rp = sub.add_parser(
        "review-pilot",
        help="Run a supervised AI code review for a proposed patch via restricted Sonnet (supervised, one-shot)",
    )
    p_rp.add_argument("task_id", help="ID of a patch_proposed task")
    p_rp.add_argument("--patch-id", dest="patch_id", required=True,
                      help="ID of the proposed patch from proposed_patches table")
    p_rp.add_argument("--test-count", dest="test_count", type=int, default=25,
                      help="Number of passing tests (default: 25)")
    p_rp.add_argument("--build-failed", dest="build_failed", action="store_true",
                      help="Pass if the build failed (default: build succeeded)")
    p_rp.add_argument("--warning", dest="warnings", action="append", metavar="WARNING",
                      help="New compiler warning introduced by the patch (repeatable)")
    _add_trigger(p_rp)

    # pause / resume / reset-circuit-breaker (existing)
    sub.add_parser("pause")
    sub.add_parser("resume")
    sub.add_parser("reset-circuit-breaker")

    # review-queue
    p_rq2 = sub.add_parser("review-queue", help="Review all pending-review PR drafts up to daily quota")
    p_rq2.add_argument("--dry-run", action="store_true")
    _add_trigger(p_rq2)

    # auto-publish-ready
    p_ap = sub.add_parser("auto-publish-ready", help="Publish review-satisfied drafts (disabled by default)")
    p_ap.add_argument("--dry-run", action="store_true")
    _add_trigger(p_ap)

    # schedule-list
    p_sl = sub.add_parser("schedule-list", help="List schedule specs")
    p_sl.add_argument("--json", dest="json_out", action="store_true")

    # schedule-install
    p_si = sub.add_parser("schedule-install", help="Write schedule XML files (never registers tasks)")
    p_si.add_argument("--output-dir", default=None)

    # schedule-remove
    sub.add_parser("schedule-remove", help="Show removal instructions (never calls schtasks here)")

    # report
    p_rep = sub.add_parser("report", help="Daily/weekly execution summary")
    p_rep.add_argument("--daily", action="store_true")
    p_rep.add_argument("--weekly", action="store_true")
    p_rep.add_argument("--json", dest="json_out", action="store_true")
    _add_trigger(p_rep)

    # emergency-stop / emergency-clear
    sub.add_parser("emergency-stop", help="Activate emergency stop (pauses + writes sentinel)")
    sub.add_parser("emergency-clear", help="Clear emergency sentinel (does NOT auto-resume)")

    # pilot-mode
    p_pm = sub.add_parser("pilot-mode", help="Show or change pilot mode setting")
    p_pm.add_argument("action", nargs="?", choices=["on", "off", "status"], default="status")

    # preflight
    p_pf = sub.add_parser("preflight", help="Run pre-activation checks")
    p_pf.add_argument("--json", dest="json_out", action="store_true")
    p_pf.add_argument("--check", default=None, help="Comma-separated check names")

    # adaptive-status
    p_as = sub.add_parser("adaptive-status", help="Show adaptive quota policy and subscription usage")
    p_as.add_argument("--json", dest="json_out", action="store_true")

    # deferred-tasks
    p_dt = sub.add_parser("deferred-tasks", help="List deferred tasks awaiting quota reset")
    p_dt.add_argument("--json", dest="json_out", action="store_true")

    p_pi = sub.add_parser("publish-issues",
                           help="Publish validated suggestions and bugs as GitHub issues")
    p_pi.add_argument("--trigger", default=None)
    p_pi.add_argument("--dry-run", dest="dry_run", action="store_true", default=None)

    p_at = sub.add_parser("admit-tasks",
                           help="Auto-admit eligible published issues as implementation tasks")
    p_at.add_argument("--trigger", default=None)
    p_at.add_argument("--dry-run", dest="dry_run", action="store_true", default=None)

    # push-candidate (single, manual)
    p_pc = sub.add_parser("push-candidate",
                           help="Push a scope-validated patch branch for CI validation")
    p_pc.add_argument("patch_id", help="ID of a proposed_patches row with scope_ok=1")
    p_pc.add_argument("--dry-run", action="store_true")
    _add_trigger(p_pc)

    # push-candidates (all pending, scheduled)
    p_pcs = sub.add_parser("push-candidates",
                            help="Apply and push all pending scope-validated patches for CI")
    p_pcs.add_argument("--dry-run", dest="dry_run", action="store_true", default=None)
    _add_trigger(p_pcs)

    # poll-ci
    p_pci = sub.add_parser("poll-ci", help="Poll GitHub Actions CI for a candidate branch PR")
    p_pci.add_argument("--task-id", dest="task_id", default=None)
    p_pci.add_argument("--pr-number", dest="pr_number", type=int, default=None)
    p_pci.add_argument("--wait", action="store_true", help="Block until checks complete")
    p_pci.add_argument("--timeout", type=int, default=300)
    _add_trigger(p_pci)

    # merge-ready
    p_mr = sub.add_parser("merge-ready",
                           help="Merge PRs with human approval and passing CI")
    p_mr.add_argument("--dry-run", action="store_true")
    _add_trigger(p_mr)

    p_docs = sub.add_parser("docs-affected",
                            help="List docs that may need updating for a merged diff")
    p_docs.add_argument("--base", required=True)
    p_docs.add_argument("--head", default="HEAD")

    args = parser.parse_args()
    apply_gh_env()
    cfg = load_config(trigger=_trigger_source(args))

    # Emergency stop check for non-exempt commands
    if args.command not in _EMERGENCY_EXEMPT_COMMANDS and os.path.exists(_EMERGENCY_STOP_FILE):
        print(f"ERROR: Emergency stop is active. Command '{args.command}' is blocked.",
              file=sys.stderr)
        print("Run 'python controller.py emergency-clear' then 'python controller.py resume'.",
              file=sys.stderr)
        sys.exit(1)

    if args.command in _STOP_TODAY_BLOCKED_COMMANDS and is_stopped_today(cfg):
        print(f"Stop Today is active. Command '{args.command}' skipped until midnight IST.")
        _log_execution(_db(cfg), args.command, _trigger_source(args), outcome="stopped_today")
        return

    dispatch = {
        "runtime-migrate": cmd_runtime_migrate,
        "suggest": cmd_suggest,
        "scan-bugs": cmd_scan_bugs,
        "suggestions": cmd_suggestions,
        "bugs": cmd_bugs,
        "approve-suggestion": cmd_approve_suggestion,
        "publish-suggestion": cmd_publish_suggestion,
        "approve-feature": cmd_approve_feature,
        "approve-bug": cmd_approve_bug,
        "impl-pilot": cmd_impl_pilot,
        "validate-patch": cmd_validate_patch,
        "show-patch": cmd_show_patch,
        "review-pilot": cmd_review_pilot,
        "submit": cmd_submit,
        "approve": cmd_approve,
        "run": cmd_run,
        "run-queue": cmd_run_queue,
        "review": cmd_review,
        "drafts": cmd_drafts,
        "publish-pr": cmd_publish_pr,
        "review-queue": cmd_review_queue,
        "auto-publish-ready": cmd_auto_publish_ready,
        "schedule-list": cmd_schedule_list,
        "schedule-install": cmd_schedule_install,
        "schedule-remove": cmd_schedule_remove,
        "report": cmd_report,
        "emergency-stop": cmd_emergency_stop,
        "emergency-clear": cmd_emergency_clear,
        "pilot-mode": cmd_pilot_mode,
        "preflight": cmd_preflight,
        "publish-issues": cmd_publish_issues,
        "admit-tasks": cmd_admit_tasks,
        "push-candidate": cmd_push_candidate,
        "push-candidates": cmd_push_pending_candidates,
        "poll-ci": cmd_poll_ci,
        "merge-ready": cmd_merge_ready,
        "status": cmd_status,
        "history": cmd_history,
        "adaptive-status": cmd_adaptive_status,
        "deferred-tasks": cmd_deferred_tasks,
        "pause": cmd_pause,
        "resume": cmd_resume,
        "reset-circuit-breaker": cmd_reset_cb,
        "docs-affected": cmd_docs_affected,
    }
    # Missed scheduled runs all start together after sleep/logoff: wait for the lock
    # instead of failing immediately.
    ControllerLock.default_wait_seconds = cfg.get("lock_wait_seconds", 900)
    try:
        dispatch[args.command](args, cfg)
    except StopTodayError as exc:
        print(f"{exc}. Command '{args.command}' stopped.")
        _log_execution(_db(cfg), args.command, _trigger_source(args), outcome="stopped_today")
    except Exception as exc:
        _log_crash(cfg, args, exc)
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)


def _log_crash(cfg: dict, args, exc: Exception) -> None:
    """Record unhandled failures: scheduled runs have no console to read."""
    try:
        conn = _db(cfg)
        _log_execution(conn, args.command, _trigger_source(args), outcome="error",
                       detail=f"{type(exc).__name__}: {exc}"[:500])
    except Exception:
        pass


if __name__ == "__main__":
    main()
