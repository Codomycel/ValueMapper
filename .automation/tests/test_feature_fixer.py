"""Tests for feature_fixer.run_feature_fix."""
import json
import pytest

from core.db import init_schema, init_schema_v2, init_schema_v3, init_schema_v4, get_connection
from core import suggestion_store, task as task_mod
from core.claude_adapter import MockClaudeAdapter
from core.build_runner import MockBuildAdapter, BuildResult
import feature_fixer


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def full_conn(tmp_path):
    conn = get_connection(str(tmp_path / "ff.db"))
    init_schema(conn)
    init_schema_v2(conn)
    init_schema_v3(conn)
    init_schema_v4(conn)
    yield conn
    conn.close()


@pytest.fixture
def cfg(tmp_path):
    import os
    logs = str(tmp_path / "logs")
    os.makedirs(logs, exist_ok=True)
    lock = str(tmp_path / "ctrl.lock")
    return {
        "dry_run": True,
        "lock_path": lock,
        "log_dir": logs,
        "policies": {"max_daily_impl_tasks": 3, "timezone": "Asia/Kolkata"},
        "circuit_breaker": {"max_consecutive_failures": 3, "rate_limit_error_patterns": ["rate limit"]},
        "risk_classification": {
            "high_risk_paths": ["ValueMapper/ValueMapperCore/", ".github/workflows/"],
            "high_risk_task_types": ["refactor", "dependency_change"],
        },
        "feature_impl": {
            "complexity_block_level": "high",
            "min_problem_chars": 20,
            "min_solution_chars": 20,
        },
        "impl_runner": {
            "model": "claude-sonnet",
            "max_turns": 6,
            "timeout_seconds": 300,
            "max_attempts_per_task": 2,
            "isolation_verified": False,
            "worktree_base": str(tmp_path / "worktrees"),
            "branch_prefix": "automation/fix-",
            "branch_prefixes": {"bug_fix": "automation/fix-", "feature": "automation/feature-"},
            "allowed_impl_paths": ["ValueMapper/ValueMapperCore/", "ValueMapper/UnitTestXUnitNet6/"],
            "protected_paths": [".github/", ".automation/", "install.cmd"],
        },
    }


def _insert_session(conn, session_id="sess1"):
    conn.execute(
        "INSERT INTO suggestion_sessions (session_id, week_start, status, started_at) "
        "VALUES (?,'2026-12-22','completed','2026-12-22T00:00:00+05:30')",
        (session_id,),
    )
    conn.commit()


def _insert_suggestion(conn, fingerprint="fp01", status="implementation_approved",
                       complexity="low", problem="A real problem here with enough detail",
                       solution="A concrete solution here with enough detail",
                       acceptance_criteria=None,
                       affected_modules=None,
                       category="performance"):
    ac = json.dumps(acceptance_criteria if acceptance_criteria is not None else ["criterion one"])
    am = json.dumps(affected_modules if affected_modules is not None else ["ValueMapper/ValueMapperCore/"])
    conn.execute(
        "INSERT INTO suggestions "
        "(fingerprint, session_id, week_start, title, category, problem, solution, "
        "user_benefit, evidence, affected_modules, priority, complexity, "
        "acceptance_criteria, status, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            fingerprint, "sess1", "2026-12-22", f"Feature {fingerprint}", category,
            problem, solution, "Better UX",
            json.dumps(["evidence line"]), am,
            "medium", complexity, ac, status,
            "2026-12-22T00:00:00+05:30",
        ),
    )
    conn.commit()


# ── Blocked states ─────────────────────────────────────────────────────────────

def test_not_implementation_approved_returns_blocked(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, status="published")
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "blocked"
    assert "published" in result["error"]


def test_suggestion_not_found_returns_blocked(full_conn, cfg):
    result = feature_fixer.run_feature_fix(full_conn, cfg, "nope")
    assert result["status"] == "blocked"


def test_high_complexity_returns_blocked(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, complexity="high")
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "blocked"
    assert "high" in result["error"]


def test_missing_acceptance_criteria_returns_blocked(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, acceptance_criteria=[])
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "blocked"
    assert "acceptance criteria" in result["error"]


def test_vague_problem_returns_blocked(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, problem="Too short")
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "blocked"
    assert "vague" in result["error"]


def test_vague_solution_returns_blocked(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, solution="Too short")
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "blocked"
    assert "vague" in result["error"]


# ── Task creation ─────────────────────────────────────────────────────────────

def test_no_task_creates_pending_task(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn)
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "pending_approval"
    task_id = result["task_id"]
    task = task_mod.get_task(full_conn, task_id)
    assert task["task_type"] == "feature"
    assert task["status"] == "pending"


def test_task_creation_links_suggestion(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn)
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    task_id = result["task_id"]
    assert suggestion_store.get_suggestion_task(full_conn, "fp01") == task_id


def test_task_creation_idempotent_duplicate_task(full_conn, cfg):
    """If DuplicateTask raised, same task_id is linked idempotently."""
    _insert_session(full_conn)
    _insert_suggestion(full_conn)
    # Pre-create the task so submit_task raises DuplicateTask
    task_id = task_mod.submit_task(full_conn, "feature", "Feature fp01", risk_level="low")
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "pending_approval"
    assert result["task_id"] == task_id
    assert suggestion_store.get_suggestion_task(full_conn, "fp01") == task_id


# ── Risk classification ───────────────────────────────────────────────────────

def test_security_category_uses_high_risk(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, category="security",
                       affected_modules=["ValueMapper/ValueMapperCore/"])
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "pending_approval"
    task = task_mod.get_task(full_conn, result["task_id"])
    assert task["risk_level"] == "high"


def test_high_risk_path_module_uses_high_risk(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, category="performance",
                       affected_modules=[".github/workflows/"])
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "pending_approval"
    task = task_mod.get_task(full_conn, result["task_id"])
    assert task["risk_level"] == "high"


def test_low_risk_path_uses_low_risk(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn, category="performance",
                       affected_modules=["ValueMapper/UnitTestXUnitNet6/"])
    result = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result["status"] == "pending_approval"
    task = task_mod.get_task(full_conn, result["task_id"])
    assert task["risk_level"] == "low"


# ── Existing task states ──────────────────────────────────────────────────────

def test_existing_pending_task_returns_blocked(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn)
    result1 = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    task_id = result1["task_id"]
    # Task is pending — second call must still block
    result2 = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result2["status"] == "blocked"
    assert "pending" in result2["error"]


def test_existing_succeeded_task_returns_blocked(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn)
    result1 = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    task_id = result1["task_id"]
    task_mod.update_task_status(full_conn, task_id, "approved")
    task_mod.update_task_status(full_conn, task_id, "running")
    task_mod.update_task_status(full_conn, task_id, "succeeded")
    result2 = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    assert result2["status"] == "blocked"


# ── impl_runner delegation ────────────────────────────────────────────────────

def test_approved_task_calls_impl_runner_returns_dry_run(full_conn, cfg):
    _insert_session(full_conn)
    _insert_suggestion(full_conn)
    result1 = feature_fixer.run_feature_fix(full_conn, cfg, "fp01")
    task_id = result1["task_id"]
    task_mod.approve_task(full_conn, task_id)
    # dry_run=True → impl_runner returns dry_run
    result2 = feature_fixer.run_feature_fix(full_conn, cfg, "fp01",
                                              claude_adapter=MockClaudeAdapter(),
                                              dry_run=True)
    assert result2["status"] == "dry_run"
    assert result2["task_id"] == task_id
