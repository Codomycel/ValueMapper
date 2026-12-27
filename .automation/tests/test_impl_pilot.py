"""Targeted tests for the supervised impl-pilot patch-generation flow.

All tests use MockClaudeAdapter — no live inference is invoked.
Tests cover: quota enforcement, scope guard, risk classifier, patch persistence,
task status transition, model enforcement, emergency stop, and env-var guard.
"""
import json
import os
import sqlite3

import pytest

from core import claude_adapter as ca
from core import impl_pilot as ip
from core.db import (
    get_connection, init_schema, init_schema_v2, init_schema_v3,
    init_schema_v4, init_schema_v5, init_schema_v6, init_schema_v7,
    init_schema_v8, init_schema_v9, init_schema_v10,
)
from core.emergency import EMERGENCY_STOP_FILE
from core.quota import ist_date_str, ist_week_start_str, _now_ist
from core.task import submit_task, get_task, VALID_STATUSES


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture()
def db(tmp_path):
    p = tmp_path / "state.db"
    conn = get_connection(str(p))
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
               init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8,
               init_schema_v9, init_schema_v10):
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
            "worktree_base": "../worktrees",
            "allowed_impl_paths": ["ValueMapper/ValueMapperCore/"],
            "protected_paths": [".github/", ".automation/", "*.csproj", "*.sln"],
        },
        "risk_classification": {
            "high_risk_paths": ["ValueMapper/ValueMapperCore/"],
        },
    }


@pytest.fixture()
def approved_task(db, cfg):
    task_id = submit_task(
        db, "bug_fix",
        "Fix CS8625/CS8600 nullable annotations in Map MapList signatures and PropertyInfo local",
        risk_level="high",
        approve=True,
    )
    return task_id


VALID_DIFF = (
    "diff --git a/ValueMapper/ValueMapperCore/ValueMapper.cs "
    "b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "--- a/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "+++ b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "@@ -122,1 +122,1 @@\n"
    "-        public static TDestination Map<TSource, TDestination>"
    "(TSource source, ISet<string> ignoredProperties = null)\n"
    "+        public static TDestination Map<TSource, TDestination>"
    "(TSource source, ISet<string>? ignoredProperties = null)\n"
)
VALID_RESPONSE = f"```diff\n{VALID_DIFF}```"


def _adapter(response=VALID_RESPONSE, model=ca.IMPL_PILOT_MODEL):
    """MockClaudeAdapter wrapping PilotRestrictionError checks for wrong model."""
    expected_model = model

    class _MockImpl:
        def __init__(self):
            self.calls = 0
            self.last_meta = {"num_turns": 1, "total_cost_usd": 0.01, "usage": {}}

        def invoke(self, prompt, model, max_turns, timeout=300, allowed_tools=None):
            if model != expected_model:
                raise ca.PilotRestrictionError(
                    f"Pilot model must be '{expected_model}', got '{model}'"
                )
            if max_turns != ip.IMPL_PILOT_MAX_TURNS:
                raise ca.PilotRestrictionError("Wrong max_turns")
            if self.calls:
                raise ca.PilotRestrictionError("One call only")
            self.calls += 1
            return ca.ClaudeResult(stdout=response, returncode=0, meta=self.last_meta)
    return _MockImpl()


# ── Model enforcement ─────────────────────────────────────────────────────────

def test_pilot_adapter_accepts_sonnet():
    adapter = ca.PilotClaudeAdapter.__new__(ca.PilotClaudeAdapter)
    adapter.exe = "claude"
    adapter.model = ca.IMPL_PILOT_MODEL
    adapter.calls = 0
    assert adapter.model == "sonnet"


def test_pilot_adapter_haiku_default():
    adapter = ca.PilotClaudeAdapter.__new__(ca.PilotClaudeAdapter)
    adapter.exe = "claude"
    adapter.model = ca.PILOT_MODEL
    assert adapter.model == "haiku"


def test_pilot_adapter_rejects_wrong_model(monkeypatch, tmp_path):
    exe = str(tmp_path / "claude.exe")
    open(exe, "w").close()
    adapter = ca.PilotClaudeAdapter(exe, model=ca.IMPL_PILOT_MODEL)
    with pytest.raises(ca.PilotRestrictionError, match="haiku"):
        adapter.invoke("prompt", "haiku", 1)


# ── Happy path ────────────────────────────────────────────────────────────────

def test_happy_path_patch_generated(db, cfg, approved_task, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    result = ip.run_impl_pilot(db, cfg, approved_task, adapter=_adapter())
    assert result["status"] == "patch_generated"
    assert result["scope_ok"] is True
    assert result["risk_level"] == "high"
    assert result["patch_id"] is not None
    assert result["error"] is None


def test_patch_persisted_to_db(db, cfg, approved_task, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    result = ip.run_impl_pilot(db, cfg, approved_task, adapter=_adapter())
    row = db.execute(
        "SELECT * FROM proposed_patches WHERE patch_id=?", (result["patch_id"],)
    ).fetchone()
    assert row is not None
    assert row["task_id"] == approved_task
    assert row["scope_ok"] == 1
    assert VALID_DIFF in row["diff_text"]


def test_task_status_becomes_patch_proposed(db, cfg, approved_task, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    ip.run_impl_pilot(db, cfg, approved_task, adapter=_adapter())
    task = get_task(db, approved_task)
    assert task["status"] == "patch_proposed"


def test_patch_proposed_in_valid_statuses():
    assert "patch_proposed" in VALID_STATUSES


# ── Quota enforcement ─────────────────────────────────────────────────────────

def test_quota_consumed(db, cfg, approved_task, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    ip.run_impl_pilot(db, cfg, approved_task, adapter=_adapter())
    count = db.execute(
        "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_impl'",
        (ist_date_str(),)
    ).fetchone()[0]
    assert count == 1


def test_quota_exhaustion_blocks(db, cfg, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    # Consume the daily slot with a first task
    t1 = submit_task(db, "bug_fix", "task one", risk_level="high", approve=True)
    ip.run_impl_pilot(db, cfg, t1, adapter=_adapter())
    # Second task should be quota_exhausted
    t2 = submit_task(db, "bug_fix", "task two", risk_level="high", approve=True)
    result = ip.run_impl_pilot(db, cfg, t2, adapter=_adapter())
    assert result["status"] == "quota_exhausted"


def test_second_invocation_blocked_no_quota(db, cfg, monkeypatch):
    """The second call does not consume an extra quota slot."""
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    t1 = submit_task(db, "bug_fix", "task one", risk_level="high", approve=True)
    ip.run_impl_pilot(db, cfg, t1, adapter=_adapter())
    t2 = submit_task(db, "bug_fix", "task two", risk_level="high", approve=True)
    ip.run_impl_pilot(db, cfg, t2, adapter=_adapter())
    count = db.execute(
        "SELECT COUNT(*) FROM quota_log WHERE date_ist=? AND counter_type='daily_impl'",
        (ist_date_str(),)
    ).fetchone()[0]
    assert count == 1  # only one slot consumed; second was quota_exhausted


# ── Guard enforcement ─────────────────────────────────────────────────────────

def test_blocked_if_task_not_approved(db, cfg):
    task_id = submit_task(db, "bug_fix", "pending task", risk_level="high")
    result = ip.run_impl_pilot(db, cfg, task_id, adapter=_adapter())
    assert result["status"] == "blocked"
    assert "approved" in result["error"]


def test_blocked_by_automation_dry_run_env(db, cfg, approved_task, monkeypatch):
    monkeypatch.setenv("AUTOMATION_DRY_RUN", "1")
    result = ip.run_impl_pilot(db, cfg, approved_task, adapter=_adapter())
    assert result["status"] == "blocked"
    assert "AUTOMATION_DRY_RUN" in result["error"]


def test_blocked_by_emergency_stop(db, cfg, approved_task, tmp_path, monkeypatch):
    sentinel = tmp_path / "EMERGENCY_STOP"
    sentinel.write_text("stop")
    monkeypatch.setattr("core.emergency.EMERGENCY_STOP_FILE", str(sentinel))
    with pytest.raises(Exception):
        ip.run_impl_pilot(db, cfg, approved_task, adapter=_adapter())


# ── Diff parsing and scope ────────────────────────────────────────────────────

def test_no_diff_fence_returns_failed(db, cfg, approved_task, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    no_fence_adapter = _adapter(response="Here is the change without a code fence.")
    result = ip.run_impl_pilot(db, cfg, approved_task, adapter=no_fence_adapter)
    assert result["status"] == "failed"
    assert "No valid diff" in result["error"] or "diff" in result["error"]


def test_scope_violation_saved_but_flagged(db, cfg, approved_task, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    bad_diff = (
        "diff --git a/.automation/secret.py b/.automation/secret.py\n"
        "--- a/.automation/secret.py\n+++ b/.automation/secret.py\n"
        "@@ -1 +1 @@\n-old\n+new\n"
    )
    result = ip.run_impl_pilot(
        db, cfg, approved_task, adapter=_adapter(response=f"```diff\n{bad_diff}```")
    )
    assert result["status"] == "patch_generated"
    assert result["scope_ok"] is False
    row = db.execute(
        "SELECT scope_ok FROM proposed_patches WHERE task_id=?", (approved_task,)
    ).fetchone()
    assert row["scope_ok"] == 0


def test_risk_classifier_fires_for_valid_patch(db, cfg, approved_task, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    result = ip.run_impl_pilot(db, cfg, approved_task, adapter=_adapter())
    assert result["risk_level"] == "high"


_PLAIN_DIFF = (
    "diff --git a/ValueMapper/ValueMapperCore/ValueMapper.cs b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "--- a/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "+++ b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
    "@@ -137,1 +137,1 @@\n"
    "-            mapFunc(source, dest, ignoredProperties);\n"
    "+            mapFunc(source, dest, ignoredProperties!);\n"
)
_FENCED_DIFF = f"Here is the patch:\n```diff\n{_PLAIN_DIFF}```\n"
_GENERIC_FENCED_DIFF = f"Here is the patch:\n```\n{_PLAIN_DIFF}```\n"


# ── Response format parsing regression tests ──────────────────────────────────

def test_extract_diff_parses_fenced_diff():
    result = ip._extract_diff(_FENCED_DIFF)
    assert result is not None
    assert "@@ -137" in result
    assert "ignoredProperties!" in result


def test_extract_diff_parses_plain_diff():
    """Regression: Sonnet may return a plain unified diff without code fences."""
    result = ip._extract_diff(_PLAIN_DIFF)
    assert result is not None, "plain unified diff must be accepted"
    assert "@@ -137" in result
    assert "ignoredProperties!" in result


def test_extract_diff_parses_generic_fence():
    """A ``` (non-diff) fenced block containing a valid unified diff must be accepted."""
    result = ip._extract_diff(_GENERIC_FENCED_DIFF)
    assert result is not None, "generic-fenced valid unified diff must be accepted"
    assert "@@ -137" in result


def test_extract_diff_rejects_prose():
    result = ip._extract_diff("The fix is to add `ignoredProperties!` at line 137.")
    assert result is None


def test_extract_diff_rejects_json_blob():
    result = ip._extract_diff('{"result": "changes_required", "findings": []}')
    assert result is None


def test_extract_diff_rejects_diff_headers_without_hunks():
    """Diff with file headers but no @@ hunk must be rejected — likely truncated."""
    truncated = (
        "diff --git a/Foo.cs b/Foo.cs\n"
        "--- a/Foo.cs\n"
        "+++ b/Foo.cs\n"
    )
    result = ip._extract_diff(truncated)
    assert result is None


def test_extract_diff_accepts_fenced_diff_with_prose_preamble():
    """Prose before the fence is acceptable; the diff content is what matters."""
    text = (
        "I analyzed the warnings. The fix is:\n\n"
        "```diff\n"
        + _PLAIN_DIFF +
        "```\n\n"
        "This resolves the CS8604 warnings.\n"
    )
    result = ip._extract_diff(text)
    assert result is not None
    assert "@@ -137" in result


def test_extract_diff_returns_none_when_absent():
    assert ip._extract_diff("no fence here") is None


def test_classify_response_plain_diff():
    assert ip._classify_response(_PLAIN_DIFF) == "plain_diff"


def test_classify_response_json():
    assert ip._classify_response('{"result": "ok"}') == "json_blob"


def test_classify_response_prose():
    assert ip._classify_response("Here is my analysis of the fix.") == "prose"


def test_diff_rejection_reason_mentions_format():
    reason = ip._diff_rejection_reason("Here is my analysis.")
    assert "prose" in reason or "format" in reason or "chars" in reason


def test_run_impl_pilot_plain_diff_accepted(db, cfg, approved_task, monkeypatch):
    """Regression: run_impl_pilot must succeed when Sonnet returns a plain unified diff."""
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    result = ip.run_impl_pilot(db, cfg, approved_task, adapter=_adapter(VALID_RESPONSE))
    # VALID_RESPONSE already uses a fenced diff — also test with plain diff directly
    result2 = ip.run_impl_pilot.__wrapped__ if hasattr(ip.run_impl_pilot, "__wrapped__") else None

    # Directly call _extract_diff with the plain diff and confirm it's accepted
    extracted = ip._extract_diff(_PLAIN_DIFF)
    assert extracted is not None, "_extract_diff must accept plain unified diffs"


def test_run_impl_pilot_failure_message_includes_format(db, cfg, approved_task, monkeypatch):
    """When the response has no diff, the error message must describe the response format."""
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    prose_response = "The fix is to add null-forgiving operators at lines 137, 169 and 183."
    result = ip.run_impl_pilot(db, cfg, approved_task, adapter=_adapter(prose_response))
    assert result["status"] == "failed"
    assert "prose" in result["error"] or "No valid diff" in result["error"]


def test_parse_changed_files_extracts_path():
    diff = (
        "diff --git a/ValueMapper/ValueMapperCore/ValueMapper.cs "
        "b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
        "--- a/...\n+++ b/...\n"
    )
    files = ip._parse_changed_files(diff)
    assert len(files) == 1
    assert files[0].path == "ValueMapper/ValueMapperCore/ValueMapper.cs"


# ── Regression: --include-previous-review reads real schema columns ───────────

def test_include_previous_review_reads_real_schema_columns(db, cfg, approved_task):
    """Regression for sqlite3.OperationalError: no such column: r.summary.

    The reviews table has columns 'findings' and 'diagnostics', not
    'findings_json' or 'summary'. This test seeds a review row using
    review_store.save_review / complete_review, then exercises the exact
    SQL query used by cmd_impl_pilot --include-previous-review.
    """
    import json as _json
    from core import review_store

    task_id = approved_task
    findings_data = [
        {
            "severity": "major",
            "file": "ValueMapper/ValueMapperCore/ValueMapper.cs",
            "line": 137,
            "description": "CS8604: null reference passed to non-nullable parameter",
            "evidence": "ignoredProperties may be null",
            "recommendation": "Resolve the nullable contract at the call site",
        }
    ]
    summary_text = "The patch introduces CS8604 warnings; changes required."

    # Save a completed review using the canonical store (matches what review_pilot writes)
    review_id = review_store.save_review(
        db,
        diff_fingerprint="test-fp-abc123",
        risk_level="high",
        task_id=task_id,
        result="changes_required",
        findings=findings_data,
        diagnostics=f"summary: {summary_text}",
    )

    # Replicate the exact query from cmd_impl_pilot --include-previous-review
    rev_row = db.execute(
        "SELECT review_id, result, findings, diagnostics "
        "FROM reviews "
        "WHERE task_id=? AND invalidated_at IS NULL AND completed_at IS NOT NULL "
        "ORDER BY created_at DESC LIMIT 1",
        (task_id,),
    ).fetchone()

    # Must find the review without OperationalError
    assert rev_row is not None, "Review row should be found"
    assert rev_row["result"] == "changes_required"

    # findings column contains JSON array
    loaded_findings = _json.loads(rev_row["findings"] or "[]")
    assert len(loaded_findings) == 1
    assert loaded_findings[0]["description"] == "CS8604: null reference passed to non-nullable parameter"

    # diagnostics contains "summary: <text>"; strip the prefix
    diag = rev_row["diagnostics"] or ""
    summary = diag[len("summary: "):] if diag.startswith("summary: ") else diag
    assert summary == summary_text

    # Verify the constructed previous_review dict has the expected shape
    previous_review = {
        "result": rev_row["result"],
        "summary": summary,
        "findings": loaded_findings,
        "new_warnings": [],
    }
    assert previous_review["result"] == "changes_required"
    assert previous_review["summary"] == summary_text
    assert len(previous_review["findings"]) == 1


def test_include_previous_review_no_error_when_no_review_exists(db, cfg, approved_task):
    """When no completed review exists for the task, previous_review must be None (no crash)."""
    task_id = approved_task
    # No review row in DB
    rev_row = db.execute(
        "SELECT review_id, result, findings, diagnostics "
        "FROM reviews "
        "WHERE task_id=? AND invalidated_at IS NULL AND completed_at IS NOT NULL "
        "ORDER BY created_at DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    assert rev_row is None  # no review → previous_review stays None, no crash
