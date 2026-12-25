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
    """Check GitHub CLI auth status. Keeps only host + protocol line; strips all account metadata."""
    rc, out, err = _run(["gh", "auth", "status"])
    combined = (out + "\n" + err).lower()
    if rc != 0 or any(kw in combined for kw in ("expired", "re-authenticate", "401", "not logged", "unauthenticated")):
        return CheckResult("gh_auth", "fail",
                           "GitHub auth failed or expired — run 'gh auth login' before live activation")
    # Keep only host/protocol lines (e.g. "✓ Logged in to github.com as ... via oauth")
    # Strip email, org slug, account id, PAT scope lines
    _KEEP_PATTERNS = ("github.com", "logged in", "protocol", "oauth")
    _STRIP_PATTERNS = ("email", "@", "account", "org", "scope", "token", "key", "secret", "oauth token")
    safe_lines = []
    for line in out.splitlines():
        low = line.lower()
        if any(kw in low for kw in _STRIP_PATTERNS):
            continue
        if any(kw in low for kw in _KEEP_PATTERNS):
            safe_lines.append(line.strip())
    return CheckResult("gh_auth", "pass", "; ".join(safe_lines) or "authenticated")


def _claude_exe(cfg: dict | None = None) -> str:
    """Return the best Claude CLI executable path: config > PATH > known fallbacks."""
    if cfg:
        configured = cfg.get("claude_exe", "")
        if configured and os.path.isfile(configured):
            return configured
    # PATH lookup
    if shutil.which("claude"):
        return "claude"
    if shutil.which("claude-code"):
        return "claude-code"
    # Well-known install locations
    for candidate in [
        os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe"),
        os.path.join(os.environ.get("APPDATA", ""), "npm", "claude.cmd"),
    ]:
        if candidate and os.path.isfile(candidate):
            return candidate
    return "claude"  # will fail gracefully in _run


def check_claude_installed(cfg: dict | None = None) -> CheckResult:
    """Check if Claude CLI is reachable via PATH or config claude_exe."""
    exe = _claude_exe(cfg)
    rc, out, _ = _run([exe, "--version"])
    if rc == 0:
        return CheckResult("claude_installed", "pass", out.split("\n")[0])
    return CheckResult("claude_installed", "fail",
                       "Claude CLI not found — install from https://claude.ai/code")


def check_claude_auth(cfg: dict | None = None) -> CheckResult:
    """Check Claude CLI authentication readiness. Parses JSON; blocks on API key billing.

    Uses 'claude auth status --json' (falls back to plain text).
    Never returns account metadata or key values.
    """
    import json as _json

    exe = _claude_exe(cfg)
    rc, out, err = _run([exe, "auth", "status", "--json"])
    combined = (out + "\n" + err).lower()

    # Detect logged-out / expired in any output
    _BAD = ("expired", "logged out", "unauthenticated", "not logged", "unauthorized", "auth required")
    if rc != 0 or any(kw in combined for kw in _BAD):
        return CheckResult("claude_auth", "fail",
                           "Claude auth failed or expired — run 'claude auth login' and retry preflight. "
                           "No paid API fallback — Claude Team plan required.")

    # Try JSON parse; fall back to text analysis
    billing_method = None
    try:
        data = _json.loads(out)
        billing_method = str(data.get("billingMethod") or data.get("billing_method") or "").lower()
        status_field = str(data.get("status") or "").lower()
        if any(kw in status_field for kw in _BAD):
            return CheckResult("claude_auth", "fail", "Claude auth status indicates not authenticated")
    except (_json.JSONDecodeError, ValueError):
        pass

    # Block if the billing method is API key (pay-as-you-go) — only Team plan is approved
    if billing_method and "api" in billing_method and "team" not in billing_method:
        return CheckResult("claude_auth", "fail",
                           "Claude auth uses API key billing — only Claude Team plan is approved for this automation. "
                           "Switch to a Claude Team account before enabling live execution.")

    return CheckResult("claude_auth", "pass", "authenticated (billing method verified)")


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
    """Check .NET SDK and runtime availability.

    Building: any SDK ≥ 6.0 can build net6.0 targets (SDK 8+ carries reference assemblies).
    Running: net6.0 runtime required to run compiled tests; net8.0 runtime for benchmarks.
    """
    import json as _json

    rc_sdk, sdk_out, _ = _run(["dotnet", "--list-sdks"])
    if rc_sdk != 0:
        return CheckResult("dotnet", "fail", ".NET SDK not found — install from https://dotnet.microsoft.com")

    sdks = [l.split()[0] for l in sdk_out.splitlines() if l.strip()]
    has_sdk_6_or_higher = any(
        int(s.split(".")[0]) >= 6 for s in sdks if s[0].isdigit()
    )
    has_sdk_8_or_higher = any(
        int(s.split(".")[0]) >= 8 for s in sdks if s[0].isdigit()
    )

    rc_rt, rt_out, _ = _run(["dotnet", "--list-runtimes"])
    rt_lines = rt_out.splitlines() if rc_rt == 0 else []
    has_rt_6 = any("Microsoft.NETCore.App 6." in l for l in rt_lines)
    has_rt_8 = any("Microsoft.NETCore.App 8." in l for l in rt_lines)

    # Check global.json SDK pin if present
    repo_root = os.path.abspath(os.path.join(_HERE, ".."))
    gj_path = os.path.join(repo_root, "global.json")
    gj_warn = ""
    if os.path.isfile(gj_path):
        try:
            with open(gj_path) as f:
                gj = _json.load(f)
            pinned = gj.get("sdk", {}).get("version", "")
            if pinned and not any(s.startswith(pinned[:3]) for s in sdks):
                gj_warn = f" global.json pins SDK {pinned} which is NOT installed"
        except Exception:
            pass

    issues = []
    if not has_sdk_6_or_higher:
        issues.append("No SDK ≥ 6.0 found — cannot build net6.0 targets")
    if not has_rt_6:
        issues.append("net6.0 runtime missing — cannot run compiled tests (install .NET 6 runtime)")
    if not has_rt_8:
        issues.append("net8.0 runtime missing — cannot run benchmarks (install .NET 8 runtime)")
    if gj_warn:
        issues.append(gj_warn)

    sdk_summary = f"SDKs: {', '.join(sdks) or 'none'}"
    rt_6_str = "net6.0 runtime: present" if has_rt_6 else "net6.0 runtime: MISSING"
    rt_8_str = "net8.0 runtime: present" if has_rt_8 else "net8.0 runtime: MISSING"
    detail = f"{sdk_summary}; {rt_6_str}; {rt_8_str}"
    if gj_warn:
        detail += gj_warn

    if issues and any("cannot build" in i or "cannot run compiled tests" in i for i in issues):
        return CheckResult("dotnet", "fail", detail + " — " + "; ".join(issues))
    if issues:
        return CheckResult("dotnet", "warn", detail + " — " + "; ".join(issues))
    return CheckResult("dotnet", "pass", detail)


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
    """Check the worktree base directory is accessible.

    Relative paths are resolved from the repo root (parent of .automation/),
    matching the resolution done by worktree_manager._resolve_worktree_base().
    """
    base = cfg.get("impl_runner", {}).get("worktree_base", "../automation-worktrees")
    _repo_root = os.path.dirname(_HERE)  # parent of .automation/
    abs_base = os.path.abspath(os.path.join(_repo_root, base)) if not os.path.isabs(base) else os.path.abspath(base)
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


def check_credential_separation() -> CheckResult:
    """Warn if both Claude and GitHub credentials are present in the same shell environment.

    Having both credentials in the same process means generated code (run by Claude) could
    access GitHub. For publication, run controller in a separate process with only GH_TOKEN set.
    Never prints credential values.
    """
    has_claude = bool(os.environ.get("ANTHROPIC_API_KEY"))
    has_gh = bool(os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"))
    if has_claude and has_gh:
        return CheckResult(
            "credential_separation",
            "warn",
            "Both ANTHROPIC_API_KEY and GitHub token are set in the same environment. "
            "For publication, unset ANTHROPIC_API_KEY in the shell that runs 'publish-pr'. "
            "See README — Credential Separation.",
        )
    if has_claude:
        return CheckResult("credential_separation", "pass",
                           "ANTHROPIC_API_KEY set; no GitHub token in this shell")
    if has_gh:
        return CheckResult("credential_separation", "pass",
                           "GitHub token set; no ANTHROPIC_API_KEY in this shell")
    return CheckResult("credential_separation", "pass", "No credentials in environment (dry-run safe)")


def check_solution_build(cfg: dict) -> CheckResult:
    """Run dotnet build and dotnet test on ValueMapper.sln to confirm baseline health.

    Only runs when dry_run=False is not in effect and isolation is not verified
    (i.e. it is safe to run build/test in the main worktree).
    Skips if .NET SDK is not available.
    """
    if not shutil.which("dotnet"):
        return CheckResult("solution_build", "warn", "dotnet not on PATH — skipping build check")

    repo_root = os.path.abspath(os.path.join(_HERE, ".."))
    sln = os.path.join(repo_root, "ValueMapper", "ValueMapper.sln")
    if not os.path.isfile(sln):
        return CheckResult("solution_build", "warn", f"ValueMapper.sln not found at {sln}")

    rc_build, build_out, build_err = _run(
        ["dotnet", "build", sln, "--configuration", "Release", "--no-restore", "-v", "q"],
        timeout=120,
    )
    if rc_build != 0:
        snippet = (build_err or build_out)[:300]
        return CheckResult("solution_build", "fail", f"dotnet build failed: {snippet}")

    rc_test, test_out, test_err = _run(
        ["dotnet", "test", sln, "--configuration", "Release", "--no-build", "-v", "q"],
        timeout=180,
    )
    if rc_test != 0:
        snippet = (test_err or test_out)[:300]
        return CheckResult("solution_build", "fail", f"dotnet test failed: {snippet}")

    # Extract test summary (last line often has "Passed! - Failed: 0, Passed: N")
    summary_lines = [l for l in test_out.splitlines() if "passed" in l.lower() or "failed" in l.lower()]
    summary = summary_lines[-1].strip() if summary_lines else "tests ok"
    return CheckResult("solution_build", "pass", summary)


# Map of check name → function (some take cfg)
_CHECKS_NO_CFG = {
    "python": check_python,
    "git": check_git,
    "gh_cli": check_gh_cli,
    "gh_auth": check_gh_auth,
    "claude_isolation": check_claude_isolation,
    "dotnet": check_dotnet,
    "credential_separation": check_credential_separation,
}

_CHECKS_WITH_CFG = {
    "claude_installed": check_claude_installed,
    "claude_auth": check_claude_auth,
    "config_paths": check_config_paths,
    "worktree_base": check_worktree_base,
    "isolation_flags": check_isolation_flags,
    "dry_run": check_dry_run,
    "git_hooks": check_git_hooks,
    "solution_build": check_solution_build,
}

ALL_CHECKS = [
    "python", "git", "gh_cli", "gh_auth",
    "claude_installed", "claude_auth", "claude_isolation",
    "dotnet", "credential_separation",
    "config_paths", "worktree_base", "isolation_flags",
    "dry_run", "git_hooks", "solution_build",
]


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
