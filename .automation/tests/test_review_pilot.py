"""Targeted tests for the supervised review-pilot code review flow.

All tests use a mock adapter — no live inference is invoked.
Tests cover: warning gate, quota enforcement, task status transition,
review record persistence, emergency stop, circuit breaker, parse failure,
and invocation failure.
"""
import json
import os
import sqlite3

import pytest

from core import claude_adapter as ca
from core import review_pilot as rp
from core.db import (
    get_connection, init_schema, init_schema_v2, init_schema_v3,
    init_schema_v4, init_schema_v5, init_schema_v6, init_schema_v7,
    init_schema_v8, init_schema_v9,
)
from core.emergency import EMERGENCY_STOP_FILE
from core.quota import ist_date_str, ist_week_start_str, _now_ist
from core.task import submit_task, get_task, VALID_STATUSES
from core import review_store


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture()
def db(tmp_path):
    p = tmp_path / "state.db"
    conn = get_connection(str(p))
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
               init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8,
               init_schema_v9):
        fn(conn)
    return conn


@pytest.fixture()
def cfg(tmp_path, db):
    lock = tmp_path / "ctrl.lock"
    logs = tmp_path / "logs"
    logs.mkdir()
    return {
        "dry_run": True,
        "db_path": str(tmp_path / "state.db"),
        "lock_path": str(lock),
        "log_dir": str(logs),
        "policies": {
            "max_daily_impl_tasks": 1,
            "max_daily_ai_reviews": 1,
            "max_daily_feature_suggestions": 1,
        },
        "impl_runner": {
            "isolation_verified": False,
        },
    }


SAMPLE_DIFF = (
    "diff --git a/ValueMapper/ValueMapperCore/ValueMapper.cs "
    "b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "--- a/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "+++ b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "@@ -122,1 +122,1 @@\n"
    "-        ISet<string> ignoredProperties = null\n"
    "+        ISet<string>? ignoredProperties = null\n"
)

PASSED_JSON = json.dumps({
    "result": "passed",
    "summary": "Nullable annotations are correct. No issues found.",
    "findings": [],
})

CHANGES_JSON = json.dumps({
    "result": "changes_required",
    "summary": "New CS8604 warnings require resolution.",
    "findings": [
        {
            "severity": "major",
            "file": "ValueMapper/ValueMapperCore/ValueMapper.cs",
            "line": 137,
            "description": "Possible null reference argument for 'method'",
            "evidence": "CS8604 at line 137",
            "recommendation": "Add null guard before Expression.Call",
        }
    ],
})


@pytest.fixture()
def patch_proposed_task(db, cfg):
    """Submit a bug_fix task and seed a proposed_patches row."""
    task_id = submit_task(
        db, "bug_fix",
        "Fix CS8625/CS8600 nullable annotations",
        risk_level="high",
        approve=True,
    )
    # Transition to patch_proposed
    from core.task import update_task_status
    update_task_status(db, task_id, "patch_proposed")

    # Insert a proposed patch
    import uuid
    from core.quota import _now_ist
    patch_id = str(uuid.uuid4())
    db.execute(
        "INSERT INTO proposed_patches "
        "(patch_id, task_id, diff_text, scope_ok, risk_level, "
        "scope_violations, scope_protected, meta_json, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (patch_id, task_id, SAMPLE_DIFF, 1, "high", "[]", "[]", "{}", _now_ist().isoformat()),
    )
    db.commit()
    return task_id, patch_id


def _adapter(response=PASSED_JSON):
    """Mock adapter returning the given response text."""
    class _MockReview:
        def __init__(self):
            self.calls = 0

        def invoke(self, prompt, model, max_turns, timeout=300, allowed_tools=None):
            if max_turns != rp.REVIEW_PILOT_MAX_TURNS:
                raise ca.PilotRestrictionError("Wrong max_turns")
            if self.calls:
                raise ca.PilotRestrictionError("One call only")
            self.calls += 1
            return ca.ClaudeResult(stdout=response, returncode=0, meta={})
    return _MockReview()


def _failing_adapter():
    class _Fail:
        def invoke(self, prompt, model, max_turns, timeout=300, allowed_tools=None):
            return ca.ClaudeResult(stdout="", returncode=1,
                                   meta={"error": "subprocess error"})
    return _Fail()


NO_WARNINGS = {"build_ok": True, "test_count": 25, "warnings": []}
THREE_WARNINGS = {
    "build_ok": True,
    "test_count": 25,
    "warnings": [
        "CS8604 line 137: Possible null reference argument for parameter 'method'",
        "CS8604 line 169: Possible null reference argument for parameter 'method'",
        "CS8604 line 183: Possible null reference argument for parameter 'method'",
    ],
}


# ── Happy path: passed, no warnings ──────────────────────────────────────────

def test_happy_path_passed_no_warnings(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                                 adapter=_adapter(PASSED_JSON))
    assert result["status"] == "reviewed"
    assert result["ai_result"] == "passed"
    assert result["warnings_blocked"] is False
    assert result["pr_ready"] is True
    assert result["gate"] == "review_passed"
    assert result["error"] is None


# ── Warning gate: passed but new warnings → blocked ───────────────────────────

def test_warning_gate_blocks_pr_readiness(db, cfg, patch_proposed_task):
    """AI says passed but 3 new CS8604 warnings must block PR readiness."""
    task_id, patch_id = patch_proposed_task
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, THREE_WARNINGS,
                                 adapter=_adapter(PASSED_JSON))
    assert result["status"] == "reviewed"
    assert result["ai_result"] == "passed"
    assert result["warnings_blocked"] is True
    assert result["pr_ready"] is False
    assert result["gate"] == "review_changes_required"


# ── Warning gate independent of AI result ────────────────────────────────────

def test_warning_gate_with_changes_required(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, THREE_WARNINGS,
                                 adapter=_adapter(CHANGES_JSON))
    assert result["status"] == "reviewed"
    assert result["ai_result"] == "changes_required"
    assert result["warnings_blocked"] is True
    assert result["pr_ready"] is False
    assert result["gate"] == "review_changes_required"


# ── AI returns changes_required, no warnings ─────────────────────────────────

def test_ai_changes_required_no_warnings(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                                 adapter=_adapter(CHANGES_JSON))
    assert result["status"] == "reviewed"
    assert result["ai_result"] == "changes_required"
    assert result["warnings_blocked"] is False
    assert result["pr_ready"] is False
    assert result["gate"] == "review_changes_required"


# ── Task status transitions to reviewed ──────────────────────────────────────

def test_task_status_transitions_to_reviewed(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                        adapter=_adapter(PASSED_JSON))
    task = get_task(db, task_id)
    assert task["status"] == "reviewed"


def test_reviewed_in_valid_statuses():
    assert "reviewed" in VALID_STATUSES


# ── Review record persisted ───────────────────────────────────────────────────

def test_review_record_persisted(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                                 adapter=_adapter(PASSED_JSON))
    review_id = result["review_id"]
    assert review_id is not None
    record = review_store.get_review(db, review_id)
    assert record is not None
    assert record["result"] == "passed"
    assert record["task_id"] == task_id
    assert record["risk_level"] == "high"


# ── Quota consumed on success ─────────────────────────────────────────────────

def test_quota_consumed_on_success(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                        adapter=_adapter(PASSED_JSON))
    count = db.execute(
        "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_review'",
        (ist_date_str(),),
    ).fetchone()[0]
    assert count == 1


# ── Quota exhausted blocks second call ───────────────────────────────────────

def test_quota_exhausted_blocks_second_call(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    # Consume the daily review quota
    rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                        adapter=_adapter(PASSED_JSON))

    # Submit a second task to try again
    import uuid
    from core.task import update_task_status
    task_id2 = submit_task(db, "bug_fix", "Second review task", risk_level="high", approve=True)
    update_task_status(db, task_id2, "patch_proposed")
    patch_id2 = str(uuid.uuid4())
    db.execute(
        "INSERT INTO proposed_patches "
        "(patch_id, task_id, diff_text, scope_ok, risk_level, "
        "scope_violations, scope_protected, meta_json, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (patch_id2, task_id2, SAMPLE_DIFF, 1, "high", "[]", "[]", "{}", _now_ist().isoformat()),
    )
    db.commit()

    result = rp.run_review_pilot(db, cfg, task_id2, patch_id2, NO_WARNINGS,
                                 adapter=_adapter(PASSED_JSON))
    assert result["status"] == "quota_exhausted"


# ── Blocked: wrong task status ────────────────────────────────────────────────

def test_blocked_if_task_not_patch_proposed(db, cfg):
    task_id = submit_task(db, "bug_fix", "Not yet patch proposed", risk_level="high")
    result = rp.run_review_pilot(db, cfg, task_id, "some-patch-id", NO_WARNINGS,
                                 adapter=_adapter(PASSED_JSON))
    assert result["status"] == "blocked"
    assert "patch_proposed" in result["error"]


# ── Blocked: patch not found ──────────────────────────────────────────────────

def test_blocked_if_patch_not_found(db, cfg, patch_proposed_task):
    task_id, _ = patch_proposed_task
    result = rp.run_review_pilot(db, cfg, task_id, "nonexistent-patch-id", NO_WARNINGS,
                                 adapter=_adapter(PASSED_JSON))
    assert result["status"] == "blocked"
    assert "not found" in result["error"]


# ── Blocked: emergency stop ───────────────────────────────────────────────────

def test_blocked_by_emergency_stop(db, cfg, patch_proposed_task, tmp_path, monkeypatch):
    task_id, patch_id = patch_proposed_task
    stop_file = tmp_path / "EMERGENCY_STOP"
    stop_file.touch()
    monkeypatch.setattr("core.emergency.EMERGENCY_STOP_FILE", str(stop_file))
    from core.emergency import EmergencyStopError
    with pytest.raises(EmergencyStopError):
        rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                            adapter=_adapter(PASSED_JSON))


# ── Failed: invocation failure ────────────────────────────────────────────────

def test_failed_on_invocation_error(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                                 adapter=_failing_adapter())
    assert result["status"] == "failed"
    assert result["ai_result"] == "inconclusive"
    assert result["pr_ready"] is False


# ── Failed: unparseable JSON ──────────────────────────────────────────────────

def test_failed_on_parse_error(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                                 adapter=_adapter("not valid json at all"))
    assert result["status"] == "failed"
    assert result["ai_result"] == "inconclusive"
    assert result["pr_ready"] is False


# ── Findings persisted for changes_required ───────────────────────────────────

def test_findings_persisted(db, cfg, patch_proposed_task):
    task_id, patch_id = patch_proposed_task
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                                 adapter=_adapter(CHANGES_JSON))
    findings = result.get("findings") or []
    assert len(findings) == 1
    assert findings[0]["severity"] == "major"
    assert findings[0]["line"] == 137


# ── build_review_prompt includes warning evidence ─────────────────────────────

def test_prompt_includes_warnings():
    prompt = rp.build_review_prompt(SAMPLE_DIFF, THREE_WARNINGS)
    assert "CS8604 line 137" in prompt
    assert "CS8604 line 169" in prompt
    assert "CS8604 line 183" in prompt


def test_prompt_no_warnings_says_none():
    prompt = rp.build_review_prompt(SAMPLE_DIFF, NO_WARNINGS)
    assert "(none)" in prompt


# ── persistence_failed: complete_review fails after invocation failure ────────

def test_persistence_failed_on_complete_review_after_invocation_error(
    db, cfg, patch_proposed_task, monkeypatch
):
    """complete_review failure after invocation failure returns persistence_failed,
    not a silent pass. PR readiness must be blocked and reconciliation guidance provided."""
    import sqlite3

    task_id, patch_id = patch_proposed_task
    monkeypatch.setattr(
        review_store, "complete_review",
        lambda *a, **kw: (_ for _ in ()).throw(sqlite3.OperationalError("disk full")),
    )
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                                 adapter=_failing_adapter())
    assert result["status"] == "persistence_failed"
    assert result["pr_ready"] is False
    assert result["gate"] is None
    assert result["review_id"] is not None          # row was created before inference
    assert "quota consumed" in result["error"]
    assert "Reconciliation" in result["error"]
    assert result["review_id"] in result["error"]   # review_id present for operator


# ── persistence_failed: complete_review fails after successful parse ──────────

def test_persistence_failed_on_complete_review_after_successful_parse(
    db, cfg, patch_proposed_task, monkeypatch
):
    """complete_review failure after a good AI response returns persistence_failed,
    not 'reviewed'. AI result is preserved in the return value for the operator."""
    import sqlite3

    task_id, patch_id = patch_proposed_task
    monkeypatch.setattr(
        review_store, "complete_review",
        lambda *a, **kw: (_ for _ in ()).throw(sqlite3.OperationalError("disk full")),
    )
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                                 adapter=_adapter(PASSED_JSON))
    assert result["status"] == "persistence_failed"
    assert result["ai_result"] == "passed"          # the value Claude returned is preserved
    assert result["pr_ready"] is False
    assert result["gate"] is None
    assert "quota consumed" in result["error"]
    assert "Reconciliation" in result["error"]


# ── New draft cannot bypass an existing rejected review ───────────────────────

def test_new_draft_cannot_bypass_rejected_review(db, cfg, patch_proposed_task):
    """A new PR draft created after a rejected review has no gate row,
    so is_pr_review_satisfied returns False — publication is blocked."""
    import uuid
    from core.bug_store import get_pr_draft
    from core.quota import _now_ist

    task_id, patch_id = patch_proposed_task

    # Seed a PR draft so review_pilot can set the gate
    draft_id_a = str(uuid.uuid4())
    db.execute(
        "INSERT INTO pr_drafts "
        "(draft_id, task_id, attempt_id, title, body, changed_files, build_summary, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (draft_id_a, task_id, "attempt-1", "Fix nullable", "body", "[]", "{}", _now_ist().isoformat()),
    )
    db.commit()

    # Run review-pilot — produces review_changes_required because of warnings
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, THREE_WARNINGS,
                                 adapter=_adapter(PASSED_JSON))
    assert result["status"] == "reviewed"
    assert result["gate"] == "review_changes_required"

    # Confirm gate on original draft is review_changes_required
    gate_a = review_store.get_pr_review_gate(db, draft_id_a)
    assert gate_a is not None
    assert gate_a["review_status"] == "review_changes_required"
    assert review_store.is_pr_review_satisfied(db, draft_id_a) is False

    # Create a brand-new PR draft for the same task (simulates a re-implementation attempt)
    draft_id_b = str(uuid.uuid4())
    db.execute(
        "INSERT INTO pr_drafts "
        "(draft_id, task_id, attempt_id, title, body, changed_files, build_summary, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (draft_id_b, task_id, "attempt-2", "Fix nullable v2", "body", "[]", "{}", _now_ist().isoformat()),
    )
    db.commit()

    # New draft has no gate row → still blocked
    gate_b = review_store.get_pr_review_gate(db, draft_id_b)
    assert gate_b is None
    assert review_store.is_pr_review_satisfied(db, draft_id_b) is False


# ── SQLite I/O error: save_review fails ──────────────────────────────────────

def test_sqlite_io_error_on_save_review_returns_failed(db, cfg, patch_proposed_task, monkeypatch):
    """If save_review raises OperationalError, return failed without invoking Claude."""
    import sqlite3
    task_id, patch_id = patch_proposed_task

    invoke_calls = []

    class _TrackingAdapter:
        def invoke(self, *a, **kw):
            invoke_calls.append(1)
            return ca.ClaudeResult(stdout=PASSED_JSON, returncode=0, meta={})

    monkeypatch.setattr(
        review_store, "save_review",
        lambda *a, **kw: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O error")),
    )
    result = rp.run_review_pilot(db, cfg, task_id, patch_id, NO_WARNINGS,
                                 adapter=_TrackingAdapter())
    assert result["status"] == "failed"
    assert "DB error" in result["error"]
    # Claude must NOT have been invoked
    assert invoke_calls == []
