"""Patch validation: apply diff to a git worktree, run build/test, compare warnings.

Design:
- Creates a temporary git worktree at worktree_base/<patch_id[:8]>
- Records baseline warning count (pre-patch build)
- Applies unified diff via git apply
- Runs dotnet build (post-patch)
- Runs dotnet test; counts pass/fail
- Computes new_warnings and resolved_warnings
- On success: creates attempt + PR draft; sets task to succeeded
- Cleans up worktree on exit (success or failure)
- Requires --human-approved flag; blocked without it
- Blocked if patch scope_ok=0 (scope violations detected)
- Never commits, pushes, or modifies the main worktree
- isolation_verified=false means worktree is advisory only; no production writes
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

from core.emergency import check_emergency_stop
from core.lock import ControllerLock
from core.logger import StructuredLogger
from core.quota import _now_ist
from core.runtime_paths import REPO_ROOT
from core import task as task_mod

DOTNET_BUILD_TIMEOUT = 120
DOTNET_TEST_TIMEOUT = 180
WORKTREE_TIMEOUT = 30


def _resolve_worktree_base(cfg: dict) -> str:
    ir_cfg = cfg.get("impl_runner", {})
    return ir_cfg.get(
        "worktree_base",
        os.path.join(os.path.dirname(REPO_ROOT), "ValueMapper-Automation-Worktrees"),
    )


def _run(cmd: list, cwd: str, timeout: int) -> tuple[int, str, str]:
    """Run a subprocess, return (returncode, stdout, stderr)."""
    try:
        r = subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True,
            timeout=timeout, encoding="utf-8", errors="replace",
        )
        return r.returncode, r.stdout, r.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"Timed out after {timeout}s"
    except Exception as exc:
        return -2, "", str(exc)


def _run_dotnet_build(solution_path: str, cwd: str) -> tuple[bool, list]:
    """Run dotnet build, return (build_ok, warnings_list)."""
    rc, out, err = _run(
        ["dotnet", "build", solution_path, "--configuration", "Release",
         "--no-incremental", "-v", "minimal"],
        cwd=cwd,
        timeout=DOTNET_BUILD_TIMEOUT,
    )
    warnings = _extract_warnings(out + err)
    return rc == 0, warnings


def _run_dotnet_test(cwd: str) -> tuple[bool, int, int]:
    """Run dotnet test, return (tests_ok, passed, total)."""
    rc, out, err = _run(
        ["dotnet", "test", "--configuration", "Release", "--no-build",
         "--verbosity", "minimal"],
        cwd=cwd,
        timeout=DOTNET_TEST_TIMEOUT,
    )
    passed, total = _extract_test_counts(out + err)
    return rc == 0, passed, total


def _apply_patch(patch_file: str, cwd: str) -> tuple[bool, str]:
    """Apply a patch file; return (ok, error_msg)."""
    rc_check, _, err_check = _run(
        ["git", "apply", "--check", patch_file],
        cwd=cwd, timeout=WORKTREE_TIMEOUT,
    )
    if rc_check != 0:
        return False, f"git apply --check failed: {err_check[:300]}"
    rc, _, err = _run(
        ["git", "apply", patch_file],
        cwd=cwd, timeout=WORKTREE_TIMEOUT,
    )
    if rc != 0:
        return False, f"git apply failed: {err[:300]}"
    return True, ""


def _commit_patch(cwd: str, message: str) -> tuple[bool, str]:
    """Stage all and commit in worktree (not pushed, not merged). Return (ok, error)."""
    rc1, _, e1 = _run(["git", "add", "-A"], cwd=cwd, timeout=WORKTREE_TIMEOUT)
    if rc1 != 0:
        return False, f"git add failed: {e1[:200]}"
    rc2, _, e2 = _run(
        ["git", "commit", "--no-gpg-sign", "-m", message],
        cwd=cwd, timeout=WORKTREE_TIMEOUT,
    )
    if rc2 != 0:
        return False, f"git commit failed: {e2[:200]}"
    return True, ""


def _extract_warnings(build_output: str) -> list:
    """Return deduplicated list of warning strings from dotnet build output."""
    warnings = []
    seen = set()
    for line in build_output.splitlines():
        if "warning" in line.lower() and ": warning " in line:
            norm = line.strip()
            if norm not in seen:
                seen.add(norm)
                warnings.append(norm)
    return warnings


def _extract_test_counts(test_output: str) -> tuple[int, int]:
    """Parse passed/total from dotnet test output."""
    passed = 0
    m = re.search(r"(\d+) passed", test_output)
    if m:
        passed = int(m.group(1))
    m2 = re.search(r"(\d+) failed", test_output)
    failed = int(m2.group(1)) if m2 else 0
    return passed, passed + failed


def _create_pr_draft(conn, task_id: str, patch_id: str, diff_text: str,
                     build_meta: dict) -> str:
    draft_id = str(uuid.uuid4())
    now = _now_ist().isoformat()
    title = patch_id
    body = "Automated patch"
    try:
        task = task_mod.get_task(conn, task_id)
        title = task.get("title", patch_id)
        body = f"Automated patch for task: {title}"
    except Exception:
        pass
    # Create a lightweight attempt record (required FK for pr_drafts)
    attempt_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO attempts (attempt_id, task_id, attempt_num, is_retry, started_at) "
        "VALUES (?,?,?,?,?)",
        (attempt_id, task_id, 1, 0, now),
    )
    conn.execute(
        "INSERT INTO pr_drafts "
        "(draft_id, task_id, attempt_id, title, body, changed_files, build_summary, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (draft_id, task_id, attempt_id, title, body,
         json.dumps([]), json.dumps(build_meta), now),
    )
    return draft_id


def run_patch_validator(conn, cfg: dict, patch_id: str,
                        task_id: str | None = None,
                        human_approved: bool = False) -> dict:
    """
    Apply a proposed patch to a git worktree, run build/test, return validation result.

    Returns dict with keys:
      status: validated | failed | blocked
      draft_id, worktree_path, build_ok, test_count, test_total,
      baseline_warnings, post_warnings, new_warnings, resolved_warnings,
      review_pilot_cmd, error
    """
    log = StructuredLogger(cfg["log_dir"])

    def _blocked(msg: str) -> dict:
        return {
            "status": "blocked", "draft_id": None, "worktree_path": None,
            "build_ok": False, "test_count": 0, "test_total": 0,
            "baseline_warnings": [], "post_warnings": [], "new_warnings": [],
            "resolved_warnings": [], "review_pilot_cmd": None, "error": msg,
        }

    def _failed(msg: str, build_ok: bool = False, test_count: int = 0,
                test_total: int = 0, baseline: list = None, post: list = None,
                new: list = None) -> dict:
        return {
            "status": "failed", "draft_id": None, "worktree_path": None,
            "build_ok": build_ok, "test_count": test_count, "test_total": test_total,
            "baseline_warnings": baseline or [], "post_warnings": post or [],
            "new_warnings": new or [], "resolved_warnings": [],
            "review_pilot_cmd": None, "error": msg,
        }

    if not human_approved:
        return _blocked(
            "validate-patch requires --human-approved flag. "
            "Review the patch with 'show-patch <patch_id>' before approving."
        )

    check_emergency_stop()

    # Load patch record
    row = conn.execute(
        "SELECT patch_id, task_id, diff_text, scope_ok, risk_level "
        "FROM proposed_patches WHERE patch_id=?",
        (patch_id,),
    ).fetchone()
    if row is None:
        return _blocked(f"Patch not found: {patch_id}")

    db_task_id = row["task_id"]
    if task_id and task_id != db_task_id:
        return _blocked(
            f"task_id mismatch: arg={task_id}, patch.task_id={db_task_id}"
        )
    task_id = db_task_id
    diff_text = row["diff_text"]
    scope_ok = row["scope_ok"]

    # Block on scope violations — human must correct the patch first
    if not scope_ok:
        return _blocked(
            "Patch has scope violations detected during generation. "
            "Inspect the patch with 'show-patch' and fix scope violations before validating."
        )

    if not diff_text or not diff_text.strip():
        return _blocked("Patch has empty diff; nothing to validate.")

    # Verify task exists and is in an acceptable status
    try:
        task = task_mod.get_task(conn, task_id)
    except task_mod.TaskNotFound as e:
        return _blocked(str(e))

    if task["status"] not in ("patch_proposed", "reviewed"):
        return _blocked(
            f"Task is in status '{task['status']}'; expected 'patch_proposed' or 'reviewed'."
        )

    isolation_ok = cfg.get("isolation_verified", False)
    worktree_base = _resolve_worktree_base(cfg)
    worktree_path = os.path.join(worktree_base, f"validate-{patch_id[:8]}")
    solution_rel = "ValueMapper/ValueMapper.sln"
    solution_path = os.path.join(worktree_path, solution_rel)

    # --- Create worktree ---
    os.makedirs(worktree_base, exist_ok=True)
    if os.path.exists(worktree_path):
        try:
            shutil.rmtree(worktree_path)
        except Exception as e:
            return _blocked(f"Could not remove existing worktree: {e}")

    rc, out, err = _run(
        ["git", "worktree", "add", worktree_path, "HEAD"],
        cwd=REPO_ROOT,
        timeout=WORKTREE_TIMEOUT,
    )
    if rc != 0:
        return _blocked(f"git worktree add failed (rc={rc}): {err[:300]}")

    baseline_warnings = []
    post_warnings = []
    new_warnings = []
    resolved_warnings = []
    keep_worktree = False

    try:
        # --- Baseline build (pre-patch) ---
        _, baseline_warnings = _run_dotnet_build(solution_path, worktree_path)

        # --- Apply patch ---
        patch_file = os.path.join(
            tempfile.gettempdir(), f"automation_patch_{patch_id[:8]}.diff"
        )
        try:
            with open(patch_file, "w", encoding="utf-8") as f:
                f.write(diff_text)
            ok, err_msg = _apply_patch(patch_file, worktree_path)
            if not ok:
                return _failed(err_msg, baseline=baseline_warnings)
        finally:
            try:
                os.remove(patch_file)
            except Exception:
                pass

        # --- Capture commit hash to bind review to exact source revision ---
        _, commit_out, _ = _run(
            ["git", "rev-parse", "HEAD"], cwd=worktree_path, timeout=WORKTREE_TIMEOUT
        )
        base_commit = commit_out.strip() or "unknown"

        # --- Post-patch build ---
        build_ok, post_warnings = _run_dotnet_build(solution_path, worktree_path)

        baseline_set = set(baseline_warnings)
        post_set = set(post_warnings)
        new_warnings = sorted(post_set - baseline_set)
        resolved_warnings = sorted(baseline_set - post_set)

        if not build_ok:
            return _failed(
                "Post-patch build failed",
                build_ok=False,
                baseline=baseline_warnings, post=post_warnings, new=new_warnings,
            )

        # --- Block PR readiness on warning regression ---
        if new_warnings:
            return _failed(
                f"Warning regression: {len(new_warnings)} new compiler warning(s) introduced. "
                f"Fix the patch so no new warnings appear before creating a PR draft. "
                f"First new warning: {new_warnings[0]}",
                build_ok=True,
                baseline=baseline_warnings, post=post_warnings, new=new_warnings,
            )

        # --- Run tests ---
        test_cwd = worktree_path
        test_proj = os.path.join(worktree_path, "ValueMapper/UnitTestXUnitNet6")
        if os.path.isdir(test_proj):
            test_cwd = test_proj

        tests_ok, test_count, test_total = _run_dotnet_test(test_cwd)

        if not tests_ok:
            return _failed(
                f"Tests failed ({test_count}/{test_total} passed)",
                build_ok=True, test_count=test_count, test_total=test_total,
                baseline=baseline_warnings, post=post_warnings, new=new_warnings,
            )

        # --- Create PR draft (only reached if build ok, no regressions, tests pass) ---
        build_meta = {
            "baseline_warning_count": len(baseline_warnings),
            "post_warning_count": len(post_warnings),
            "new_warnings": new_warnings,
            "resolved_warnings": resolved_warnings,
            "test_count": test_count,
            "test_total": test_total,
            "isolation_verified": isolation_ok,
            "base_commit": base_commit,
            "worktree_path": worktree_path,
        }
        with ControllerLock(cfg.get("lock_path", os.path.join(
                os.path.dirname(_HERE), "runtime", "controller.lock"))):
            draft_id = _create_pr_draft(conn, task_id, patch_id, diff_text, build_meta)
            task_mod.update_task_status(conn, task_id, "succeeded")
            conn.commit()

        # Preserve the worktree until publication or explicit cleanup so that
        # review and approval are bound to the exact applied diff and source revision.
        keep_worktree = True

        log.log(
            "patch_validated",
            task_id=task_id, patch_id=patch_id, draft_id=draft_id,
            base_commit=base_commit, test_count=test_count,
        )

        review_pilot_cmd = (
            f"python controller.py review-pilot {task_id} --patch-id {patch_id} "
            f"--test-count {test_count}"
        )

        return {
            "status": "validated",
            "draft_id": draft_id,
            "worktree_path": worktree_path,
            "base_commit": base_commit,
            "build_ok": True,
            "test_count": test_count,
            "test_total": test_total,
            "baseline_warnings": baseline_warnings,
            "post_warnings": post_warnings,
            "new_warnings": new_warnings,
            "resolved_warnings": resolved_warnings,
            "review_pilot_cmd": review_pilot_cmd,
            "error": None,
        }

    finally:
        if not keep_worktree:
            # Remove worktree on failure; keep it on success for review binding.
            try:
                _run(
                    ["git", "worktree", "remove", "--force", worktree_path],
                    cwd=REPO_ROOT, timeout=WORKTREE_TIMEOUT,
                )
            except Exception:
                pass
            if os.path.exists(worktree_path):
                try:
                    shutil.rmtree(worktree_path, ignore_errors=True)
                except Exception:
                    pass
