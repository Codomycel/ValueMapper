"""Supervised patch-generation pilot for implementation tasks.

Design:
- Reuses PilotClaudeAdapter with model=sonnet (one restricted inference call, no tools).
- Consumes one daily_impl quota slot under the global ControllerLock.
- Validates the generated diff via scope_guard and diff_classifier.
- Saves the proposed patch to proposed_patches table for human review.
- Sets task status to patch_proposed.
- Never applies or commits the patch.
- global dry_run=true and isolation_verified=false are unchanged.
"""
import json
import os
import re
import sys
import uuid

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from core import circuit_breaker as cb_mod
from core import scope_guard, state as state_mod
from core.claude_adapter import (
    IMPL_PILOT_MODEL,
    PilotClaudeAdapter,
    PilotRestrictionError,
    resolve_claude_executable,
    verify_pilot_cli,
    verify_subscription_auth,
)
from core.diff_classifier import classify_diff
from core.emergency import check_emergency_stop
from core.lock import ControllerLock
from core.logger import StructuredLogger
from core.quota import _now_ist, check_quota, reserve_slot
from core import task as task_mod
from core.runtime_paths import REPO_ROOT


IMPL_PILOT_MAX_TURNS = 1
IMPL_PILOT_MAX_PROMPT_CHARS = 16000
IMPL_PILOT_TIMEOUT_SECONDS = 300


# ── Context helpers ───────────────────────────────────────────────────────────

def _source_excerpt(rel_path: str, ranges_0: list, labels: list) -> str:
    """Read 0-indexed line ranges from a file under REPO_ROOT."""
    full = os.path.join(REPO_ROOT, rel_path)
    try:
        with open(full, encoding="utf-8") as f:
            raw = f.readlines()
    except FileNotFoundError:
        return f"(file not found: {rel_path})"
    parts = []
    for (s, e), label in zip(ranges_0, labels):
        body = "".join(raw[s:e]).rstrip()
        parts.append(f"### {label}\n{body}")
    return "\n\n".join(parts)


def _file_excerpt(rel_path: str, label: str | None = None) -> str:
    """Return the full content of a file under REPO_ROOT."""
    full = os.path.join(REPO_ROOT, rel_path)
    try:
        with open(full, encoding="utf-8") as f:
            body = f.read().rstrip()
    except FileNotFoundError:
        return f"(file not found: {rel_path})"
    header = f"### {label or rel_path}\n"
    return header + body


def _build_source_excerpt(task: dict) -> str:
    """Choose the right source excerpt for a given task based on its title."""
    title = task.get("title", "").lower()

    # Task: non-atomic cache invalidation in StaticMapper.GetMap()
    if "staticmapper" in title or "getmap" in title or "cache invalidation" in title:
        return _source_excerpt(
            "ValueMapper/ValueMapperCore/ValueMapper.cs",
            [(19, 53)],
            ["Lines 20–53: StaticMapper<TSource,TDestination> (fix target: GetMap, lines 41–50)"],
        )

    # Task: AutoMapper vulnerability warnings in Benchmark
    if "automapper" in title or "benchmark" in title or "vulnerability" in title:
        bench = _file_excerpt(
            "ValueMapper/Benchmark/Benchmark.csproj",
            "Benchmark.csproj (remove AutoMapper PackageReference causing vulnerability warnings)",
        )
        bench_src = _file_excerpt(
            "ValueMapper/Benchmark/MapperComparisonBenchmarks.cs",
            "MapperComparisonBenchmarks.cs (remove any AutoMapper using/calls if AutoMapper is removed)",
        )
        return bench + "\n\n" + bench_src

    # Task: reflection MethodInfo.Invoke in deep mapping → cached delegates
    if "methodinfo" in title or "reflection" in title or "deep mapping" in title or "delegate" in title:
        return _source_excerpt(
            "ValueMapper/ValueMapperCore/ValueMapper.cs",
            [(218, 280)],
            ["Lines 219–280: BuildMap / SetProperty (fix target: MethodInfo.Invoke calls)"],
        )

    # Fallback: show the top-level class definition (first 60 lines)
    return _source_excerpt(
        "ValueMapper/ValueMapperCore/ValueMapper.cs",
        [(0, 60)],
        ["Lines 1–60: ValueMapper.cs top-level class"],
    )


def build_impl_prompt(task: dict, source_excerpt: str, previous_review: dict | None = None) -> str:
    base = (
        "You are a C# code change assistant. Your ONLY task is to generate a minimal unified diff.\n\n"
        "## Task\n"
        f"Title: {task['title']}\n"
        f"Risk: {task['risk_level']}\n\n"
        "## Source (ValueMapper/ValueMapperCore/ValueMapper.cs)\n\n"
        f"{source_excerpt}\n\n"
        "## Instructions\n"
        "1. Output ONLY a unified diff inside a ```diff code fence. No prose.\n"
        "2. Use standard unified-diff format with file headers (--- a/... +++ b/...).\n"
        "3. Make only the minimum changes needed to satisfy the task title.\n"
        "4. Do not change any lines other than those required by the task.\n"
        "5. If the source is already correct, output an empty diff: ```diff\n```\n"
        "6. CRITICAL: If you cannot produce a valid diff, output exactly: ```diff\n``` "
        "(empty diff). Never write prose explanations. Any response without a ```diff "
        "fence is rejected automatically.\n"
    )
    if previous_review is None:
        return base
    new_warnings = previous_review.get("new_warnings", [])
    findings = previous_review.get("findings", [])
    findings_text = "\n".join(
        f"  [{f.get('severity','?')}] {f.get('file','')}:{f.get('line','')} — {f.get('description','')}"
        for f in findings
    ) or "  (none)"
    warnings_text = "\n".join(f"  {w}" for w in new_warnings) or "  (none)"
    return base + (
        "\n## Previous Review\n"
        f"Result: {previous_review.get('result', 'unknown')}\n"
        f"Summary: {previous_review.get('summary', '')}\n\n"
        f"### Review Findings\n{findings_text}\n\n"
        "## Compiler Evidence from Previous Attempt\n"
        f"New warnings introduced:\n{warnings_text}\n\n"
        "## Required Corrections\n"
        "The previous patch introduced compiler warnings. Analyze each warning carefully.\n"
        "Determine the correct fix that resolves the underlying nullable contract — do not merely\n"
        "suppress warnings without justification or add casts that hide a real type mismatch.\n"
        "If the fix requires adjusting the delegate signature or call sites, ensure runtime behavior\n"
        "is preserved. All introduced warnings must be resolved; do not leave any new warnings.\n"
    )


# ── Diff parsing ──────────────────────────────────────────────────────────────

_HUNK_RE = re.compile(r"^@@\s+-\d", re.MULTILINE)
_DIFF_HEADER_RE = re.compile(r"^(diff --git |--- a/|--- /dev/null)", re.MULTILINE)


def _is_valid_diff(text: str) -> bool:
    """True if text looks like a real unified diff (has a header and at least one hunk)."""
    return bool(_DIFF_HEADER_RE.search(text)) and bool(_HUNK_RE.search(text))


def _classify_response(text: str) -> str:
    """Classify the raw Claude response for diagnostics."""
    stripped = text.strip()
    if not stripped:
        return "empty"
    if stripped.startswith("{") or stripped.startswith("["):
        return "json_blob"
    if "```diff" in stripped:
        return "fenced_diff_malformed"  # fence present but regex didn't capture it
    if "```" in stripped:
        return "generic_fence"
    if _DIFF_HEADER_RE.search(stripped):
        return "plain_diff_no_hunks" if not _HUNK_RE.search(stripped) else "plain_diff"
    return "prose"


def _extract_diff(text: str) -> str | None:
    """Extract a valid unified diff from the response.

    Accepts:
      1. A ```diff ... ``` fenced block (standard).
      2. Any generic ``` ... ``` fenced block whose content is a valid unified diff.
      3. A plain unified diff (starts with 'diff --git' or '--- a/') with at least
         one @@ hunk — returned as-is after stripping leading/trailing whitespace.

    Returns None if no valid diff is found.
    """
    # 1. Fenced ```diff block
    m = re.search(r"```diff\s*\n(.*?)```", text, re.DOTALL)
    if m:
        candidate = m.group(1)
        if _is_valid_diff(candidate):
            return candidate
        # Fence present but content invalid — don't fall through; report clearly
        return None

    # 2. Generic fenced block whose content is a valid unified diff
    m = re.search(r"```[^\n]*\n(.*?)```", text, re.DOTALL)
    if m:
        candidate = m.group(1)
        if _is_valid_diff(candidate):
            return candidate

    # 3. Plain unified diff — the entire response (or the diff portion of it)
    stripped = text.strip()
    if _is_valid_diff(stripped):
        return stripped

    return None


def _diff_rejection_reason(text: str) -> str:
    """Human-readable explanation of why a response was rejected."""
    cls = _classify_response(text)
    n = len(text)
    reasons = {
        "empty": "response was empty",
        "json_blob": f"response was a JSON blob ({n} chars) — model may have ignored the diff instruction",
        "fenced_diff_malformed": f"```diff fence found but content has no valid hunk headers ({n} chars)",
        "generic_fence": f"generic code fence found but content is not a valid unified diff ({n} chars)",
        "plain_diff_no_hunks": f"diff headers found but no @@ hunk markers ({n} chars) — truncated response?",
        "prose": f"response is prose with no diff ({n} chars) — model may have explained rather than diffed",
    }
    return reasons.get(cls, f"unrecognised format '{cls}' ({n} chars)")


def _parse_changed_files(diff_text: str) -> list:
    """Parse ChangedFile list from unified-diff --git headers."""
    files = []
    seen = set()
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            parts = line.split(" ")
            if len(parts) >= 4:
                b_path = parts[-1]
                if b_path.startswith("b/"):
                    b_path = b_path[2:]
                if b_path not in seen:
                    seen.add(b_path)
                    files.append(scope_guard.ChangedFile(path=b_path, status="M"))
    return files


# ── Persistence ───────────────────────────────────────────────────────────────

def save_proposed_patch(conn, task_id: str, diff_text: str,
                        scope_result: scope_guard.ScopeResult,
                        risk_level: str, meta: dict) -> str:
    patch_id = str(uuid.uuid4())
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO proposed_patches "
        "(patch_id, task_id, diff_text, scope_ok, risk_level, "
        "scope_violations, scope_protected, meta_json, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (
            patch_id, task_id, diff_text,
            1 if scope_result.ok else 0,
            risk_level,
            json.dumps(scope_result.violations),
            json.dumps(scope_result.protected_hits),
            json.dumps(meta),
            now,
        ),
    )
    return patch_id


# ── Main entry point ──────────────────────────────────────────────────────────

def run_impl_pilot(conn, cfg: dict, task_id: str, adapter=None, previous_review: dict | None = None) -> dict:
    """
    Generate a proposed patch for an approved implementation task via restricted Sonnet.

    Returns dict: status, patch_id, scope_ok, risk_level, meta, error.
    Status: patch_generated | failed | blocked | quota_exhausted.

    - global dry_run=true is intentionally ignored (this is an explicit manual command).
    - Refused if AUTOMATION_DRY_RUN env is set (automated context guard).
    - One invocation, zero retries.
    - Quota slot consumed regardless of diff quality (matches suggestion pilot convention).
    """
    ir_cfg = cfg.get("impl_runner", {})
    policies = cfg.get("policies", {})
    log = StructuredLogger(cfg["log_dir"])

    def _blocked(msg: str, risk: str = "high") -> dict:
        return {"status": "blocked", "patch_id": None,
                "scope_ok": False, "risk_level": risk, "meta": {}, "error": msg}

    # Pre-lock guards
    check_emergency_stop()

    try:
        task = task_mod.get_task(conn, task_id)
    except task_mod.TaskNotFound as e:
        return _blocked(str(e))

    if task["status"] not in ("approved", "reviewed"):
        return _blocked(
            f"Task is in status '{task['status']}', expected 'approved' or 'reviewed'",
            task.get("risk_level", "high"),
        )

    task_risk = task["risk_level"]

    try:
        cb_mod.check_open(conn)
    except cb_mod.CircuitBreakerOpen as e:
        return _blocked(str(e), task_risk)

    if state_mod.is_paused(conn):
        return _blocked("Controller is paused", task_risk)

    if os.environ.get("AUTOMATION_DRY_RUN", "").lower() in ("1", "true", "yes"):
        return _blocked("AUTOMATION_DRY_RUN is set; impl pilot refused", task_risk)

    # Resolve executable before consuming quota
    if adapter is None:
        exe = resolve_claude_executable()
        if not exe:
            return _blocked("Claude CLI not found; no quota slot consumed", task_risk)
        try:
            verify_pilot_cli(exe)
            verify_subscription_auth(exe)
        except PilotRestrictionError as e:
            return _blocked(str(e), task_risk)
        adapter = PilotClaudeAdapter(exe, model=IMPL_PILOT_MODEL)

    # Acquire global ControllerLock
    with ControllerLock(cfg["lock_path"]):

        check_emergency_stop()
        task = task_mod.get_task(conn, task_id)
        if task["status"] not in ("approved", "reviewed"):
            return _blocked(
                f"Task status changed to '{task['status']}' before lock (expected approved or reviewed)", task_risk
            )
        try:
            cb_mod.check_open(conn)
        except cb_mod.CircuitBreakerOpen as e:
            return _blocked(str(e), task_risk)
        if state_mod.is_paused(conn):
            return _blocked("Controller is paused (re-checked inside lock)", task_risk)

        # Quota check and reserve
        try:
            check_quota(conn, task["task_type"], task["risk_level"], policies)
        except Exception as e:
            err = str(e)
            ta = cfg.get("testing_allowance", {})
            if ta and ta.get("date_ist") == _now_ist().strftime("%Y-%m-%d"):
                err += (
                    " (note: today's temporary testing allowance is included in this limit; "
                    "the normal pilot-mode cap is 1/day)"
                )
            return {"status": "quota_exhausted", "patch_id": None, "scope_ok": False,
                    "risk_level": task_risk, "meta": {}, "error": err}
        reserve_slot(conn, task_id, task["task_type"], policies)

        # Build prompt — excerpt is selected per-task, not hardcoded
        excerpt = _build_source_excerpt(task)
        prompt = build_impl_prompt(task, excerpt, previous_review=previous_review)

        if len(prompt) > IMPL_PILOT_MAX_PROMPT_CHARS:
            return {"status": "failed", "patch_id": None, "scope_ok": False,
                    "risk_level": task_risk, "meta": {},
                    "error": f"Prompt too long: {len(prompt)} chars"}

        # One invocation, no retries
        result = adapter.invoke(
            prompt=prompt,
            model=IMPL_PILOT_MODEL,
            max_turns=IMPL_PILOT_MAX_TURNS,
            timeout=IMPL_PILOT_TIMEOUT_SECONDS,
        )
        meta = getattr(adapter, "last_meta", {})

        if not result.is_success:
            log.log("impl_pilot_invocation_failed", task_id=task_id,
                    error=result.error_msg[:200])
            return {"status": "failed", "patch_id": None, "scope_ok": False,
                    "risk_level": task_risk, "meta": meta,
                    "error": f"Invocation failed: {result.error_msg[:200]}"}

        diff_text = _extract_diff(result.stdout)
        if diff_text is None:
            reason = _diff_rejection_reason(result.stdout)
            log.log("impl_pilot_no_diff", task_id=task_id,
                    response_chars=len(result.stdout),
                    response_format=_classify_response(result.stdout),
                    rejection_reason=reason)
            return {"status": "failed", "patch_id": None, "scope_ok": False,
                    "risk_level": task_risk, "meta": meta,
                    "error": f"No valid diff in Sonnet response: {reason}"}

        # Validate: scope guard
        changed_files = _parse_changed_files(diff_text)
        if changed_files:
            scope_result = scope_guard.check_scope(
                changed_files,
                ir_cfg.get("allowed_impl_paths", []),
                ir_cfg.get("protected_paths", []),
                REPO_ROOT,
            )
        else:
            scope_result = scope_guard.ScopeResult(ok=True)

        # Validate: risk classifier
        classified = classify_diff(diff_text, cfg)

        # Save patch (always — human reviews even on scope violations)
        patch_id = save_proposed_patch(
            conn, task_id, diff_text, scope_result, classified.risk_level, meta
        )
        conn.commit()

        task_mod.update_task_status(conn, task_id, "patch_proposed")

        log.log(
            "impl_pilot_patch_generated",
            task_id=task_id,
            patch_id=patch_id,
            scope_ok=scope_result.ok,
            risk_level=classified.risk_level,
            scope_violations=scope_result.violations,
            meta=meta,
        )

        return {
            "status": "patch_generated",
            "patch_id": patch_id,
            "scope_ok": scope_result.ok,
            "risk_level": classified.risk_level,
            "meta": meta,
            "error": None,
        }
