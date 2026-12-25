"""Quota enforcement and IST date helpers."""
import datetime
import sqlite3

_IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

VALID_TASK_TYPES = {"feature", "bug_fix", "review"}


class QuotaExceeded(Exception):
    pass


def _now_ist() -> datetime.datetime:
    return datetime.datetime.now(tz=_IST)


def ist_date_str() -> str:
    return _now_ist().strftime("%Y-%m-%d")


def ist_week_start_str() -> str:
    now = _now_ist()
    week_start = now.date() - datetime.timedelta(days=now.weekday())
    return week_start.strftime("%Y-%m-%d")


def check_quota(conn: sqlite3.Connection, task_type: str, risk_level: str, policies: dict) -> None:
    """Raise QuotaExceeded if running this task would exceed a policy limit."""
    date_str = ist_date_str()
    week_str = ist_week_start_str()

    if task_type == "review":
        if risk_level != "high":
            raise QuotaExceeded("AI review is only available for high-risk tasks")
        count = conn.execute(
            "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_review'",
            (date_str,),
        ).fetchone()[0]
        if count >= policies["max_daily_ai_reviews"]:
            raise QuotaExceeded(
                f"daily_review limit reached ({count}/{policies['max_daily_ai_reviews']})"
            )
        return  # reviews don't consume daily_impl slot

    if task_type in ("feature", "bug_fix"):
        # Both feature implementation and bug fix tasks share the daily_impl quota.
        # Feature suggestion quotas (daily_feature, daily_analysis) are enforced
        # separately in feature_suggester.py and are NOT applied here.
        count = conn.execute(
            "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_impl'",
            (date_str,),
        ).fetchone()[0]
        if count >= policies["max_daily_impl_tasks"]:
            raise QuotaExceeded(
                f"daily_impl limit reached ({count}/{policies['max_daily_impl_tasks']})"
            )


def reserve_slot(conn: sqlite3.Connection, task_id: str, task_type: str, policies: dict) -> None:
    """Insert quota_log rows to claim a slot. Must be called only after check_quota passes."""
    date_str = ist_date_str()
    week_str = ist_week_start_str()
    now_str = _now_ist().isoformat()

    if task_type in ("feature", "bug_fix"):
        # Reserve a daily_impl slot only; feature suggestion quotas are reserved
        # separately in feature_suggester.py via daily_feature / daily_analysis counters.
        conn.execute(
            "INSERT INTO quota_log (date_ist, week_start, counter_type, task_id, recorded_at) "
            "VALUES (?,?,?,?,?)",
            (date_str, week_str, "daily_impl", task_id, now_str),
        )

    if task_type == "review":
        conn.execute(
            "INSERT INTO quota_log (date_ist, week_start, counter_type, task_id, recorded_at) "
            "VALUES (?,?,?,?,?)",
            (date_str, week_str, "daily_review", task_id, now_str),
        )

    conn.commit()


def get_quota_status(conn: sqlite3.Connection, policies: dict) -> dict:
    date_str = ist_date_str()
    week_str = ist_week_start_str()

    daily_impl = conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_impl'",
        (date_str,),
    ).fetchone()[0]
    daily_feature = conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_feature'",
        (date_str,),
    ).fetchone()[0]
    daily_analysis = conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_analysis'",
        (date_str,),
    ).fetchone()[0]
    daily_review = conn.execute(
        "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_review'",
        (date_str,),
    ).fetchone()[0]

    return {
        "date_ist": date_str,
        "week_start_ist": week_str,
        "daily_impl": f"{daily_impl}/{policies['max_daily_impl_tasks']}",
        "daily_feature": f"{daily_feature}/{policies.get('max_daily_feature_suggestions', 1)}",
        "daily_analysis": f"{daily_analysis}/{policies.get('max_daily_sessions', 1)}",
        "daily_review": f"{daily_review}/{policies['max_daily_ai_reviews']}",
    }
