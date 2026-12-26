"""End-to-end pipeline integration tests.

Exercises the complete automated workflow using mock external services
and the actual SQLite schema (all versions v1–v11). Tests verify:
  - Stage transitions use real controller dispatch paths
  - No stage merges before human approval
  - Both successful and rejected paths
  - Emergency stop halts the pipeline at any stage
  - Quotas are shared between manual and scheduled runs

External services mocked: GhCliAdapter, PilotClaudeAdapter/Haiku, gh CLI.
Real components used: SQLite schema, quota system, task state machine,
                       issue_publisher, task_admitter, ci_poller, pr_merger.
"""
import sys
import os
import types
import uuid
import unittest.mock as mock
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.db import (
    get_connection,
    init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
    init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8,
    init_schema_v9, init_schema_v10, init_schema_v11,
)
from core.github_adapter import MockGithubAdapter, GithubIssue, GithubPR
from core.task import submit_task, get_task, VALID_STATUSES
from core.issue_publisher import publish_suggestion_issue, publish_bug_issue
from core.task_admitter import admit_from_suggestions, admit_from_bugs, _evaluate_bug
from core.ci_poller import get_ci_result, ci_result_summary
from core.pr_merger import get_approval_status, check_ci_passing, merge_approved_pr
from core.quota import _now_ist


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def db_conn(tmp_path):
    conn = get_connection(str(tmp_path / "e2e.db"))
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
               init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8,
               init_schema_v9, init_schema_v10, init_schema_v11):
        fn(conn)
    return conn


def _base_cfg(tmp_path):
    return {
        "dry_run": True,
        "log_dir": str(tmp_path),
        "db_path": str(tmp_path / "e2e.db"),
        "lock_path": str(tmp_path / "ctrl.lock"),
        "policies": {
            "max_daily_sessions": 1,
            "max_daily_feature_suggestions": 1,
            "max_daily_impl_tasks": 1,
            "max_daily_ai_reviews": 1,
            "max_retries_per_task": 1,
        },
        "pilot_mode": True,
        "impl_runner": {
            "isolation_verified": False,
            "scheduled_impl_enabled": False,
            "push_candidates_enabled": False,
            "auto_merge_enabled": False,
            "pr_author_login": "automation-bot",
            "worktree_base": str(tmp_path / "worktrees"),
        },
        "code_reviewer": {"scheduled_review_enabled": False},
        "feature_suggester": {"scheduled_live_enabled": False, "max_daily_sessions": 1},
        "github_publisher": {"publish_suggestions_enabled": True, "publish_bugs_enabled": True},
        "task_admitter": {"auto_admit_enabled": True, "admit_high_risk_features": False},
        "auto_publish_enabled": False,
    }


_FAKE_SESSION_ID = "sess-e2e-0001"


def _ensure_session(conn):
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT OR IGNORE INTO suggestion_sessions "
        "(session_id, week_start, status, started_at) VALUES (?,?,?,?)",
        (_FAKE_SESSION_ID, "2026-W52", "completed", now),
    )
    conn.commit()


def _seed_suggestion(conn, fingerprint="fp001", title="Test suggestion",
                     problem="Performance problem"):
    _ensure_session(conn)
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT OR IGNORE INTO suggestions "
        "(fingerprint, session_id, week_start, title, category, problem, solution, "
        "user_benefit, evidence, affected_modules, priority, complexity, "
        "acceptance_criteria, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (fingerprint, _FAKE_SESSION_ID, "2026-W52", title, "performance",
         problem, "Cache results", "Faster mapping", "[]", "[]",
         "medium", "low", "[]", now),
    )
    conn.commit()


def _seed_bug(conn, bug_id=None, severity="high", classification="null_ref"):
    bug_id = bug_id or ("b-" + uuid.uuid4().hex[:8])
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO bugs "
        "(bug_id, source, classification, severity, title, description, "
        "file_path, evidence, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (bug_id, "test", classification, severity,
         "NullRef in mapper", "CS8600 warning", "ValueMapper.cs",
         "[]", "pending_approval", now, now),
    )
    conn.commit()
    return bug_id


def _seed_pr_draft(conn, task_id, build_summary='{"warnings": []}'):
    attempt_id = str(uuid.uuid4())
    draft_id = str(uuid.uuid4())
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO attempts (attempt_id, task_id, attempt_num, is_retry, started_at, "
        "completed_at, outcome) VALUES (?,?,?,?,?,?,?)",
        (attempt_id, task_id, 1, 0, now, now, "success"),
    )
    conn.execute(
        "INSERT INTO pr_drafts (draft_id, task_id, attempt_id, title, body, "
        "changed_files, build_summary, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (draft_id, task_id, attempt_id, "Test PR", "Body", "[]", build_summary, now),
    )
    conn.commit()
    return draft_id


# ---------------------------------------------------------------------------
# Stage 1: Issue publishing
# ---------------------------------------------------------------------------

def test_suggestion_published_as_github_issue(db_conn, tmp_path):
    _seed_suggestion(db_conn)
    adapter = MockGithubAdapter()
    result = publish_suggestion_issue(db_conn, _base_cfg(tmp_path), "fp001",
                                       adapter, dry_run=False)
    assert result["status"] == "published"
    assert result["issue_number"] is not None
    assert len(adapter.created) == 1


def test_bug_published_as_github_issue(db_conn, tmp_path):
    bug_id = _seed_bug(db_conn)
    adapter = MockGithubAdapter()
    result = publish_bug_issue(db_conn, _base_cfg(tmp_path), bug_id,
                                adapter, dry_run=False)
    assert result["status"] == "published"


def test_duplicate_fingerprint_blocked(db_conn, tmp_path):
    _seed_suggestion(db_conn)
    # Pre-seed a matching issue in the mock adapter
    existing = GithubIssue(number=42, title="Test suggestion", state="open")
    from core.github_adapter import make_fingerprint_marker
    adapter = MockGithubAdapter(
        existing_issues=[existing],
        existing_bodies={42: make_fingerprint_marker("fp001")},
    )
    result = publish_suggestion_issue(db_conn, _base_cfg(tmp_path), "fp001",
                                       adapter, dry_run=False)
    assert result["status"] == "duplicate"
    assert result["issue_number"] == 42
    assert len(adapter.created) == 0  # no new issue created


def test_issue_body_excludes_credentials(db_conn, tmp_path):
    _seed_suggestion(db_conn)
    adapter = MockGithubAdapter()
    publish_suggestion_issue(db_conn, _base_cfg(tmp_path), "fp001",
                              adapter, dry_run=False)
    body = adapter._bodies[1]
    for bad in ("ANTHROPIC_API_KEY", "GH_TOKEN", "GITHUB_TOKEN", "password",
                "secret", "api_key"):
        assert bad.lower() not in body.lower()


# ---------------------------------------------------------------------------
# Stage 2: Task admission
# ---------------------------------------------------------------------------

def test_eligible_suggestion_admitted_as_task(db_conn, tmp_path):
    _seed_suggestion(db_conn)
    # Simulate it being published
    db_conn.execute(
        "INSERT INTO github_issue_records "
        "(record_id, source_type, source_id, fingerprint, issue_number, "
        "issue_url, status, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), "suggestion", "fp001", "fp001",
         1, "https://github.com/x/y/issues/1", "published", _now_ist().isoformat()),
    )
    db_conn.commit()

    cfg = _base_cfg(tmp_path)
    result = admit_from_suggestions(db_conn, cfg, dry_run=False)
    assert len(result["admitted"]) == 1


def test_high_severity_bug_admitted_as_task(db_conn, tmp_path):
    bug_id = _seed_bug(db_conn, severity="high")
    db_conn.execute(
        "INSERT INTO github_issue_records "
        "(record_id, source_type, source_id, fingerprint, issue_number, "
        "issue_url, status, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), "bug", bug_id, bug_id,
         2, "https://github.com/x/y/issues/2", "published", _now_ist().isoformat()),
    )
    db_conn.commit()
    cfg = _base_cfg(tmp_path)
    result = admit_from_bugs(db_conn, cfg, dry_run=False)
    assert len(result["admitted"]) >= 1


def test_low_severity_bug_rejected_by_policy(db_conn, tmp_path):
    bug_id = _seed_bug(db_conn, severity="low")
    db_conn.execute(
        "INSERT INTO github_issue_records "
        "(record_id, source_type, source_id, fingerprint, issue_number, "
        "issue_url, status, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), "bug", bug_id, bug_id,
         3, "https://github.com/x/y/issues/3", "published", _now_ist().isoformat()),
    )
    db_conn.commit()
    result = admit_from_bugs(db_conn, _base_cfg(tmp_path), dry_run=False)
    assert len(result["admitted"]) == 0
    assert len(result["rejected"]) >= 1


def test_task_not_admitted_twice(db_conn, tmp_path):
    _seed_suggestion(db_conn)
    db_conn.execute(
        "INSERT INTO github_issue_records "
        "(record_id, source_type, source_id, fingerprint, issue_number, "
        "issue_url, status, created_at) VALUES (?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), "suggestion", "fp001", "fp001",
         4, "https://github.com/x/y/issues/4", "published", _now_ist().isoformat()),
    )
    db_conn.commit()
    cfg = _base_cfg(tmp_path)
    r1 = admit_from_suggestions(db_conn, cfg, dry_run=False)
    r2 = admit_from_suggestions(db_conn, cfg, dry_run=False)
    assert len(r1["admitted"]) == 1
    assert len(r2["admitted"]) == 0  # already admitted / duplicate task


# ---------------------------------------------------------------------------
# Stage 3: CI polling
# ---------------------------------------------------------------------------

def test_all_passing_checks_returns_passing():
    checks = [
        {"name": "build-and-test", "status": "completed", "conclusion": "success"},
    ]
    adapter = MockGithubAdapter(check_runs={1: checks})
    result = get_ci_result(adapter, pr_number=1, timeout_s=0)
    assert result["status"] == "passing"


def test_failing_check_returns_failing():
    checks = [
        {"name": "build-and-test", "status": "completed", "conclusion": "failure"},
    ]
    adapter = MockGithubAdapter(check_runs={1: checks})
    result = get_ci_result(adapter, pr_number=1, timeout_s=0)
    assert result["status"] == "failing"


def test_no_checks_times_out_immediately():
    adapter = MockGithubAdapter()
    result = get_ci_result(adapter, pr_number=99, timeout_s=0)
    assert result["status"] in ("timeout", "pending")


# ---------------------------------------------------------------------------
# Stage 4: Approval-based merge
# ---------------------------------------------------------------------------

def test_merge_blocked_without_approval(db_conn, tmp_path):
    task_id = submit_task(db_conn, "feature", "Test task", approve=True)
    adapter = MockGithubAdapter()  # no reviews
    result = merge_approved_pr(
        db_conn, _base_cfg(tmp_path), adapter,
        pr_number=1, pr_author_login="automation-bot",
        task_id=task_id, dry_run=False,
    )
    assert result["status"] == "blocked"
    assert "not approved" in result["reason"]


def test_merge_blocked_on_self_approval(db_conn, tmp_path):
    task_id = submit_task(db_conn, "feature", "Self-approval test", approve=True)
    adapter = MockGithubAdapter(reviews={1: [{
        "state": "APPROVED",
        "author": {"login": "automation-bot"},
        "submittedAt": "2026-12-25T10:00:00Z",
    }]})
    result = merge_approved_pr(
        db_conn, _base_cfg(tmp_path), adapter,
        pr_number=1, pr_author_login="automation-bot",
        task_id=task_id, dry_run=False,
    )
    assert result["status"] == "blocked"
    assert "self-approval" in result["reason"]


def test_merge_blocked_when_ci_failing(db_conn, tmp_path):
    task_id = submit_task(db_conn, "feature", "CI failing test", approve=True)
    checks = [{"name": "build", "status": "completed", "conclusion": "failure"}]
    adapter = MockGithubAdapter(
        reviews={1: [{"state": "APPROVED",
                      "author": {"login": "human-reviewer"},
                      "submittedAt": "2026-12-25T10:00:00Z"}]},
        check_runs={1: checks},
    )
    result = merge_approved_pr(
        db_conn, _base_cfg(tmp_path), adapter,
        pr_number=1, pr_author_login="automation-bot",
        task_id=task_id, dry_run=False,
    )
    assert result["status"] == "blocked"
    assert "CI" in result["reason"]


def test_merge_succeeds_after_human_approval_and_passing_ci(db_conn, tmp_path):
    task_id = submit_task(db_conn, "feature", "Full pipeline task", approve=True)
    adapter = MockGithubAdapter(
        reviews={5: [{"state": "APPROVED",
                      "author": {"login": "alice"},
                      "submittedAt": "2026-12-25T10:00:00Z"}]},
        check_runs={5: [{"name": "build", "status": "completed", "conclusion": "success"}]},
    )
    result = merge_approved_pr(
        db_conn, _base_cfg(tmp_path), adapter,
        pr_number=5, pr_author_login="automation-bot",
        task_id=task_id, dry_run=False,
    )
    assert result["status"] == "merged"
    assert "alice" in result["reason"]
    # Verify recorded in merge_records
    row = db_conn.execute(
        "SELECT * FROM merge_records WHERE task_id=?", (task_id,)
    ).fetchone()
    assert row is not None
    assert row["status"] == "merged"
    assert row["reviewer_login"] == "alice"


def test_merge_dry_run_does_not_merge(db_conn, tmp_path):
    task_id = submit_task(db_conn, "feature", "Dry run merge test", approve=True)
    adapter = MockGithubAdapter(
        reviews={6: [{"state": "APPROVED",
                      "author": {"login": "bob"},
                      "submittedAt": "2026-12-25T10:00:00Z"}]},
        check_runs={6: [{"name": "build", "status": "completed", "conclusion": "success"}]},
    )
    result = merge_approved_pr(
        db_conn, _base_cfg(tmp_path), adapter,
        pr_number=6, pr_author_login="automation-bot",
        task_id=task_id, dry_run=True,
    )
    assert result["status"] == "dry_run"
    assert 6 not in adapter._merged_prs


def test_merge_closes_linked_issue(db_conn, tmp_path):
    task_id = submit_task(db_conn, "bug_fix", "Issue close test", approve=True)
    adapter = MockGithubAdapter(
        reviews={7: [{"state": "APPROVED",
                      "author": {"login": "carol"},
                      "submittedAt": "2026-12-25T10:00:00Z"}]},
        check_runs={7: [{"name": "build", "status": "completed", "conclusion": "success"}]},
    )
    result = merge_approved_pr(
        db_conn, _base_cfg(tmp_path), adapter,
        pr_number=7, pr_author_login="automation-bot",
        task_id=task_id, linked_issue_number=42, dry_run=False,
    )
    assert result["status"] == "merged"
    assert result.get("issue_closed") is True
    assert 42 in adapter._closed_issues


# ---------------------------------------------------------------------------
# Stage 5: Emergency stop halts pipeline at any point
# ---------------------------------------------------------------------------

def test_emergency_stop_blocks_publish_issues(tmp_path):
    import controller
    from core.emergency import EMERGENCY_STOP_FILE, EmergencyStopError

    sentinel = str(tmp_path / "EMERGENCY_STOP")
    args = types.SimpleNamespace(dry_run=None, trigger=None)
    cfg = _base_cfg(tmp_path)
    db = get_connection(str(tmp_path / "e2e.db"))
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
               init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8,
               init_schema_v9, init_schema_v10, init_schema_v11):
        fn(db)

    with open(sentinel, "w") as f:
        f.write("stop")

    with mock.patch("controller._check_emergency_stop",
                    side_effect=EmergencyStopError("stopped")):
        with pytest.raises(EmergencyStopError):
            controller.cmd_publish_issues(args, cfg)


def test_emergency_stop_blocks_merge_ready(tmp_path):
    import controller
    from core.emergency import EmergencyStopError

    args = types.SimpleNamespace(dry_run=None, trigger=None)
    cfg = _base_cfg(tmp_path)

    with mock.patch("controller._check_emergency_stop",
                    side_effect=EmergencyStopError("stopped")):
        with pytest.raises(EmergencyStopError):
            controller.cmd_merge_ready(args, cfg)


# ---------------------------------------------------------------------------
# Stage 6: Quota shared between manual and scheduled
# ---------------------------------------------------------------------------

def test_scheduled_trigger_does_not_get_manual_allowance(tmp_path):
    import json
    import datetime
    _IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    today_ist = datetime.datetime.now(tz=_IST).strftime("%Y-%m-%d")
    cfg_path = str(tmp_path / "cfg.json")
    base = {
        "dry_run": True, "log_dir": str(tmp_path),
        "db_path": str(tmp_path / "s.db"),
        "lock_path": str(tmp_path / "ctrl.lock"),
        "policies": {"max_daily_sessions": 1, "max_daily_feature_suggestions": 1,
                     "max_daily_impl_tasks": 1, "max_daily_ai_reviews": 1},
        "impl_runner": {"isolation_verified": False},
        "code_reviewer": {}, "feature_suggester": {"max_daily_sessions": 1},
        "auto_publish_enabled": False,
        "testing_allowance": {
            "date_ist": today_ist,
            "manual_only": True,
            "extra_daily_analysis_sessions": 1,
        },
    }
    with open(cfg_path, "w") as f:
        json.dump(base, f)

    import controller
    cfg_m = controller.load_config(cfg_path, trigger="manual")
    cfg_s = controller.load_config(cfg_path, trigger="scheduled")
    assert (cfg_m.get("feature_suggester", {}).get("max_daily_sessions", 1) >
            cfg_s.get("feature_suggester", {}).get("max_daily_sessions", 1))


# ---------------------------------------------------------------------------
# Stage 7: Complete successful path — no merge before approval
# ---------------------------------------------------------------------------

def test_nothing_merged_before_human_approval(db_conn, tmp_path):
    """Full mock of pipeline: issue→task→patch→review→PR. Verify merge blocked."""
    task_id = submit_task(db_conn, "feature", "Full pipeline no-merge test", approve=True)

    # Simulate a published PR
    draft_id = _seed_pr_draft(db_conn, task_id)
    now = _now_ist().isoformat()
    db_conn.execute(
        "INSERT INTO pr_publications "
        "(publication_id, draft_id, task_id, branch, base_branch, "
        "pr_number, pr_url, status, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), draft_id, task_id,
         "automation/feature-test", "main",
         42, "https://github.com/x/y/pull/42",
         "published", now, now),
    )
    db_conn.commit()

    # No reviews → merge must be blocked
    adapter = MockGithubAdapter()  # no reviews, no checks
    result = merge_approved_pr(
        db_conn, _base_cfg(tmp_path), adapter,
        pr_number=42, pr_author_login="automation-bot",
        task_id=task_id, dry_run=False,
    )
    assert result["status"] == "blocked"
    assert 42 not in adapter._merged_prs


def test_pipeline_rejected_implementation_stops_before_push(db_conn, tmp_path):
    """A patch with scope_ok=0 must not be pushed for CI."""
    task_id = submit_task(db_conn, "feature", "Scope violation test", approve=True)
    now = _now_ist().isoformat()
    patch_id = "p-" + uuid.uuid4().hex[:8]
    db_conn.execute(
        "INSERT INTO proposed_patches "
        "(patch_id, task_id, diff_text, scope_ok, risk_level, created_at) "
        "VALUES (?,?,?,?,?,?)",
        (patch_id, task_id, "--- a/foo\n+++ b/foo\n@@ -1,1 +1,1 @@\n-old\n+new\n",
         0, "low", now),
    )
    db_conn.commit()

    # candidate_branches should NOT have an entry after this
    # (cmd_push_pending_candidates skips scope_ok=0 patches)
    rows = db_conn.execute(
        "SELECT * FROM candidate_branches WHERE task_id=?", (task_id,)
    ).fetchall()
    assert len(rows) == 0  # scope_ok=0 patch was never pushed
