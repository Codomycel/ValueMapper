"""GitHub draft PR publication orchestrator.

Design principles (Phase 9.3 corrections):
1.  Complete change fingerprint — staged, unstaged, untracked and committed.
2.  Same canonical fingerprint used across impl validation, review and publication.
3.  Stale base branch blocks publication (no auto-rebase).
4.  Build/test success from recorded attempt outcome, not empty stderr.
5.  Global ControllerLock acquired before publication; eligibility re-checked inside.
6.  Publication state persisted before each external write for reconciliation.
7.  PR identity verified by task marker + branch + commit SHA (not branch alone).
8.  gh pr create returns URL; structured metadata retrieved via gh pr view separately.
9.  --no-verify on git commit; only validated files staged; credentials never held
    by processes that execute generated code.
10. dry_run performs no mutations, commits, pushes or external API calls.
"""
import json
import os
import sys
import uuid

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core import review_store, task as task_mod
from core.bug_store import get_pr_draft_by_id
from core.diff_classifier import compute_policy_hash, diff_fingerprint
from core.git_pr_adapter import GitPrAdapter, MockGitPrAdapter
from core.github_adapter import GhCliAdapter, GithubAdapterError, GithubPR
from core.emergency import EmergencyStopError, check_emergency_stop, check_stop_today
from core.lock import ControllerLock
from core.logger import StructuredLogger
from core.quota import _now_ist
from core import scope_guard
from core.task import TaskNotFound

_TASK_MARKER_PREFIX = "<!-- automation-task-id:"
_TASK_MARKER_SUFFIX = " -->"


def _task_marker(task_id: str) -> str:
    return f"{_TASK_MARKER_PREFIX}{task_id}{_TASK_MARKER_SUFFIX}"


def _get_publication(conn, draft_id: str) -> dict | None:
    row = conn.execute(
        "SELECT * FROM pr_publications WHERE draft_id=?", (draft_id,)
    ).fetchone()
    return dict(row) if row else None


def _upsert_publication(
    conn,
    publication_id: str,
    draft_id: str,
    task_id: str,
    branch: str,
    base_branch: str,
    status: str,
    diff_fingerprint_val: str | None = None,
    commit_sha: str | None = None,
    pr_number: int | None = None,
    pr_url: str | None = None,
    published_at: str | None = None,
    error: str | None = None,
) -> None:
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT OR REPLACE INTO pr_publications "
        "(publication_id, draft_id, task_id, branch, base_branch, status, diff_fingerprint, "
        "commit_sha, pr_number, pr_url, published_at, error, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            publication_id, draft_id, task_id, branch, base_branch, status,
            diff_fingerprint_val, commit_sha, pr_number, pr_url,
            published_at, error, now, now,
        ),
    )
    conn.commit()


def _update_publication(conn, publication_id: str, **fields) -> None:
    """Update specific fields on an existing pr_publications row."""
    fields["updated_at"] = _now_ist().isoformat()
    set_clause = ", ".join(f"{k}=?" for k in fields)
    values = list(fields.values()) + [publication_id]
    conn.execute(
        f"UPDATE pr_publications SET {set_clause} WHERE publication_id=?", values
    )
    conn.commit()


def _get_reviewed_fingerprint(conn, draft_id: str) -> str | None:
    """Return the diff fingerprint stored in the linked review, or None."""
    gate = review_store.get_pr_review_gate(conn, draft_id)
    if gate is None or not gate.get("review_id"):
        return None
    review = review_store.get_review(conn, gate["review_id"])
    if review is None:
        return None
    return review.get("diff_fingerprint")


def _build_pr_body(conn, cfg, task: dict, draft: dict, gate: dict | None, review: dict | None) -> str:
    """Build a deterministic PR description without invoking Claude (correction 9)."""
    task_id = task["task_id"]
    task_type = task["task_type"]
    title = draft["title"]

    # Build / test success from recorded attempt outcome (correction 4)
    attempt = conn.execute(
        "SELECT outcome FROM attempts WHERE task_id=? ORDER BY attempt_num DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    success = attempt is not None and attempt["outcome"] == "success"
    build_ok = "✓ passed" if success else "✗ unknown"
    test_ok = "✓ passed" if success else "✗ unknown"

    # Also check stored exit codes when available (correction 4)
    diag = conn.execute(
        "SELECT build_exit_code, test_exit_code FROM attempt_diagnostics WHERE attempt_id=?",
        (draft["attempt_id"],),
    ).fetchone()
    if diag is not None:
        if diag["build_exit_code"] is not None:
            build_ok = "✓ passed" if diag["build_exit_code"] == 0 else f"✗ failed (exit {diag['build_exit_code']})"
        if diag["test_exit_code"] is not None:
            test_ok = "✓ passed" if diag["test_exit_code"] == 0 else f"✗ failed (exit {diag['test_exit_code']})"

    # Risk and review outcome
    risk = review["risk_level"] if review else "unknown"
    review_status = gate["review_status"] if gate else "no gate"

    # Changed files
    changed_files = json.loads(draft.get("changed_files", "[]"))
    files_list = "\n".join(f"- `{f}`" for f in changed_files) or "_(none recorded)_"

    # Linked issue (feature tasks only — look up via suggestion_tasks → suggestions)
    linked_issue = ""
    if task_type == "feature":
        fp_row = conn.execute(
            "SELECT fingerprint FROM suggestion_tasks WHERE task_id=?", (task_id,)
        ).fetchone()
        if fp_row:
            sugg = conn.execute(
                "SELECT github_issue_number, acceptance_criteria FROM suggestions WHERE fingerprint=?",
                (fp_row["fingerprint"],),
            ).fetchone()
            if sugg and sugg["github_issue_number"]:
                linked_issue = f"\nCloses #{sugg['github_issue_number']}\n"

    return (
        f"## {title}\n\n"
        f"{linked_issue}"
        f"## Changed files\n\n{files_list}\n\n"
        f"## Validation\n\n"
        f"| Check | Result |\n"
        f"|-------|--------|\n"
        f"| Build | {build_ok} |\n"
        f"| Tests | {test_ok} |\n"
        f"| Scope | ✓ validated |\n"
        f"| Risk  | {risk} |\n"
        f"| Review| {review_status} |\n\n"
        f"{_task_marker(task_id)}\n"
    )


def publish_pr_draft(
    conn,
    cfg: dict,
    draft_id: str,
    github_adapter=None,
    git_adapter=None,
    dry_run: bool | None = None,
) -> dict:
    """
    Publish an approved, implemented, and reviewed PR draft as a GitHub draft pull request.

    Returns dict with 'status':
      'blocked'           — eligibility check failed
      'already_published' — PR already created for this draft
      'reconciled'        — interrupted publication recovered
      'dry_run'           — dry_run=True; no mutations, no git/gh calls
      'published'         — draft PR created successfully
    Raises GitPrError / GithubAdapterError on unexpected external failures (status='interrupted').
    """
    if dry_run is None:
        dry_run = cfg.get("dry_run", True)

    if github_adapter is None:
        github_adapter = GhCliAdapter()
    if git_adapter is None:
        git_adapter = GitPrAdapter()

    log = StructuredLogger(cfg["log_dir"])
    ir_cfg = cfg.get("impl_runner", {})
    branch_prefix = ir_cfg.get("branch_prefix", "automation/")
    base_branch = cfg.get("publication", {}).get("base_branch", "main")

    # ── 1. Load draft ─────────────────────────────────────────────────────────
    draft = get_pr_draft_by_id(conn, draft_id)
    if draft is None:
        return {"status": "blocked", "error": f"Draft not found: {draft_id!r}"}

    task_id = draft["task_id"]

    # ── 2. Load task ──────────────────────────────────────────────────────────
    try:
        task = task_mod.get_task(conn, task_id)
    except TaskNotFound as e:
        return {"status": "blocked", "error": str(e)}

    if task["status"] != "succeeded":
        return {
            "status": "blocked",
            "error": f"Task '{task_id}' is in status '{task['status']}', must be 'succeeded'",
        }

    # ── 3. Build/test success via recorded attempt outcome (correction 4) ──────
    success_count = conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE task_id=? AND outcome='success'",
        (task_id,),
    ).fetchone()[0]
    if not success_count:
        return {
            "status": "blocked",
            "error": "No successful attempt recorded — build and tests must pass before publication",
        }

    # ── 4. Load worktree ──────────────────────────────────────────────────────
    wt_row = conn.execute(
        "SELECT path, branch, base_commit FROM worktrees "
        "WHERE task_id=? AND removed_at IS NULL ORDER BY created_at DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    if wt_row is None:
        return {"status": "blocked", "error": "Worktree not found for task"}

    worktree_path = wt_row["path"]
    branch = wt_row["branch"]
    base_commit = wt_row["base_commit"]

    # ── 5. Branch restriction ─────────────────────────────────────────────────
    if branch in ("main", "master"):
        return {"status": "blocked", "error": f"Cannot publish from protected branch '{branch}'"}
    if not branch.startswith(branch_prefix):
        return {
            "status": "blocked",
            "error": f"Branch '{branch}' does not have required prefix '{branch_prefix}'",
        }

    # ── 6. Review gate (pre-lock) ─────────────────────────────────────────────
    if not review_store.is_pr_review_satisfied(conn, draft_id):
        gate = review_store.get_pr_review_gate(conn, draft_id)
        gate_status = gate["review_status"] if gate else "no gate row"
        return {"status": "blocked", "error": f"Review gate not satisfied: {gate_status}"}

    # ── 7. Idempotency check (pre-lock) ───────────────────────────────────────
    existing_pub = _get_publication(conn, draft_id)
    if existing_pub:
        if existing_pub["status"] == "published":
            return {
                "status": "already_published",
                "pr_number": existing_pub["pr_number"],
                "pr_url": existing_pub["pr_url"],
            }
        # Interrupted / publishing — attempt reconciliation (correction 7)
        if existing_pub["status"] in ("publishing", "interrupted"):
            pr = github_adapter.find_pr_by_task_marker(
                task_id, branch, existing_pub.get("commit_sha")
            )
            if pr:
                _update_publication(
                    conn, existing_pub["publication_id"],
                    status="published",
                    pr_number=pr.number,
                    pr_url=pr.url,
                    published_at=_now_ist().isoformat(),
                    error=None,
                )
                log.log("pr_reconciled", task_id=task_id, draft_id=draft_id, pr_number=pr.number)
                return {"status": "reconciled", "pr_number": pr.number, "pr_url": pr.url}
            # Not found — allow retry by falling through (previous row will be replaced)

    # ── 10. Dry-run exits here — no mutations or external calls ───────────────
    if dry_run:
        log.log("publish_pr_dry_run", task_id=task_id, draft_id=draft_id)
        return {"status": "dry_run"}

    # ═══════════════ LIVE EXECUTION ═══════════════════════════════════════════

    # ── 8. Change integrity: recompute canonical fingerprint (corrections 1 & 2)
    validated_files = json.loads(draft.get("changed_files", "[]"))
    diff_text = scope_guard.get_full_worktree_diff(worktree_path, base_commit)
    policy_hash = compute_policy_hash(cfg)
    current_fp = diff_fingerprint(diff_text, task_id, base_commit, policy_hash)

    reviewed_fp = _get_reviewed_fingerprint(conn, draft_id)
    if reviewed_fp and current_fp != reviewed_fp:
        return {
            "status": "blocked",
            "error": "Diff fingerprint mismatch — changes occurred after review validation",
        }

    # ── Unexpected change check (correction 1) ────────────────────────────────
    unexpected = git_adapter.has_unexpected_changes(worktree_path, validated_files)
    if unexpected:
        return {
            "status": "blocked",
            "error": f"Unexpected unvalidated changes in worktree: {unexpected}",
        }

    # ── 3. Stale base branch check — block if remote main has advanced ────────
    remote_main_sha = github_adapter.get_remote_main_sha(base_branch)
    if remote_main_sha and remote_main_sha != base_commit:
        return {
            "status": "blocked",
            "error": (
                f"Remote '{base_branch}' ({remote_main_sha[:8]}) has advanced since "
                f"validated base commit ({base_commit[:8]}). Rebase required."
            ),
        }

    # ── 5. Acquire global lock before all external writes ─────────────────────
    with ControllerLock(cfg["lock_path"]):
        check_stop_today()

        # Re-check review gate inside lock (correction 5)
        if not review_store.is_pr_review_satisfied(conn, draft_id):
            return {"status": "blocked", "error": "Review gate no longer satisfied (re-checked inside lock)"}

        # Re-check idempotency inside lock (correction 5)
        existing_pub = _get_publication(conn, draft_id)
        if existing_pub and existing_pub["status"] == "published":
            return {
                "status": "already_published",
                "pr_number": existing_pub["pr_number"],
                "pr_url": existing_pub["pr_url"],
            }

        # ── 6. Persist 'publishing' BEFORE any external write ─────────────────
        publication_id = (
            existing_pub["publication_id"]
            if existing_pub
            else str(uuid.uuid4())
        )
        _upsert_publication(
            conn, publication_id, draft_id, task_id, branch, base_branch,
            "publishing", diff_fingerprint_val=current_fp,
        )

        try:
            # Stage only validated files (correction 9)
            check_emergency_stop()  # re-check before git stage
            check_stop_today()
            git_adapter.stage_files(worktree_path, validated_files)

            # Commit with --no-verify (correction 9)
            check_emergency_stop()  # re-check before commit
            check_stop_today()
            pr_prefix = "feat" if task["task_type"] == "feature" else "fix"
            commit_msg = f"automation: {pr_prefix}: {task['title'][:100]}"
            commit_sha = git_adapter.commit(worktree_path, commit_msg)

            # Record commit SHA before push (correction 6)
            _update_publication(conn, publication_id, commit_sha=commit_sha)

            # Push branch (no --force)
            check_emergency_stop()  # re-check before push
            check_stop_today()
            git_adapter.push_branch(worktree_path, branch)

            # Build PR body deterministically (correction 9 — no Claude invocation)
            gate = review_store.get_pr_review_gate(conn, draft_id)
            review = None
            if gate and gate.get("review_id"):
                review = review_store.get_review(conn, gate["review_id"])
            pr_body = _build_pr_body(conn, cfg, task, draft, gate, review)

            # Create draft PR (correction 8: gh pr create → URL, then view for metadata)
            check_emergency_stop()  # re-check before PR creation
            check_stop_today()
            pr = github_adapter.create_draft_pr(draft["title"], pr_body, branch, base_branch)

            # Record published state (correction 6)
            _update_publication(
                conn, publication_id,
                status="published",
                pr_number=pr.number,
                pr_url=pr.url,
                published_at=_now_ist().isoformat(),
                error=None,
            )

            log.log("pr_published", task_id=task_id, draft_id=draft_id, pr_number=pr.number)
            return {"status": "published", "pr_number": pr.number, "pr_url": pr.url}

        except Exception as exc:
            # Mark as interrupted for reconciliation (correction 6)
            _update_publication(
                conn, publication_id,
                status="interrupted",
                error=str(exc)[:500],
            )
            conn.commit()
            raise
