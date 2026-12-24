"""
Automation controller CLI for ValueMapper.

Usage:
  python controller.py submit <task_type> <title> [--risk high|low] [--approve]
  python controller.py approve <task_id>
  python controller.py run <task_id> [--dry-run]
  python controller.py status
  python controller.py pause
  python controller.py resume
  python controller.py reset-circuit-breaker

Dry-run is active when config.dry_run is true OR --dry-run flag is passed.
"""
import argparse
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core.db import get_connection, init_schema, recover_incomplete_attempts
from core import circuit_breaker as cb_mod
from core import state as state_mod
from core.lock import ControllerLock, LockAcquisitionError
from core.logger import StructuredLogger
from core.quota import check_quota, reserve_slot, get_quota_status, QuotaExceeded
from core.task import (
    submit_task, get_task, approve_task, update_task_status,
    count_attempts, get_last_attempt, create_attempt, close_attempt,
    derive_task_status, list_tasks, DuplicateTask, TaskNotFound, TaskNotEligible,
)

_DEFAULT_CONFIG = os.path.join(_HERE, "config.json")


def load_config(path: str = _DEFAULT_CONFIG) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _db(cfg: dict) -> object:
    conn = get_connection(cfg["db_path"])
    init_schema(conn)
    recover_incomplete_attempts(conn)
    return conn


def _execute_placeholder(task_id: str) -> dict:
    """Stub for future Claude invocation. Returns a success outcome."""
    return {"outcome": "success"}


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
    log = StructuredLogger(cfg["log_dir"])
    dry_run = cfg.get("dry_run", True) or getattr(args, "dry_run", False)
    policies = cfg["policies"]
    cb_cfg = cfg["circuit_breaker"]

    conn = _db(cfg)

    # --- pre-lock checks ---
    try:
        cb_mod.check_open(conn)
    except cb_mod.CircuitBreakerOpen as e:
        log.log("run_blocked", reason="circuit_breaker_open", task_id=args.task_id)
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    if state_mod.is_paused(conn):
        log.log("run_blocked", reason="paused", task_id=args.task_id)
        print("ERROR: Controller is paused. Run 'resume' to continue.", file=sys.stderr)
        sys.exit(1)

    # --- acquire lock ---
    with ControllerLock(cfg["lock_path"]) as _lock:
        try:
            task = get_task(conn, args.task_id)
        except TaskNotFound as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(1)

        attempt_count = count_attempts(conn, args.task_id)
        is_retry = attempt_count > 0
        attempt_num = attempt_count + 1

        # Eligibility checks
        if not is_retry and task["status"] != "approved":
            print(
                f"ERROR: Task {args.task_id} has status '{task['status']}'; must be 'approved' to run.",
                file=sys.stderr,
            )
            sys.exit(1)

        if is_retry:
            if task["status"] != "failed":
                print(
                    f"ERROR: Task {args.task_id} has status '{task['status']}'; "
                    "must be 'failed' to retry.",
                    file=sys.stderr,
                )
                sys.exit(1)
            last = get_last_attempt(conn, args.task_id)
            if last and last["outcome"] == "rate_limited":
                print(
                    "ERROR: Last attempt ended with rate_limit. Reset circuit breaker before retrying.",
                    file=sys.stderr,
                )
                sys.exit(1)
            if attempt_count > policies["max_retries_per_task"]:
                print(
                    f"ERROR: Retry limit exhausted ({attempt_count}/{policies['max_retries_per_task']}).",
                    file=sys.stderr,
                )
                sys.exit(1)

        # Quota check (read-only — always, even for retries that skip reservation)
        if not is_retry:
            try:
                check_quota(conn, task["task_type"], task["risk_level"], policies)
            except QuotaExceeded as e:
                log.log("run_blocked", reason="quota_exceeded", task_id=args.task_id, detail=str(e))
                print(f"ERROR: {e}", file=sys.stderr)
                sys.exit(1)

        if dry_run:
            action = "retry" if is_retry else "first_run"
            log.log(
                "dry_run",
                task_id=args.task_id,
                task_type=task["task_type"],
                risk_level=task["risk_level"],
                action=action,
                attempt_num=attempt_num,
                quota_slot_reserved=False,
            )
            print(f"[DRY RUN] Would {action} task {args.task_id} (attempt {attempt_num})")
            return

        # --- live execution path ---
        if not is_retry:
            reserve_slot(conn, args.task_id, task["task_type"], policies)

        update_task_status(conn, args.task_id, "running")
        attempt_id = create_attempt(conn, args.task_id, attempt_num, is_retry)
        log.log(
            "attempt_started",
            task_id=args.task_id,
            attempt_id=attempt_id,
            attempt_num=attempt_num,
            is_retry=is_retry,
        )

        result = _execute_placeholder(args.task_id)
        outcome = result.get("outcome", "unknown")
        error_msg = result.get("error")

        close_attempt(conn, attempt_id, outcome)
        new_status = derive_task_status(outcome, attempt_num, policies["max_retries_per_task"])
        update_task_status(conn, args.task_id, new_status)
        cb_mod.record_outcome(
            conn,
            outcome,
            cb_cfg["rate_limit_error_patterns"],
            cb_cfg["max_consecutive_failures"],
            error_msg,
        )

        log.log(
            "attempt_completed",
            task_id=args.task_id,
            attempt_id=attempt_id,
            outcome=outcome,
            task_status=new_status,
        )
        print(f"Task {args.task_id}: attempt {attempt_num} → {outcome} (task status: {new_status})")


def cmd_status(args, cfg):
    conn = _db(cfg)
    cb = cb_mod.get_state(conn)
    paused = state_mod.is_paused(conn)
    quota = get_quota_status(conn, cfg["policies"])
    tasks = list_tasks(conn)

    print(f"Paused:          {'YES' if paused else 'no'}")
    print(f"Circuit breaker: {cb['state']} (failures: {cb['failure_count']})")
    print(f"Dry-run:         {'YES' if cfg.get('dry_run') else 'no'}")
    print()
    print(f"Quota ({quota['date_ist']}):")
    print(f"  daily_impl:      {quota['daily_impl']}")
    print(f"  weekly_feature:  {quota['weekly_feature']} (week of {quota['week_start_ist']})")
    print(f"  daily_review:    {quota['daily_review']}")
    print()
    print(f"Recent tasks ({len(tasks)}):")
    for t in tasks:
        print(f"  {t['task_id']}  [{t['task_type']:8}] [{t['risk_level']:4}] {t['status']}")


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

    p_submit = sub.add_parser("submit")
    p_submit.add_argument("task_type", choices=["feature", "bug_fix", "review"])
    p_submit.add_argument("title")
    p_submit.add_argument("--risk", choices=["low", "high"], default="low")
    p_submit.add_argument("--approve", action="store_true")

    p_approve = sub.add_parser("approve")
    p_approve.add_argument("task_id")

    p_run = sub.add_parser("run")
    p_run.add_argument("task_id")
    p_run.add_argument("--dry-run", action="store_true")

    sub.add_parser("status")
    sub.add_parser("pause")
    sub.add_parser("resume")
    sub.add_parser("reset-circuit-breaker")

    args = parser.parse_args()
    cfg = load_config()

    dispatch = {
        "submit": cmd_submit,
        "approve": cmd_approve,
        "run": cmd_run,
        "status": cmd_status,
        "pause": cmd_pause,
        "resume": cmd_resume,
        "reset-circuit-breaker": cmd_reset_cb,
    }
    dispatch[args.command](args, cfg)


if __name__ == "__main__":
    main()
