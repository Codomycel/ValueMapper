"""Pre-activation preflight checks for the ValueMapper automation controller.

Design:
- Never raises — all errors are captured as 'fail' results.
- Never exposes credentials or secrets in output.
- Distinguishes Claude CLI installation, auth readiness, and isolation readiness.
  Preflight CANNOT verify isolation is established — it only reports what to check.
- No paid API fallback check.
- Checks both .NET 6 (library + tests) and .NET 8 (benchmarks).
"""
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

_HERE = os.path.dirname(os.path.abspath(__file__))


@dataclass
class CheckResult:
    name: str
    status: str    # 'pass' | 'warn' | 'fail'
    detail: str


def _run(cmd: list[str], timeout: int = 10) -> tuple[int, str, str]:
    """Run a subprocess; return (returncode, stdout, stderr). Never raises."""
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return -1, "", f"command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return -1, "", f"timed out after {timeout}s"
    except Exception as exc:
        return -1, "", str(exc)


def check_python() -> CheckResult:
    """Python ≥ 3.11 required."""
    major, minor = sys.version_info[:2]
    ver = f"{major}.{minor}.{sys.version_info[2]}"
    if major >= 3 and minor >= 11:
        return CheckResult("python", "pass", f"Python {ver}")
    return CheckResult("python", "fail", f"Python {ver} — need ≥ 3.11")


def check_git() -> CheckResult:
    rc, out, err = _run(["git", "--version"])
    if rc == 0:
        return CheckResult("git", "pass", out.split("\n")[0])
    return CheckResult("git", "fail", f"git not found: {err}")


def check_gh_cli() -> CheckResult:
    rc, out, _ = _run(["gh", "--version"])
    if rc == 0:
        return CheckResult("gh_cli", "pass", out.split("\n")[0])
    return CheckResult("gh_cli", "fail", "gh CLI not found — install from https://cli.github.com")


def check_gh_auth() -> CheckResult:
    """Check GitHub CLI auth status. Never exposes tokens or secrets in output."""
    rc, out, err = _run(["gh", "auth", "status"])
    if rc == 0:
        # Redact any lines containing token/secret patterns
        safe = "\n".join(
            line for line in out.splitlines()
            if not any(kw in line.lower() for kw in ("token", "secret", "key", "oauth"))
        )
        return CheckResult("gh_auth", "pass", safe or "authenticated")
    return CheckResult("gh_auth", "warn",
                       "gh auth status failed — run 'gh auth login' before live activation")


def check_claude_installed() -> CheckResult:
    """Check if Claude CLI is on PATH. Does not check auth."""
    rc, out, _ = _run(["claude", "--version"])
    if rc == 0:
        return CheckResult("claude_installed", "pass", out.split("\n")[0])
    # Try 'claude-code' alias
    rc2, out2, _ = _run(["claude-code", "--version"])
    if rc2 == 0:
        return CheckResult("claude_installed", "pass", out2.split("\n")[0])
    return CheckResult("claude_installed", "fail",
                       "Claude CLI not found — install from https://claude.ai/code")


def check_claude_auth() -> CheckResult:
    """Check Claude CLI authentication readiness. Does not expose keys.

    Runs 'claude auth status' if available; otherwise reports as warn.
    No paid API fallback.
    """
    rc, out, err = _run(["claude", "auth", "status"])
    if rc == 0:
        # Strip any credential-like data from output
        safe = "\n".join(
            line for line in out.splitlines()
            if not any(kw in line.lower() for kw in ("key", "token", "secret", "api"))
        )
        return CheckResult("claude_auth", "pass", safe or "auth status ok")
    # 'claude auth status' may not exist in all versions
    return CheckResult("claude_auth", "warn",
                       "Cannot verify Claude auth status automatically. "
                       "Ensure ANTHROPIC_API_KEY is set and valid before live activation. "
                       "No paid API fallback — Claude Team Standard plan required.")


def check_claude_isolation() -> CheckResult:
    """Report isolation requirements. Preflight cannot verify isolation — only document it.

    Removing Claude environment variables alone does NOT establish isolation.
    See README — Security Model for the full checklist.
    """
    return CheckResult(
        "claude_isolation",
        "warn",
        "Isolation cannot be verified by preflight. "
        "Before credentialed publication: audit .git/hooks/, .gitattributes filters, "
        "and git config for hooks path overrides. "
        "Run publication in a separate process with no ANTHROPIC_API_KEY. "
        "See README — Security Model.",
    )


def check_dotnet() -> CheckResult:
    """Check .NET SDK availability for net6.0 (library/tests) and net8.0 (benchmarks)."""
    rc, out, _ = _run(["dotnet", "--list-sdks"])
    if rc != 0:
        return CheckResult("dotnet", "fail", ".NET SDK not found — install from https://dotnet.microsoft.com")

    sdks = out.splitlines()
    has_6 = any(line.startswith("6.") for line in sdks)
    has_8 = any(line.startswith("8.") for line in sdks)

    if has_6 and has_8:
        status = "pass"
        detail = f"Found SDKs: {', '.join(l.split()[0] for l in sdks)}"
    elif has_6:
        status = "warn"
        detail = f"net6.0 OK but net8.0 missing (benchmarks need it). SDKs: {out[:100]}"
    elif has_8:
        status = "warn"
        detail = f"net8.0 OK but net6.0 missing (library/tests need it). SDKs: {out[:100]}"
    else:
        status = "fail"
        detail = f"Neither net6.0 nor net8.0 SDK found. Installed: {out[:100] or 'none'}"
    return CheckResult("dotnet", status, detail)


def check_config_paths(cfg: dict) -> CheckResult:
    """Check that configured directories are writable."""
    issues = []
    for key in ("db_path", "lock_path", "log_dir"):
        path = cfg.get(key, "")
        parent = os.path.dirname(os.path.abspath(path)) if key != "log_dir" else os.path.abspath(path)
        try:
            os.makedirs(parent, exist_ok=True)
            test_file = os.path.join(parent, ".preflight_write_test")
            with open(test_file, "w") as f:
                f.write("x")
            os.remove(test_file)
        except Exception as exc:
            issues.append(f"{key}: {exc}")
    if issues:
        return CheckResult("config_paths", "fail", "; ".join(issues))
    return CheckResult("config_paths", "pass", "db, lock, and log directories writable")


def check_worktree_base(cfg: dict) -> CheckResult:
    """Check the worktree base directory is accessible."""
    base = cfg.get("impl_runner", {}).get("worktree_base", "../automation-worktrees")
    abs_base = os.path.abspath(os.path.join(_HERE, base))
    if os.path.isdir(abs_base):
        return CheckResult("worktree_base", "pass", abs_base)
    try:
        os.makedirs(abs_base, exist_ok=True)
        return CheckResult("worktree_base", "pass", f"created: {abs_base}")
    except Exception as exc:
        return CheckResult("worktree_base", "warn", f"Cannot create {abs_base}: {exc}")


def check_isolation_flags(cfg: dict) -> CheckResult:
    """Warn if isolation_verified is set True — it should stay False until ready."""
    impl_iv = cfg.get("impl_runner", {}).get("isolation_verified", False)
    review_iv = cfg.get("code_reviewer", {}).get("isolation_verified", False)
    if impl_iv or review_iv:
        return CheckResult("isolation_flags", "warn",
                           "isolation_verified is True — live AI calls will be attempted. "
                           "Ensure isolation setup is complete before enabling.")
    return CheckResult("isolation_flags", "pass", "isolation_verified=false (safe default)")


def check_dry_run(cfg: dict) -> CheckResult:
    """Warn if dry_run is False."""
    if cfg.get("dry_run", True):
        return CheckResult("dry_run", "pass", "dry_run=true (no live writes)")
    return CheckResult("dry_run", "warn",
                       "dry_run=false — live GitHub writes and git operations are enabled")


def check_git_hooks(cfg: dict) -> CheckResult:
    """Warn if executable git hooks exist in the main repo (publication security)."""
    repo_root = os.path.abspath(os.path.join(_HERE, ".."))
    hooks_dir = os.path.join(repo_root, ".git", "hooks")
    if not os.path.isdir(hooks_dir):
        return CheckResult("git_hooks", "pass", "No .git/hooks directory found")
    dangerous = []
    for hook in os.listdir(hooks_dir):
        hook_path = os.path.join(hooks_dir, hook)
        if os.path.isfile(hook_path) and os.access(hook_path, os.X_OK) and not hook.endswith(".sample"):
            dangerous.append(hook)
    if dangerous:
        return CheckResult("git_hooks", "warn",
                           f"Executable hooks found: {', '.join(dangerous)}. "
                           "Review before credentialed publication. "
                           "--no-verify bypasses pre-commit hooks but NOT filters or gitattributes.")
    return CheckResult("git_hooks", "pass", "No executable hooks in .git/hooks")


# Map of check name → function (some take cfg)
_CHECKS_NO_CFG = {
    "python": check_python,
    "git": check_git,
    "gh_cli": check_gh_cli,
    "gh_auth": check_gh_auth,
    "claude_installed": check_claude_installed,
    "claude_auth": check_claude_auth,
    "claude_isolation": check_claude_isolation,
    "dotnet": check_dotnet,
}

_CHECKS_WITH_CFG = {
    "config_paths": check_config_paths,
    "worktree_base": check_worktree_base,
    "isolation_flags": check_isolation_flags,
    "dry_run": check_dry_run,
    "git_hooks": check_git_hooks,
}

ALL_CHECKS = list(_CHECKS_NO_CFG) + list(_CHECKS_WITH_CFG)


def run_preflight(cfg: dict, checks: list[str] | None = None) -> list[CheckResult]:
    """Run each check; return results. Never raises — all errors become 'fail'."""
    names = checks if checks else ALL_CHECKS
    results = []
    for name in names:
        try:
            if name in _CHECKS_NO_CFG:
                result = _CHECKS_NO_CFG[name]()
            elif name in _CHECKS_WITH_CFG:
                result = _CHECKS_WITH_CFG[name](cfg)
            else:
                result = CheckResult(name, "fail", f"Unknown check: {name!r}")
        except Exception as exc:
            result = CheckResult(name, "fail", f"Check error: {exc}")
        results.append(result)
    return results
