"""Git worktree lifecycle management with ownership tracking.

Worktrees are created outside the primary repository in a dedicated directory.
Only worktrees recorded in the `worktrees` table are ever removed by this module.
"""
import os
import subprocess
import uuid

from .quota import _now_ist

# Repo root = two levels up from core/
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


class WorktreeError(Exception):
    pass


# Module-level git command runner — monkeypatched in tests.
def _git_cmd(args: list[str], cwd: str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git"] + args,
        capture_output=True,
        text=True,
        cwd=cwd or _REPO_ROOT,
        check=check,
    )


def _resolve_worktree_base(cfg: dict) -> str:
    """Resolve worktree_base to an absolute real path and verify it's outside the repo.

    Uses os.path.realpath() to follow symlinks and Windows directory junctions so a
    junction pointing inside the repo is rejected even if the configured path looks external.
    """
    base = cfg.get("impl_runner", {}).get("worktree_base", "../automation-worktrees")
    if os.path.isabs(base):
        abs_base = os.path.normpath(base)
    else:
        abs_base = os.path.normpath(os.path.join(_REPO_ROOT, base))

    # Resolve symlinks and Windows junctions before comparing against repo root
    real_base = os.path.realpath(abs_base)
    real_repo = os.path.realpath(_REPO_ROOT)

    repo_norm = os.path.normcase(real_repo) + os.sep
    base_norm = os.path.normcase(real_base)
    if base_norm.startswith(repo_norm) or base_norm == os.path.normcase(real_repo):
        raise WorktreeError(
            f"worktree_base '{abs_base}' resolves inside the repository root '{real_repo}'. "
            "Set a path like '../ValueMapper-Automation-Worktrees' in config."
        )
    return abs_base


def _get_head_commit() -> str:
    """Return the current HEAD commit SHA (immutable base for worktrees)."""
    result = _git_cmd(["rev-parse", "--verify", "HEAD"])
    return result.stdout.strip()


def create_worktree(conn, cfg: dict, task_id: str, branch_prefix: str | None = None) -> tuple[str, str]:
    """
    Create an isolated git worktree for task_id.

    Returns (worktree_path, worktree_id).
    Worktree is created at base_commit (HEAD at time of call) on a new branch.
    branch_prefix overrides cfg["impl_runner"]["branch_prefix"] when provided.
    """
    base_commit = _get_head_commit()
    worktree_base = _resolve_worktree_base(cfg)
    if branch_prefix is None:
        branch_prefix = cfg.get("impl_runner", {}).get("branch_prefix", "automation/fix-")
    branch = f"{branch_prefix}{task_id[:8]}"
    worktree_path = os.path.join(worktree_base, f"fix-{task_id[:8]}")
    worktree_path = os.path.normpath(worktree_path)

    os.makedirs(worktree_base, exist_ok=True)

    result = _git_cmd(
        ["worktree", "add", worktree_path, "-b", branch, base_commit],
        check=False,
    )
    if result.returncode != 0:
        raise WorktreeError(
            f"git worktree add failed: {result.stderr.strip()}"
        )

    worktree_id = str(uuid.uuid4())
    now = _now_ist().isoformat()
    conn.execute(
        "INSERT INTO worktrees (worktree_id, task_id, path, branch, base_commit, created_at) "
        "VALUES (?,?,?,?,?,?)",
        (worktree_id, task_id, worktree_path, branch, base_commit, now),
    )
    conn.commit()
    return worktree_path, worktree_id


def get_existing_worktree(conn, task_id: str) -> dict | None:
    """Return the active worktree row for task_id, or None if none exists."""
    row = conn.execute(
        "SELECT * FROM worktrees WHERE task_id=? AND removed_at IS NULL ORDER BY created_at DESC LIMIT 1",
        (task_id,),
    ).fetchone()
    return dict(row) if row else None


def remove_worktree(conn, worktree_id: str, force: bool = False) -> None:
    """
    Remove a worktree that is owned by this controller.

    Without force=True, refuses if the worktree has uncommitted or staged changes.
    Sets removed_at; never deletes worktrees not in the worktrees table.
    """
    row = conn.execute(
        "SELECT * FROM worktrees WHERE worktree_id=?", (worktree_id,)
    ).fetchone()
    if row is None:
        raise WorktreeError(f"Worktree '{worktree_id}' not found in ownership table")
    if row["removed_at"] is not None:
        return  # already removed

    path = row["path"]

    if not force and os.path.isdir(path):
        # Check for uncommitted changes — refuse removal if present
        status = _git_cmd(["status", "--porcelain", "-z"], cwd=path, check=False)
        if status.returncode == 0 and status.stdout.strip():
            raise WorktreeError(
                f"Worktree '{path}' has uncommitted changes. "
                "Pass force=True or clean the worktree manually before removing."
            )

    if os.path.isdir(path):
        rm_args = ["worktree", "remove", "--force", path] if force else ["worktree", "remove", path]
        result = _git_cmd(rm_args, check=False)
        if result.returncode != 0:
            raise WorktreeError(f"git worktree remove failed: {result.stderr.strip()}")

    now = _now_ist().isoformat()
    conn.execute(
        "UPDATE worktrees SET removed_at=? WHERE worktree_id=?", (now, worktree_id)
    )
    conn.commit()


def list_owned_worktrees(conn) -> list[dict]:
    """Return all worktrees owned by this controller (removed or not)."""
    rows = conn.execute(
        "SELECT * FROM worktrees ORDER BY created_at DESC"
    ).fetchall()
    return [dict(r) for r in rows]


def recover_missing_worktrees(conn) -> int:
    """
    For worktrees where removed_at IS NULL but path no longer exists on disk,
    mark them as removed. Returns count of rows updated.
    """
    rows = conn.execute(
        "SELECT worktree_id, path FROM worktrees WHERE removed_at IS NULL"
    ).fetchall()
    count = 0
    now = _now_ist().isoformat()
    for row in rows:
        if not os.path.isdir(row["path"]):
            conn.execute(
                "UPDATE worktrees SET removed_at=? WHERE worktree_id=?",
                (now, row["worktree_id"]),
            )
            count += 1
    if count:
        conn.commit()
    return count
