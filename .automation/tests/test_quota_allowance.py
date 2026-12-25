"""Tests for the date-gated testing_allowance block in load_config()."""
import os
import sqlite3
import unittest

import sys
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from core.db import (
    init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
    init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8, init_schema_v9,
)


def _make_config(date_ist: str, extra_impl=1, extra_reviews=1,
                 extra_sessions=1, manual_only=True) -> dict:
    return {
        "testing_allowance": {
            "date_ist": date_ist,
            "manual_only": manual_only,
            "extra_daily_impl_tasks": extra_impl,
            "extra_daily_ai_reviews": extra_reviews,
            "extra_daily_analysis_sessions": extra_sessions,
        },
        "policies": {
            "max_daily_impl_tasks": 1,
            "max_daily_ai_reviews": 1,
            "max_daily_feature_suggestions": 1,
        },
        "feature_suggester": {
            "max_daily_sessions": 1,
            "max_suggestions_per_session": 1,
        },
        "pilot_mode": False,
        "dry_run": True,
        "db_path": ":memory:",
        "lock_path": "/tmp/test.lock",
        "log_dir": "/tmp/testlogs",
        "scheduling": {},
    }


def _apply_allowance(cfg: dict, today: str, trigger: str = "manual") -> dict:
    """Replicate load_config() allowance logic without file I/O."""
    ta = cfg.get("testing_allowance", {})
    allowance_applies = (
        ta
        and ta.get("date_ist") == today
        and (not ta.get("manual_only", False) or trigger == "manual")
    )
    if allowance_applies:
        p = cfg["policies"]
        p["max_daily_impl_tasks"] = p.get("max_daily_impl_tasks", 1) + ta.get("extra_daily_impl_tasks", 0)
        p["max_daily_ai_reviews"] = p.get("max_daily_ai_reviews", 1) + ta.get("extra_daily_ai_reviews", 0)
        # Only inference sessions (Haiku calls) are bumped; saved suggestions stay at 1/session.
        fs = cfg.setdefault("feature_suggester", {})
        fs["max_daily_sessions"] = fs.get("max_daily_sessions", 1) + ta.get("extra_daily_analysis_sessions", 0)
    return cfg


def _make_conn():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
               init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8, init_schema_v9):
        fn(conn)
    return conn


class TestAllowanceActive(unittest.TestCase):
    def test_allowance_active_on_matching_date(self):
        today = "2026-12-25"
        cfg = _make_config(date_ist=today)
        cfg = _apply_allowance(cfg, today, trigger="manual")
        self.assertEqual(cfg["policies"]["max_daily_impl_tasks"], 2)
        self.assertEqual(cfg["policies"]["max_daily_ai_reviews"], 2)
        # max_daily_feature_suggestions (scheduled policy) is NOT bumped
        self.assertEqual(cfg["policies"]["max_daily_feature_suggestions"], 1)
        # max_daily_sessions (Haiku inference cap) IS bumped → 2 analysis sessions today
        self.assertEqual(cfg["feature_suggester"]["max_daily_sessions"], 2)
        # max_suggestions_per_session stays at 1 (only 1 suggestion saved per session)
        self.assertEqual(cfg["feature_suggester"]["max_suggestions_per_session"], 1)

    def test_allowance_inactive_on_different_date(self):
        cfg = _make_config(date_ist="2026-12-25")
        cfg = _apply_allowance(cfg, "2026-12-26")
        self.assertEqual(cfg["policies"]["max_daily_impl_tasks"], 1)
        self.assertEqual(cfg["policies"]["max_daily_ai_reviews"], 1)
        self.assertEqual(cfg["feature_suggester"]["max_daily_sessions"], 1)

    def test_allowance_inactive_when_no_block(self):
        cfg = {
            "policies": {"max_daily_impl_tasks": 1, "max_daily_ai_reviews": 1},
            "feature_suggester": {"max_daily_sessions": 1},
        }
        cfg = _apply_allowance(cfg, "2026-12-25")
        self.assertEqual(cfg["policies"]["max_daily_impl_tasks"], 1)

    def test_manual_only_blocks_scheduled_trigger(self):
        """manual_only=true: scheduled runs must not receive the extra quota."""
        today = "2026-12-25"
        cfg = _make_config(date_ist=today, manual_only=True)
        cfg = _apply_allowance(cfg, today, trigger="scheduled")
        # Scheduled trigger — allowance must NOT apply
        self.assertEqual(cfg["policies"]["max_daily_impl_tasks"], 1)
        self.assertEqual(cfg["feature_suggester"]["max_daily_sessions"], 1)

    def test_allowance_does_not_affect_history(self):
        """Allowance only bumps in-memory policy limits; quota_log rows are not touched."""
        conn = _make_conn()
        conn.execute(
            "INSERT INTO quota_log (date_ist, week_start, counter_type, task_id, recorded_at) "
            "VALUES (?,?,?,?,?)",
            ("2026-12-25", "2026-12-21", "daily_impl", "task-aaa", "2026-12-25T10:00:00"),
        )
        conn.commit()
        today = "2026-12-25"
        cfg = _make_config(date_ist=today)
        cfg = _apply_allowance(cfg, today)
        count = conn.execute(
            "SELECT COUNT(*) FROM quota_log WHERE counter_type='daily_impl'"
        ).fetchone()[0]
        self.assertEqual(count, 1)
        conn.close()

    def test_allowance_allows_second_impl_invocation(self):
        """With allowance active, max_daily_impl_tasks=2 so quota check passes for a second slot."""
        from core.quota import check_quota, reserve_slot
        conn = _make_conn()
        today = "2026-12-25"
        cfg = _make_config(date_ist=today)
        cfg = _apply_allowance(cfg, today, trigger="manual")
        policies = cfg["policies"]
        self.assertEqual(policies["max_daily_impl_tasks"], 2)
        reserve_slot(conn, "task-001", "bug_fix", policies)
        try:
            check_quota(conn, "bug_fix", "high", policies)
        except Exception as e:
            self.fail(f"check_quota raised after first slot with allowance=2: {e}")
        conn.close()


if __name__ == "__main__":
    unittest.main()
