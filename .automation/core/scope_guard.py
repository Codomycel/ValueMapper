"""Scope validation for implementation worktrees.

Two distinct entry points (correction 11):
  validate_config()   — pre-execution: verify the config paths are well-formed.
  check_scope()       — post-execution: verify actual changed files against allowed paths.

Git output is parsed from NUL-delimited (-z) format to handle filenames with spaces,
tabs, or special characters safely (correction 5).
"""
import fnmatch
import os
import subprocess
from dataclasses import dataclass, field

# Module-level git runner — monkeypatched in tests.
def _git_cmd(args: list[str], cwd: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git"] + args,
        capture_output=True,
        cwd=cwd,
    )


@dataclass
class ChangedFile:
    path: str
    status: str         # XY from porcelain v1, e.g. 'M ', ' M', '??', 'R ', 'D '
    old_path: str | None = None  # source path for renames


@dataclass
class ScopeResult:
    ok: bool
    violations: list[str] = field(default_factory=list)
    protected_hits: list[str] = field(default_factory=list)
    path_traversal_hits: list[str] = field(default_factory=list)
    empty_implementation: bool = False


# ── Pre-execution config validation ──────────────────────────────────────────

def validate_config(cfg: dict) -> list[str]:
    """
    Validate the impl_runner config before any execution.
    Returns a list of error strings; empty means ok.
    """
    errors: list[str] = []
    ir = cfg.get("impl_runner", {})

    allowed = ir.get("allowed_impl_paths", [])
    if not allowed:
        errors.append("impl_runner.allowed_impl_paths is empty; nothing can be changed")

    for p in allowed:
        if os.path.isabs(p) or p.startswith("/") or p.startswith("\\"):
            errors.append(f"allowed_impl_paths entry '{p}' must be a relative path")
        if ".." in p:
            errors.append(f"allowed_impl_paths entry '{p}' must not contain '..'")

    protected = ir.get("protected_paths", [])
    for p in protected:
        if ".." in p and not p.startswith("*"):
            errors.append(f"protected_paths entry '{p}' must not contain '..'")

    return errors


# ── Post-execution change detection ──────────────────────────────────────────

def get_changed_files(worktree_path: str, base_commit: str) -> list[ChangedFile]:
    """
    Return all files changed in worktree_path since base_commit.

    Combines:
    - git diff --name-only -z <base_commit>  (committed changes vs base)
    - git status --porcelain=v1 -z           (uncommitted: staged, unstaged, untracked)
    """
    all_files: dict[str, ChangedFile] = {}

    # Committed changes vs base commit
    diff_result = _git_cmd(
        ["diff", "--name-only", "-z", base_commit],
        cwd=worktree_path,
    )
    if diff_result.returncode == 0 and diff_result.stdout:
        for path in _parse_nul_list(diff_result.stdout):
            if path:
                all_files[path] = ChangedFile(path=path, status="M")

    # Uncommitted changes (staged + unstaged + untracked)
    status_result = _git_cmd(
        ["status", "--porcelain=v1", "-z"],
        cwd=worktree_path,
    )
    if status_result.returncode == 0 and status_result.stdout:
        for cf in _parse_porcelain_v1_nul(status_result.stdout):
            all_files[cf.path] = cf
            if cf.old_path:
                # For renames, also track the old path as deleted
                all_files.setdefault(cf.old_path, ChangedFile(path=cf.old_path, status="D"))

    return list(all_files.values())


def get_full_worktree_diff(worktree_path: str, base_commit: str) -> str:
    """
    Generate a unified diff text covering ALL changes since base_commit:
    committed, staged, unstaged, and untracked files.

    Used as the canonical change fingerprint across impl validation, review,
    and publication (corrections 1 & 2). Staged / uncommitted changes in the
    validated file set are expected and included; only unexpected changes in
    OTHER files trigger a block at publication.
    """
    parts: list[str] = []

    # Committed + staged + unstaged (working-tree diff vs base_commit)
    diff_result = _git_cmd(["diff", base_commit], cwd=worktree_path)
    if diff_result.returncode == 0 and diff_result.stdout:
        text = (diff_result.stdout.decode("utf-8", errors="replace")
                if isinstance(diff_result.stdout, bytes)
                else diff_result.stdout)
        parts.append(text)

    # Untracked files not in .gitignore
    untracked_result = _git_cmd(
        ["ls-files", "--others", "--exclude-standard"],
        cwd=worktree_path,
    )
    if untracked_result.returncode == 0 and untracked_result.stdout:
        raw = (untracked_result.stdout.decode("utf-8", errors="replace")
               if isinstance(untracked_result.stdout, bytes)
               else untracked_result.stdout)
        for rel_path in raw.splitlines():
            if not rel_path:
                continue
            full_path = os.path.join(worktree_path, rel_path)
            try:
                with open(full_path, encoding="utf-8", errors="replace") as fh:
                    content = fh.read()
                lines = content.splitlines()
                hunk = "\n".join(f"+{line}" for line in lines)
                parts.append(
                    f"--- /dev/null\n+++ b/{rel_path}\n"
                    f"@@ -0,0 +1,{len(lines)} @@\n{hunk}\n"
                )
            except OSError:
                pass

    return "\n".join(parts)


def check_scope(
    changed_files: list[ChangedFile],
    allowed_paths: list[str],
    protected_paths: list[str],
    worktree_path: str,
) -> ScopeResult:
    """
    Validate that all changed files are within allowed_paths and outside protected_paths.

    Does NOT treat this as a sandbox — a scope violation immediately marks the task blocked.
    Checks:
    - Empty implementation (no changes) → ok=False, empty_implementation=True
    - Path traversal / symlinks outside worktree → path_traversal_hits
    - Protected paths (exact prefix or glob match) → protected_hits
    - Files outside allowed_impl_paths → violations
    Both source and destination of renames are checked.
    """
    if not changed_files:
        return ScopeResult(ok=False, empty_implementation=True)

    result = ScopeResult(ok=True)
    wt_norm = os.path.normcase(os.path.realpath(worktree_path)) + os.sep

    all_paths = set()
    for cf in changed_files:
        all_paths.add(cf.path)
        if cf.old_path:
            all_paths.add(cf.old_path)

    for rel_path in all_paths:
        # Path traversal check
        abs_path = os.path.normpath(os.path.join(worktree_path, rel_path))
        try:
            real_path = os.path.realpath(abs_path)
        except OSError:
            real_path = abs_path
        real_norm = os.path.normcase(real_path)
        if not (real_norm.startswith(wt_norm) or real_norm == wt_norm.rstrip(os.sep)):
            result.path_traversal_hits.append(rel_path)
            result.ok = False
            continue

        # Protected path check (prefix or glob)
        if _is_protected(rel_path, protected_paths):
            result.protected_hits.append(rel_path)
            result.ok = False
            continue

        # Allowed path check
        if not _is_allowed(rel_path, allowed_paths):
            result.violations.append(rel_path)
            result.ok = False

    return result


# ── Parsers ───────────────────────────────────────────────────────────────────

def _parse_nul_list(output) -> list[str]:
    """Split NUL-terminated output into a list of paths (bytes or str)."""
    if isinstance(output, bytes):
        return [p.decode("utf-8", errors="replace") for p in output.split(b"\x00") if p]
    return [p for p in output.split("\x00") if p]


def _parse_porcelain_v1_nul(output) -> list[ChangedFile]:
    """
    Parse `git status --porcelain=v1 -z` output.

    Format: each entry is NUL-terminated.
    For renames (XY starts with R or C): two consecutive NUL-terminated tokens.
    """
    if isinstance(output, bytes):
        tokens = [t.decode("utf-8", errors="replace") for t in output.split(b"\x00")]
    else:
        tokens = output.split("\x00")

    result = []
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if not entry or len(entry) < 4:
            continue
        xy = entry[:2]
        path = entry[3:]
        # Rename or copy: X is R or C → old path follows as next NUL-delimited token
        if xy[0] in ("R", "C"):
            old_path = tokens[i] if i < len(tokens) else None
            if old_path:
                i += 1
            result.append(ChangedFile(path=path, status=xy, old_path=old_path))
        else:
            result.append(ChangedFile(path=path, status=xy))
    return result


# ── Path helpers ──────────────────────────────────────────────────────────────

def _is_protected(rel_path: str, protected_paths: list[str]) -> bool:
    norm = rel_path.replace("\\", "/")
    base = os.path.basename(norm)
    for pattern in protected_paths:
        pat = pattern.replace("\\", "/")
        if pat.endswith("/"):
            if norm.startswith(pat) or norm == pat.rstrip("/"):
                return True
        elif "*" in pat:
            if fnmatch.fnmatch(base, pat):
                return True
        else:
            if norm == pat or norm.startswith(pat + "/"):
                return True
    return False


def _is_allowed(rel_path: str, allowed_paths: list[str]) -> bool:
    norm = rel_path.replace("\\", "/")
    for allowed in allowed_paths:
        a = allowed.replace("\\", "/")
        if norm.startswith(a):
            return True
    return False
