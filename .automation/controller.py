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
    init_schema_v9, recover_incomplete_attempts,
)
from core.impl_pilot import run_impl_pilot
from core.review_pilot import run_review_pilot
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
    check_emergency_stop as _check_emergency_stop,
)

_DEFAULT_CONFIG = os.path.join(_HERE, "config.json")

# Commands that remain accessible during emergency stop
_EMERGENCY_EXEMPT_COMMANDS = frozenset({
    "status", "report", "history", "emergency-clear", "preflight",
    "suggestions", "bugs", "drafts", "schedule-list",
})


def load_config(path: str = _DEFAULT_CONFIG) -> dict:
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
    if getattr(args, "pilot_suggest_once", False):
        _run_pilot_suggest(conn, cfg, trigger)
        return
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
    """Execute all approved tasks sequentially: bugs by severity first, then features."""
    _check_emergency_stop()
    log = StructuredLogger(cfg["log_dir"])
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)
    conn = _db(cfg)

    tasks = _queue_approved_tasks(conn)
    if not tasks:
        print("Queue is empty — no approved tasks.")
        return

    attempted = 0
    skipped = 0
    for t in tasks:
        task_id = t["task_id"]
        task_type = t["task_type"]

        if task_type == "bug_fix":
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

        if status == "quota_exhausted":
            skipped += 1
            print(f"  SKIP {task_id} ({task_type}): quota exhausted — stopping queue")
            break
        elif status == "blocked":
            skipped += 1
            print(f"  SKIP {task_id} ({task_type}): blocked — {result.get('error')}")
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
    """Run code review on all tasks whose draft has review_pending gate status."""
    _check_emergency_stop()
    conn = _db(cfg)
    dry_run = _resolve_dry_run(cfg, args)
    trigger = _trigger_source(args)

    # Find tasks with pr_drafts that have no satisfied review gate
    rows = conn.execute("""
        SELECT d.draft_id, d.task_id
        FROM pr_drafts d
        LEFT JOIN pr_review_gates g ON g.draft_id = d.draft_id
        WHERE g.review_status IS NULL OR g.review_status = 'review_pending'
        ORDER BY d.created_at
    """).fetchall()

    if not rows:
        print("No pending reviews in queue.")
        _log_execution(conn, "review-queue", trigger, outcome="empty")
        return

    reviewed = 0
    skipped = 0
    for row in rows:
        task_id = row["task_id"]
        try:
            diff_text, base_commit = _get_worktree_diff(conn, task_id)
            task = get_task(conn, task_id)
            result = cr_mod.run_code_review(
                conn, cfg, task_id, diff_text or "", base_commit or "",
                claude_adapter=MockClaudeAdapter(), dry_run=dry_run,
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
            print(f"  {prefix}{task_id}: {status}")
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
        draft_id = row["draft_id"]
        result = prp_mod.publish_pr_draft(
            conn, cfg, draft_id,
            github_adapter=MockGithubAdapter(),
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

    result = run_impl_pilot(conn, cfg, args.task_id)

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
    p_ip.add_argument("task_id", help="ID of an approved bug_fix task")
    _add_trigger(p_ip)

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

    args = parser.parse_args()
    cfg = load_config()

    # Emergency stop check for non-exempt commands
    if args.command not in _EMERGENCY_EXEMPT_COMMANDS and os.path.exists(_EMERGENCY_STOP_FILE):
        print(f"ERROR: Emergency stop is active. Command '{args.command}' is blocked.",
              file=sys.stderr)
        print("Run 'python controller.py emergency-clear' then 'python controller.py resume'.",
              file=sys.stderr)
        sys.exit(1)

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
        "status": cmd_status,
        "history": cmd_history,
        "pause": cmd_pause,
        "resume": cmd_resume,
        "reset-circuit-breaker": cmd_reset_cb,
    }
    dispatch[args.command](args, cfg)


if __name__ == "__main__":
    main()
