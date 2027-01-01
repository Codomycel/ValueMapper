"""Git adapter for PR publication operations.

Keeps publication-specific git operations separate from the Claude adapter and
generated-code execution so that GitHub credentials are never held by the same
process that runs untrusted code (correction 9).

All commits use --no-verify to skip client-side hooks that could execute untrusted
code from the worktree.  Only explicitly validated files are staged (correction 9).
"""
import subprocess

from .attribution import attribution
from .emergency import check_stop_today
from .github_identity import IdentityError, verify_push_remote, verify_write_identity

_GIT = "git"


class GitPrError(Exception):
    pass


class GitPrAdapter:
    """Real adapter. Uses subprocess git with --no-verify for all commit operations."""

    def stage_files(self, worktree_path: str, files: list[str]) -> None:
        """Stage exactly the validated files. Never stages unvalidated paths."""
        if not files:
            raise GitPrError("No files to stage")
        result = subprocess.run(
            [_GIT, "add", "--"] + list(files),
            capture_output=True, text=True, cwd=worktree_path,
        )
        if result.returncode != 0:
            raise GitPrError(f"git add failed: {result.stderr.strip()}")

    def commit(self, worktree_path: str, message: str) -> str:
        """Commit staged changes using --no-verify (bypass untrusted hooks).
        Returns new HEAD SHA."""
        if attribution(message):
            raise GitPrError("Commit message carries AI attribution")
        result = subprocess.run(
            [_GIT, "commit", "--no-verify", "-m", message],
            capture_output=True, text=True, cwd=worktree_path,
        )
        if result.returncode != 0:
            raise GitPrError(f"git commit failed: {result.stderr.strip()}")
        sha = self.get_local_sha(worktree_path)
        if sha is None:
            raise GitPrError("Cannot resolve HEAD SHA after commit")
        return sha

    def push_branch(self, worktree_path: str, branch: str) -> None:
        """Push branch to origin. No --force, no direct main/master."""
        if branch in ("main", "master"):
            raise GitPrError(f"Cannot push to protected branch '{branch}'")
        check_stop_today()
        try:
            verify_write_identity()
            verify_push_remote(worktree_path)
        except IdentityError as e:
            raise GitPrError(str(e))
        result = subprocess.run(
            [_GIT, "push", "origin", branch],
            capture_output=True, text=True, cwd=worktree_path,
        )
        if result.returncode != 0:
            raise GitPrError(f"git push failed: {result.stderr.strip()}")

    def get_local_sha(self, worktree_path: str) -> str | None:
        result = subprocess.run(
            [_GIT, "rev-parse", "HEAD"],
            capture_output=True, text=True, cwd=worktree_path,
        )
        if result.returncode != 0:
            return None
        return result.stdout.strip()

    def has_unexpected_changes(
        self,
        worktree_path: str,
        validated_files: list[str],
    ) -> list[str]:
        """
        Return files with changes that are NOT in the validated set.

        Staged, unstaged, and untracked changes within validated_files are
        expected (correction 1). Only modifications to OTHER files are unexpected.
        """
        from core.scope_guard import _git_cmd
        result = _git_cmd(["status", "--porcelain=v1", "-z"], cwd=worktree_path)
        if result.returncode != 0 or not result.stdout:
            return []
        raw = (result.stdout.decode("utf-8", errors="replace")
               if isinstance(result.stdout, bytes) else result.stdout)
        changed = set()
        for entry in raw.split("\0"):
            if len(entry) >= 3:
                path = entry[3:].strip()
                if path:
                    changed.add(path)
        validated_set = set(validated_files)
        return sorted(changed - validated_set)


class MockGitPrAdapter:
    """Injectable mock for tests — records calls, never runs git."""

    def __init__(
        self,
        local_sha: str = "abc1234def5678",
        unexpected_files: list | None = None,
        commit_error: str | None = None,
        push_error: str | None = None,
    ):
        self._sha = local_sha
        self._unexpected_files = list(unexpected_files or [])
        self._commit_error = commit_error
        self._push_error = push_error
        self.calls: list[tuple] = []

    def stage_files(self, worktree_path: str, files: list[str]) -> None:
        self.calls.append(("stage_files", worktree_path, tuple(files)))

    def commit(self, worktree_path: str, message: str) -> str:
        self.calls.append(("commit", worktree_path, message))
        if self._commit_error:
            raise GitPrError(self._commit_error)
        return self._sha

    def push_branch(self, worktree_path: str, branch: str) -> None:
        self.calls.append(("push_branch", worktree_path, branch))
        if self._push_error:
            raise GitPrError(self._push_error)

    def get_local_sha(self, worktree_path: str) -> str | None:
        self.calls.append(("get_local_sha", worktree_path))
        return self._sha

    def has_unexpected_changes(
        self,
        worktree_path: str,
        validated_files: list[str],
    ) -> list[str]:
        self.calls.append(("has_unexpected_changes", worktree_path, tuple(validated_files)))
        return self._unexpected_files
