"""Tests for core/patch_validator.py — all using mocks, no live dotnet or git."""
import json
import os
import sqlite3
import sys
import unittest
from unittest.mock import patch, MagicMock

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from core.db import (
    get_connection, init_schema, init_schema_v2, init_schema_v3,
    init_schema_v4, init_schema_v5, init_schema_v6, init_schema_v7,
    init_schema_v8, init_schema_v9,
)
from core.quota import _now_ist


_DIFF_TEXT = (
    "diff --git a/ValueMapper/ValueMapperCore/ValueMapper.cs b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "--- a/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "+++ b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "@@ -137,1 +137,1 @@\n"
    "-            mapFunc(source, dest, ignoredProperties);\n"
    "+            mapFunc(source, dest, ignoredProperties!);\n"
)


def _make_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
               init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8, init_schema_v9):
        fn(conn)
    return conn


def _make_cfg() -> dict:
    return {
        "dry_run": True,
        "log_dir": os.path.join(os.path.dirname(_HERE), ".automation", "runtime", "logs"),
        "impl_runner": {
            "worktree_base": "../ValueMapper-Automation-Worktrees",
        },
    }


def _insert_task(conn, task_id: str, status: str = "patch_proposed") -> None:
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO tasks (task_id, title, task_type, risk_level, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (task_id, "Fix nullable warnings", "bug_fix", "high", status, now, now),
    )
    conn.commit()


def _insert_patch(conn, patch_id: str, task_id: str, scope_ok: int = 1) -> None:
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO proposed_patches "
        "(patch_id, task_id, diff_text, scope_ok, risk_level, scope_violations, scope_protected, meta_json, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (patch_id, task_id, _DIFF_TEXT, scope_ok, "high", "[]", "[]", "{}", now),
    )
    conn.commit()


class TestPatchValidatorBlocked(unittest.TestCase):
    def test_blocked_without_human_approved(self):
        from core.patch_validator import run_patch_validator
        conn = _make_conn()
        result = run_patch_validator(conn, _make_cfg(), "some-patch-id", human_approved=False)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("human-approved", result["error"])

    def test_blocked_patch_not_found(self):
        from core.patch_validator import run_patch_validator
        conn = _make_conn()
        result = run_patch_validator(conn, _make_cfg(), "nonexistent-patch-id", human_approved=True)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("not found", result["error"])

    def test_blocked_scope_violation(self):
        from core.patch_validator import run_patch_validator
        conn = _make_conn()
        task_id = "task-scope-viol"
        patch_id = "patch-scope-viol"
        _insert_task(conn, task_id)
        _insert_patch(conn, patch_id, task_id, scope_ok=0)
        result = run_patch_validator(conn, _make_cfg(), patch_id, task_id=task_id, human_approved=True)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("scope violations", result["error"])

    def test_blocked_wrong_task_status(self):
        from core.patch_validator import run_patch_validator
        conn = _make_conn()
        task_id = "task-wrong-status"
        patch_id = "patch-wrong-status"
        _insert_task(conn, task_id, status="approved")
        _insert_patch(conn, patch_id, task_id)
        result = run_patch_validator(conn, _make_cfg(), patch_id, task_id=task_id, human_approved=True)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("approved", result["error"])


class TestPatchValidatorWarnings(unittest.TestCase):
    def _run_with_mocks(self, baseline_warnings, post_warnings, build_ok=True, tests_ok=True):
        from core.patch_validator import run_patch_validator
        conn = _make_conn()
        task_id = "task-warn-test"
        patch_id = "patch-warn-test"
        _insert_task(conn, task_id)
        _insert_patch(conn, patch_id, task_id)

        with patch("core.patch_validator._resolve_worktree_base", return_value="/tmp/wt"), \
             patch("core.patch_validator.os.path.isdir", return_value=True), \
             patch("core.patch_validator.os.path.exists", return_value=False), \
             patch("core.patch_validator.os.makedirs"), \
             patch("core.patch_validator._run") as mock_run, \
             patch("core.patch_validator._apply_patch", return_value=(True, "")), \
             patch("core.patch_validator._commit_patch", return_value=(True, "")), \
             patch("core.patch_validator._run_dotnet_build") as mock_build, \
             patch("core.patch_validator._run_dotnet_test") as mock_test, \
             patch("core.patch_validator.ControllerLock") as mock_lock, \
             patch("core.patch_validator.StructuredLogger"):

            # git worktree add + git rev-parse HEAD
            mock_run.return_value = (0, "abc123\n", "")
            mock_lock.return_value.__enter__ = lambda s: s
            mock_lock.return_value.__exit__ = MagicMock(return_value=False)
            # baseline build then post build
            mock_build.side_effect = [
                (True, baseline_warnings),
                (build_ok, post_warnings),
            ]
            mock_test.return_value = (tests_ok, 25, 25)

            result = run_patch_validator(
                conn, _make_cfg(), patch_id, task_id=task_id, human_approved=True
            )
        return result

    def test_warning_regression_blocks_pr_draft(self):
        """New compiler warnings introduced by the patch must block PR draft creation."""
        baseline = ["ValueMapper.cs(100,1): warning CS8600: ..."]
        post = baseline + ["ValueMapper.cs(137,1): warning CS8604: Possible null reference argument."]
        result = self._run_with_mocks(baseline, post)
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["draft_id"])
        self.assertEqual(len(result["new_warnings"]), 1)
        self.assertIn("CS8604", result["new_warnings"][0])
        self.assertIn("Warning regression", result["error"])

    def test_resolved_warnings_do_not_block(self):
        """Warnings resolved by the patch are reported and do not block validation."""
        baseline = [
            "ValueMapper.cs(100,1): warning CS8600: ...",
            "ValueMapper.cs(137,1): warning CS8604: Possible null reference argument.",
        ]
        post = ["ValueMapper.cs(100,1): warning CS8600: ..."]
        result = self._run_with_mocks(baseline, post)
        self.assertEqual(result["status"], "validated")
        self.assertEqual(len(result["new_warnings"]), 0)
        self.assertEqual(len(result["resolved_warnings"]), 1)
        self.assertIn("CS8604", result["resolved_warnings"][0])


if __name__ == "__main__":
    unittest.main()
