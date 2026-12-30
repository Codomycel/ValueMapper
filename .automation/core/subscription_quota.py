"""Adaptive quota policy: five-hour subscription usage, weekly backlog clearance.

Claude Code's subscription rate-limit counters are not machine-readable in
unattended execution. This module uses a conservative fallback strategy:
  - Treat usage as unknown when the CLI cannot be queried.
  - Apply the five-hour 70% pause only when usage data is fresh.
  - Persist backlog-clearance mode in the SQLite state so a process restart
    does not incorrectly deactivate it.

Five-hour usage rules:
  < 20%  — prioritise completing eligible daily work (normal)
  20–69% — continue eligible work (normal)
  >= 70% — pause new AI calls; continue non-AI stages (CI, issue publish, report)

Weekly backlog clearance activates when:
  - Weekly usage < 50% AND weekly reset is within 24 hours.
  Once active it continues even if usage later exceeds 50 or 60%.

Final four-hour mode: activates when weekly reset is within 4 hours regardless
of weekly percentage. Suspended by the 70% five-hour threshold.

Policy priority (highest to lowest):
  1. Emergency stop / stop-today flag / circuit breaker
  2. Authentication and actual subscription limits
  3. Five-hour 70% pause threshold
  4. Final four-hour mode
  5. Standard 24-hour backlog clearance
  6. Normal daily quota
"""
import datetime
import json
import os
import sqlite3
import subprocess

_IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def _now_ist() -> datetime.datetime:
    return datetime.datetime.now(tz=_IST)


# ---------------------------------------------------------------------------
# Stop-today flag
# ---------------------------------------------------------------------------

def _stop_flag_path(cfg: dict) -> str:
    from .runtime_paths import REPO_ROOT
    return os.path.join(REPO_ROOT, ".automation", "runtime", "stop-today.flag")


def _flag_date(path: str) -> str:
    """IST date the flag applies to.

    An unreadable flag counts for the day it was written: it stops automation
    (fails closed) and still expires at midnight.
    """
    try:
        # Windows PowerShell 5.1 writes UTF-8 with a BOM.
        with open(path, encoding="utf-8-sig") as f:
            return str(json.load(f)["date_ist"])
    except (OSError, ValueError, KeyError, TypeError):
        try:
            written = os.path.getmtime(path)
        except OSError:
            return _now_ist().strftime("%Y-%m-%d")
        return datetime.datetime.fromtimestamp(written, tz=_IST).strftime("%Y-%m-%d")


def is_stopped_today(cfg: dict) -> bool:
    """Return True if a stop-today flag applies to the current IST date."""
    path = _stop_flag_path(cfg)
    return os.path.isfile(path) and _flag_date(path) == _now_ist().strftime("%Y-%m-%d")


def set_stop_today(cfg: dict, reason: str = "manual") -> None:
    """Write stop-today flag for the current IST date."""
    path = _stop_flag_path(cfg)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    today = _now_ist().strftime("%Y-%m-%d")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"date_ist": today, "reason": reason, "set_at": _now_ist().isoformat()}, f)


def clear_stop_today(cfg: dict) -> None:
    """Remove the stop-today flag."""
    path = _stop_flag_path(cfg)
    if os.path.isfile(path):
        os.remove(path)


def expire_stop_today_if_stale(cfg: dict) -> bool:
    """Remove stop-today flag if it's from a previous IST date. Returns True if expired."""
    path = _stop_flag_path(cfg)
    if not os.path.isfile(path) or _flag_date(path) == _now_ist().strftime("%Y-%m-%d"):
        return False
    try:
        os.remove(path)
    except OSError:
        return False
    return True


# ---------------------------------------------------------------------------
# Subscription usage (best-effort; conservative fallback)
# ---------------------------------------------------------------------------

class SubscriptionUsage:
    """Five-hour and weekly usage snapshot."""

    def __init__(
        self,
        five_hour_pct: float | None,
        five_hour_reset_ist: datetime.datetime | None,
        weekly_pct: float | None,
        weekly_reset_ist: datetime.datetime | None,
        source: str = "unavailable",
        freshness_seconds: float | None = None,
    ):
        self.five_hour_pct = five_hour_pct
        self.five_hour_reset_ist = five_hour_reset_ist
        self.weekly_pct = weekly_pct
        self.weekly_reset_ist = weekly_reset_ist
        self.source = source
        self.freshness_seconds = freshness_seconds

    @property
    def is_available(self) -> bool:
        return self.five_hour_pct is not None

    @property
    def five_hour_pause_active(self) -> bool:
        """True when five-hour usage >= 70% and data is fresh (<= 10 min old)."""
        if self.five_hour_pct is None:
            return False
        if self.freshness_seconds is not None and self.freshness_seconds > 600:
            return False
        return self.five_hour_pct >= 70.0

    @property
    def seconds_until_five_hour_reset(self) -> float | None:
        if self.five_hour_reset_ist is None:
            return None
        delta = (self.five_hour_reset_ist - _now_ist()).total_seconds()
        return max(0.0, delta)

    @property
    def seconds_until_weekly_reset(self) -> float | None:
        if self.weekly_reset_ist is None:
            return None
        delta = (self.weekly_reset_ist - _now_ist()).total_seconds()
        return max(0.0, delta)

    def to_dict(self) -> dict:
        def _fmt(dt):
            return dt.isoformat() if dt else None
        return {
            "five_hour_pct": self.five_hour_pct,
            "five_hour_reset_ist": _fmt(self.five_hour_reset_ist),
            "weekly_pct": self.weekly_pct,
            "weekly_reset_ist": _fmt(self.weekly_reset_ist),
            "source": self.source,
            "freshness_seconds": self.freshness_seconds,
        }


def get_subscription_usage(cfg: dict) -> SubscriptionUsage:
    """Query Claude Code for subscription rate-limit info.

    Claude Code exposes rate-limit counters via its status output in interactive
    sessions, but this information is not machine-readable in unattended execution
    without documented API support. The conservative fallback treats usage as
    unknown and allows work to proceed (the actual subscription will enforce
    rate limits as HTTP errors, which the circuit breaker catches).

    Returns SubscriptionUsage with source='unavailable' when data cannot be read.
    """
    return SubscriptionUsage(
        five_hour_pct=None,
        five_hour_reset_ist=None,
        weekly_pct=None,
        weekly_reset_ist=None,
        source="unavailable",
        freshness_seconds=None,
    )


# ---------------------------------------------------------------------------
# Backlog-clearance mode persistence
# ---------------------------------------------------------------------------

_BACKLOG_MODE_TABLE = "backlog_clearance_mode"


def _ensure_backlog_table(conn: sqlite3.Connection) -> None:
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {_BACKLOG_MODE_TABLE} (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            active INTEGER NOT NULL DEFAULT 0,
            mode TEXT,
            activated_at TEXT,
            queue_snapshot TEXT
        )
    """)
    conn.commit()


def get_backlog_mode(conn: sqlite3.Connection) -> dict:
    """Return current backlog clearance state."""
    _ensure_backlog_table(conn)
    row = conn.execute(
        f"SELECT active, mode, activated_at, queue_snapshot FROM {_BACKLOG_MODE_TABLE} WHERE id=1"
    ).fetchone()
    if row is None:
        return {"active": False, "mode": None, "activated_at": None, "queue_snapshot": []}
    snapshot = json.loads(row["queue_snapshot"] or "[]")
    return {
        "active": bool(row["active"]),
        "mode": row["mode"],
        "activated_at": row["activated_at"],
        "queue_snapshot": snapshot,
    }


def set_backlog_mode(conn: sqlite3.Connection, mode: str, task_ids: list) -> None:
    """Activate backlog clearance mode and persist a finite queue snapshot."""
    _ensure_backlog_table(conn)
    now = _now_ist().isoformat()
    conn.execute(f"""
        INSERT INTO {_BACKLOG_MODE_TABLE} (id, active, mode, activated_at, queue_snapshot)
        VALUES (1, 1, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET active=1, mode=?, activated_at=?, queue_snapshot=?
    """, (mode, now, json.dumps(task_ids), mode, now, json.dumps(task_ids)))
    conn.commit()


def clear_backlog_mode(conn: sqlite3.Connection) -> None:
    """Deactivate backlog clearance mode (called after weekly reset)."""
    _ensure_backlog_table(conn)
    conn.execute(
        f"UPDATE {_BACKLOG_MODE_TABLE} SET active=0, mode=NULL WHERE id=1"
    )
    conn.commit()


# ---------------------------------------------------------------------------
# Adaptive quota policy evaluation
# ---------------------------------------------------------------------------

NORMAL_DAILY_IMPL_TASKS = 3
NORMAL_DAILY_AI_REVIEWS = 1


class AdaptiveQuotaPolicy:
    """Evaluated once per pipeline run; determines effective limits."""

    def __init__(
        self,
        mode: str,
        max_daily_impl_tasks: int,
        max_daily_ai_reviews: int,
        ai_paused: bool,
        backlog_active: bool,
        stop_today: bool,
        usage: SubscriptionUsage,
    ):
        self.mode = mode
        self.max_daily_impl_tasks = max_daily_impl_tasks
        self.max_daily_ai_reviews = max_daily_ai_reviews
        self.ai_paused = ai_paused
        self.backlog_active = backlog_active
        self.stop_today = stop_today
        self.usage = usage

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "max_daily_impl_tasks": self.max_daily_impl_tasks,
            "max_daily_ai_reviews": self.max_daily_ai_reviews,
            "ai_paused": self.ai_paused,
            "backlog_active": self.backlog_active,
            "stop_today": self.stop_today,
            "usage": self.usage.to_dict(),
        }


def evaluate_adaptive_policy(
    conn: sqlite3.Connection,
    cfg: dict,
    usage: SubscriptionUsage | None = None,
) -> AdaptiveQuotaPolicy:
    """Determine effective quota policy for the current run.

    Policy priority (highest to lowest):
      1. stop-today / emergency stop / circuit breaker (checked by caller)
      2. Five-hour 70% pause → ai_paused=True
      3. Final four-hour mode (weekly reset <= 4h): backlog with expanded limits
      4. Standard 24-hour backlog clearance (weekly reset <= 24h and usage < 50%)
      5. Normal daily quota
    """
    if usage is None:
        usage = get_subscription_usage(cfg)

    base_impl = cfg.get("policies", {}).get("max_daily_impl_tasks", NORMAL_DAILY_IMPL_TASKS)
    base_review = cfg.get("policies", {}).get("max_daily_ai_reviews", NORMAL_DAILY_AI_REVIEWS)

    ai_paused = usage.five_hour_pause_active
    backlog_state = get_backlog_mode(conn)
    stop_today = is_stopped_today(cfg)

    # Expire stale stop-today flag silently
    expire_stop_today_if_stale(cfg)

    secs_to_weekly = usage.seconds_until_weekly_reset
    secs_to_reset = usage.seconds_until_five_hour_reset

    # Determine backlog mode
    if backlog_state["active"]:
        # Already activated — stays active until weekly reset
        mode = backlog_state["mode"] or "backlog_clearance"
        backlog_active = True
        max_impl = max(base_impl, NORMAL_DAILY_IMPL_TASKS)
        max_review = max(base_review, NORMAL_DAILY_AI_REVIEWS)
    elif secs_to_weekly is not None and secs_to_weekly <= 4 * 3600:
        # Final four-hour mode
        mode = "final_four_hour"
        backlog_active = True
        max_impl = max(base_impl, NORMAL_DAILY_IMPL_TASKS)
        max_review = max(base_review, NORMAL_DAILY_AI_REVIEWS)
        set_backlog_mode(conn, mode, [])
    elif (secs_to_weekly is not None and secs_to_weekly <= 24 * 3600
          and usage.weekly_pct is not None and usage.weekly_pct < 50.0):
        # Standard 24-hour backlog clearance
        mode = "weekly_backlog_clearance"
        backlog_active = True
        max_impl = max(base_impl, NORMAL_DAILY_IMPL_TASKS)
        max_review = max(base_review, NORMAL_DAILY_AI_REVIEWS)
        set_backlog_mode(conn, mode, [])
    else:
        mode = "normal"
        backlog_active = False
        max_impl = base_impl
        max_review = base_review

    return AdaptiveQuotaPolicy(
        mode=mode,
        max_daily_impl_tasks=max_impl,
        max_daily_ai_reviews=max_review,
        ai_paused=ai_paused,
        backlog_active=backlog_active,
        stop_today=stop_today,
        usage=usage,
    )


# ---------------------------------------------------------------------------
# Deferred task persistence
# ---------------------------------------------------------------------------

_DEFERRED_TABLE = "deferred_tasks"


def _ensure_deferred_table(conn: sqlite3.Connection) -> None:
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {_DEFERRED_TABLE} (
            defer_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL,
            reason TEXT NOT NULL,
            deferred_at TEXT NOT NULL,
            resume_after TEXT,
            resolved_at TEXT
        )
    """)
    conn.commit()


def defer_task(conn: sqlite3.Connection, task_id: str, reason: str,
               resume_after: datetime.datetime | None = None) -> str:
    """Record a deferred task with the exact reason. Returns defer_id."""
    import uuid
    _ensure_deferred_table(conn)
    defer_id = str(uuid.uuid4())
    now = _now_ist().isoformat()
    conn.execute(
        f"INSERT OR IGNORE INTO {_DEFERRED_TABLE} "
        "(defer_id, task_id, reason, deferred_at, resume_after) VALUES (?,?,?,?,?)",
        (defer_id, task_id, reason, now,
         resume_after.isoformat() if resume_after else None),
    )
    conn.commit()
    return defer_id


def get_deferred_tasks(conn: sqlite3.Connection) -> list:
    """Return unresolved deferred tasks."""
    _ensure_deferred_table(conn)
    rows = conn.execute(
        f"SELECT defer_id, task_id, reason, deferred_at, resume_after "
        f"FROM {_DEFERRED_TABLE} WHERE resolved_at IS NULL ORDER BY deferred_at"
    ).fetchall()
    return [dict(r) for r in rows]


def resolve_deferred(conn: sqlite3.Connection, defer_id: str) -> None:
    """Mark a deferred task as resolved (quota available, task executed)."""
    _ensure_deferred_table(conn)
    conn.execute(
        f"UPDATE {_DEFERRED_TABLE} SET resolved_at=? WHERE defer_id=?",
        (_now_ist().isoformat(), defer_id),
    )
    conn.commit()
