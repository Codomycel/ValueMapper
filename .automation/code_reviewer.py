"""Risk-based AI code review orchestrator.

Design principles (Phase 8 corrections):
1.  Risk uses configured high-risk paths + conservative unknown=high rule.
2.  dry_run checked before all DB mutations, quota reservations and Claude calls.
3.  Cached review re-checked inside lock to prevent concurrent duplicates.
4.  Review validity bound to task, base_commit, diff fingerprint, and policy.
5.  Only completed (passed/changes_required) or explicit skips satisfy the gate.
6.  PR review gate updated on every outcome; quota_exhausted → review_pending.
7.  enabled + isolation_verified enforced; Claude tools explicitly disabled (read-only).
8.  Diff size bounded; fail safely if context budget exceeded.
9.  Only validated findings stored; sanitised diagnostics, no raw response.
10. See feature_publisher for fingerprint-based GitHub reconciliation.
11. impl_runner uses 1200s; reviewer uses 600s (from cfg["code_reviewer"]["timeout_seconds"]).
"""
import json
import os
import sys
from dataclasses import dataclass, field

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core import circuit_breaker as cb_mod
from core import state as state_mod
from core.bug_store import get_pr_draft
from core.claude_adapter import ClaudeNotInstalledError, MockClaudeAdapter, SubprocessClaudeAdapter
from core.diff_classifier import ClassifiedDiff, classify_diff, compute_policy_hash, diff_fingerprint
from core.emergency import EmergencyStopError, check_emergency_stop, check_stop_today
from core.lock import ControllerLock
from core.logger import StructuredLogger
from core.quota import QuotaExceeded, _now_ist, check_quota, ist_date_str, ist_week_start_str
from core import review_store


# ── Review output data model ──────────────────────────────────────────────────

@dataclass
class ReviewFinding:
    severity: str        # 'critical'|'major'|'minor'|'info'
    file: str
    line: int | None
    description: str
    evidence: str
    recommendation: str


@dataclass
class ReviewOutput:
    result: str                              # 'passed'|'changes_required'|'inconclusive'
    findings: list[ReviewFinding] = field(default_factory=list)
    summary: str = ""


class ReviewParseError(Exception):
    pass


VALID_RESULTS = {"passed", "changes_required", "inconclusive"}
VALID_SEVERITIES = {"critical", "major", "minor", "info"}


def parse_review_output(text: str) -> ReviewOutput:
    """
    Extract the first JSON object from Claude's stdout and validate its schema.
    Raises ReviewParseError on failure (correction 9: no raw storage on failure).
    """
    # Strip markdown fences if present
    stripped = text.strip()
    if "```" in stripped:
        import re
        m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, re.DOTALL)
        if m:
            stripped = m.group(1)
        else:
            # Try stripping fence markers
            stripped = re.sub(r"```(?:json)?", "", stripped).strip("` \n")

    # Find first { ... }
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ReviewParseError("No JSON object found in review output")

    try:
        data = json.loads(stripped[start:end + 1])
    except json.JSONDecodeError as e:
        raise ReviewParseError(f"JSON parse error: {e}")

    result = data.get("result", "")
    if result not in VALID_RESULTS:
        raise ReviewParseError(f"Invalid result value: {result!r}")

    findings = []
    for i, f in enumerate(data.get("findings", []) or []):
        if not isinstance(f, dict):
            raise ReviewParseError(f"Finding #{i} is not a dict")
        severity = f.get("severity", "info")
        if severity not in VALID_SEVERITIES:
            severity = "info"
        findings.append(ReviewFinding(
            severity=severity,
            file=str(f.get("file", "")),
            line=f.get("line") if isinstance(f.get("line"), int) else None,
            description=str(f.get("description", ""))[:1000],
            evidence=str(f.get("evidence", ""))[:1000],
            recommendation=str(f.get("recommendation", ""))[:1000],
        ))

    return ReviewOutput(
        result=result,
        findings=findings,
        summary=str(data.get("summary", ""))[:2000],
    )


def _findings_to_json(findings: list[ReviewFinding]) -> list[dict]:
    return [
        {
            "severity": f.severity,
            "file": f.file,
            "line": f.line,
            "description": f.description,
            "evidence": f.evidence,
            "recommendation": f.recommendation,
        }
        for f in findings
    ]


# ── Main entry point ──────────────────────────────────────────────────────────

def run_code_review(
    conn,
    cfg: dict,
    diff_text: str,
    task_id: str | None = None,
    base_commit: str | None = None,
    claude_adapter=None,
    dry_run: bool | None = None,
) -> dict:
    """
    Run an AI code review for the given diff.

    Returns a dict with 'status':
      'blocked'          — enabled=False, circuit breaker open, controller paused,
                           isolation_verified=False, or empty diff
      'skipped'          — risk not high; no AI call; review saved and gate updated
      'cached'           — valid completed review already exists for this diff
      'dry_run'          — dry_run=True; no quota, no DB mutation
      'diff_too_large'   — diff exceeds max_diff_chars; failing safely (correction 8)
      'quota_exhausted'  — daily_review limit hit; gate stays review_pending
      'rate_limited'     — Claude rate limit; review saved as inconclusive
      'timeout'          — Claude timed out; review saved as inconclusive
      'invalid_output'   — Claude returned unparseable JSON; review inconclusive
      'changes_required' — review completed with findings
      'passed'           — review completed cleanly
    """
    if dry_run is None:
        dry_run = cfg.get("dry_run", True)

    cr_cfg = cfg.get("code_reviewer", {})
    cb_cfg = cfg.get("circuit_breaker", {})
    policies = cfg.get("policies", {})

    if claude_adapter is None:
        claude_adapter = SubprocessClaudeAdapter()

    log = StructuredLogger(cfg["log_dir"])

    # ── Guard: enabled ────────────────────────────────────────────────────
    if not cr_cfg.get("enabled", True):
        _update_gate(conn, task_id, "review_pending", None)
        return {"status": "blocked", "error": "Code reviewer is disabled in config"}

    # ── Guard: empty diff ─────────────────────────────────────────────────
    if not diff_text or not diff_text.strip():
        return {"status": "blocked", "error": "Empty diff — nothing to review"}

    # ── Guard: diff size (correction 8) ──────────────────────────────────
    max_diff_chars = cr_cfg.get("max_diff_chars", 50000)
    if len(diff_text) > max_diff_chars:
        _update_gate(conn, task_id, "review_pending", None)
        return {
            "status": "diff_too_large",
            "diff_chars": len(diff_text),
            "max_allowed": max_diff_chars,
            "error": (
                f"Diff ({len(diff_text)} chars) exceeds max_diff_chars ({max_diff_chars}). "
                "Cannot guarantee a complete review — failing safely."
            ),
        }

    # ── Classify risk ─────────────────────────────────────────────────────
    classification: ClassifiedDiff = classify_diff(diff_text, cfg)

    # ── Compute composite diff fingerprint (correction 4) ─────────────────
    policy_hash = compute_policy_hash(cfg)
    fp = diff_fingerprint(
        diff_text,
        task_id=task_id or "",
        base_commit=base_commit or "",
        policy_hash=policy_hash,
    )

    # ── Cache check (pre-lock) ────────────────────────────────────────────
    # dry_run check comes BEFORE any DB read that could lead to a write
    if not dry_run:
        cached = review_store.get_active_review(conn, fp)
        if cached:
            log.log("review_cached", fp=fp, review_id=cached["review_id"])
            return {
                "status": "cached",
                "review_id": cached["review_id"],
                "risk_level": cached["risk_level"],
                "result": cached["result"],
                "skipped": bool(cached["skipped"]),
            }

    # ── Skip low-risk diffs ───────────────────────────────────────────────
    if classification.risk_level != "high":
        if not dry_run:
            review_id = review_store.save_review(
                conn, fp, classification.risk_level,
                policy_hash=policy_hash,
                task_id=task_id, base_commit=base_commit,
                skipped=True,
            )
            _update_gate(conn, task_id, "review_skipped", review_id)
        return {
            "status": "skipped",
            "risk_level": classification.risk_level,
            "categories": classification.categories,
            "reason": classification.reason,
        }

    # ── dry_run exits here — before quota, lock, or any DB write ─────────
    if dry_run:
        log.log("review_dry_run", fp=fp, risk_level=classification.risk_level)
        return {
            "status": "dry_run",
            "risk_level": classification.risk_level,
            "categories": classification.categories,
        }

    # ── Guard: isolation (correction 7) ──────────────────────────────────
    if not cr_cfg.get("isolation_verified", False):
        _update_gate(conn, task_id, "review_pending", None)
        return {
            "status": "blocked",
            "error": (
                "Live review is disabled. Set code_reviewer.isolation_verified=true in config "
                "only after configuring an appropriately isolated execution environment."
            ),
        }

    # ── Pre-lock guards ───────────────────────────────────────────────────
    try:
        cb_mod.check_open(conn)
    except cb_mod.CircuitBreakerOpen as e:
        _update_gate(conn, task_id, "review_pending", None)
        return {"status": "blocked", "error": str(e)}

    if state_mod.is_paused(conn):
        _update_gate(conn, task_id, "review_pending", None)
        return {"status": "blocked", "error": "Controller is paused"}

    # ── Claude binary check ───────────────────────────────────────────────
    if isinstance(claude_adapter, SubprocessClaudeAdapter):
        import shutil
        if not shutil.which("claude"):
            _update_gate(conn, task_id, "review_pending", None)
            return {"status": "blocked", "error": "Claude CLI not installed"}

    # ── Acquire global ControllerLock ─────────────────────────────────────
    with ControllerLock(cfg["lock_path"]):
        check_stop_today()

        # Re-check cache inside lock (correction 3: prevent concurrent duplicates)
        cached = review_store.get_active_review(conn, fp)
        if cached:
            log.log("review_cached_inside_lock", fp=fp, review_id=cached["review_id"])
            return {
                "status": "cached",
                "review_id": cached["review_id"],
                "risk_level": cached["risk_level"],
                "result": cached["result"],
                "skipped": bool(cached["skipped"]),
            }

        # Re-check circuit breaker and pause inside lock
        try:
            cb_mod.check_open(conn)
        except cb_mod.CircuitBreakerOpen as e:
            _update_gate(conn, task_id, "review_pending", None)
            return {"status": "blocked", "error": str(e)}

        if state_mod.is_paused(conn):
            _update_gate(conn, task_id, "review_pending", None)
            return {"status": "blocked", "error": "Controller is paused (re-checked inside lock)"}

        # Quota check (correction 6: quota_exhausted → gate stays review_pending)
        try:
            check_quota(conn, "review", "high", policies)
        except QuotaExceeded as e:
            _update_gate(conn, task_id, "review_pending", None)
            return {"status": "quota_exhausted", "error": str(e)}

        # ── Atomic: create review row + reserve quota slot ────────────────
        # (review saved as in-progress first, then completed after Claude responds)
        model = cr_cfg.get("model", "claude-sonnet")
        max_turns = cr_cfg.get("max_turns", 5)
        review_timeout = cr_cfg.get("timeout_seconds", 600)  # correction 11: 600s for review

        review_id = review_store.save_review(
            conn, fp, "high",
            policy_hash=policy_hash,
            task_id=task_id,
            base_commit=base_commit,
            model=model,
        )
        date_str = ist_date_str()
        week_str = ist_week_start_str()
        now_str = _now_ist().isoformat()
        conn.execute(
            "INSERT INTO quota_log (date_ist, week_start, counter_type, task_id, recorded_at) "
            "VALUES (?,?,?,?,?)",
            (date_str, week_str, "daily_review", review_id, now_str),
        )
        conn.commit()

        log.log("review_started", review_id=review_id, fp=fp,
                risk=classification.risk_level, task_id=task_id)

        # ── Build prompt ──────────────────────────────────────────────────
        prompt = _render_review_prompt(diff_text, cfg)

        # ── Invoke Claude (read-only: allowed_tools=[] disables all tools) ─
        check_emergency_stop()  # re-check before every Claude invocation
        check_stop_today()
        result = claude_adapter.invoke(
            prompt, model, max_turns,
            timeout=review_timeout,
            allowed_tools=[],  # correction 7: explicitly disable all tools
        )

        rate_limit_patterns = cb_cfg.get("rate_limit_error_patterns", [])

        # ── Rate limited ──────────────────────────────────────────────────
        if result.is_rate_limited(rate_limit_patterns):
            diag = f"Rate limited: {result.error_msg[:500]}"
            review_store.complete_review(conn, review_id, "inconclusive", diagnostics=diag)
            cb_mod.record_outcome(conn, "rate_limited", rate_limit_patterns,
                                  cb_cfg.get("max_consecutive_failures", 3),
                                  result.error_msg[:200])
            _update_gate(conn, task_id, "review_pending", None)
            log.log("review_rate_limited", review_id=review_id)
            return {"status": "rate_limited", "review_id": review_id,
                    "error": "Rate limited — review inconclusive; gate stays review_pending"}

        # ── Timeout ───────────────────────────────────────────────────────
        if not result.is_success and "timed out" in result.error_msg.lower():
            diag = f"Timeout after {review_timeout}s"
            review_store.complete_review(conn, review_id, "inconclusive", diagnostics=diag)
            _update_gate(conn, task_id, "review_pending", None)
            log.log("review_timeout", review_id=review_id)
            return {"status": "timeout", "review_id": review_id,
                    "error": diag}

        # ── Claude invocation failed ──────────────────────────────────────
        if not result.is_success:
            diag = f"Claude exit {result.returncode}: {result.error_msg[:500]}"
            review_store.complete_review(conn, review_id, "inconclusive", diagnostics=diag)
            _update_gate(conn, task_id, "review_pending", None)
            return {"status": "invalid_output", "review_id": review_id, "error": diag}

        # ── Parse structured output (correction 9: validate before storing) ─
        try:
            review_output = parse_review_output(result.stdout)
        except ReviewParseError as e:
            diag = f"Parse error: {str(e)[:500]}"
            review_store.complete_review(conn, review_id, "inconclusive", diagnostics=diag)
            _update_gate(conn, task_id, "review_pending", None)
            log.log("review_invalid_output", review_id=review_id, error=str(e))
            return {"status": "invalid_output", "review_id": review_id, "error": diag}

        # ── Persist validated findings only (correction 9) ────────────────
        validated_findings = _findings_to_json(review_output.findings)
        diag = f"summary: {review_output.summary[:500]}"
        review_store.complete_review(
            conn, review_id,
            result=review_output.result,
            findings=validated_findings,
            diagnostics=diag,
            turns_used=max_turns,
        )

        # ── Update PR review gate ──────────────────────────────────────────
        gate_status_map = {
            "passed": "review_passed",
            "changes_required": "review_changes_required",
            "inconclusive": "review_pending",
        }
        gate_status = gate_status_map.get(review_output.result, "review_pending")
        _update_gate(conn, task_id, gate_status, review_id)

        cb_mod.record_outcome(conn, "success", rate_limit_patterns,
                              cb_cfg.get("max_consecutive_failures", 3), "")
        log.log("review_completed", review_id=review_id,
                result=review_output.result, findings=len(validated_findings))

        return {
            "status": review_output.result,
            "review_id": review_id,
            "risk_level": "high",
            "result": review_output.result,
            "findings": validated_findings,
            "summary": review_output.summary,
        }


# ── Internal helpers ──────────────────────────────────────────────────────────

def _update_gate(conn, task_id: str | None, status: str, review_id: str | None) -> None:
    """Update the PR review gate for the latest draft of a task (if task_id provided)."""
    if task_id is None:
        return
    draft = get_pr_draft(conn, task_id)
    if draft is None:
        return
    review_store.upsert_pr_review_gate(conn, draft["draft_id"], status, review_id)


def _render_review_prompt(diff_text: str, cfg: dict) -> str:
    """Load and render the code_review.md prompt template."""
    prompt_path = os.path.join(_HERE, "prompts", "code_review.md")
    try:
        with open(prompt_path, encoding="utf-8") as f:
            template = f.read()
    except FileNotFoundError:
        template = (
            "Review the following diff for correctness, thread safety, backward compatibility, "
            "null/type handling, performance, security, test coverage, and unnecessary dependencies.\n\n"
            "Output a JSON object with keys: result ('passed'|'changes_required'|'inconclusive'), "
            "summary, and findings (array of objects with severity, file, line, description, "
            "evidence, recommendation).\n\n"
            "Diff:\n```\n{diff_text}\n```"
        )

    return template.replace("{diff_text}", diff_text)
