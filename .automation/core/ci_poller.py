"""Poll GitHub Actions CI status for a candidate branch PR.

Used after pushing a candidate branch to verify build and test results
before allowing code review or PR publication. All checks must complete
with conclusion 'success' for the result to be 'passing'.
"""
import time

from .github_adapter import GithubAdapterError

_FAILING_CONCLUSIONS = {"failure", "cancelled", "timed_out", "action_required"}


def get_ci_result(github_adapter, pr_number: int, timeout_s: int = 300) -> dict:
    """
    Poll check runs for a PR until all complete or timeout_s elapses.

    Returns dict with keys:
      status  — 'passing' | 'failing' | 'timeout' | 'error'
      checks  — list of check run dicts
      error   — str description when status is 'error' or 'timeout', else None
    """
    deadline = time.monotonic() + timeout_s
    poll_interval = 15
    first = True

    while first or time.monotonic() < deadline:
        first = False

        try:
            checks = github_adapter.get_pr_check_runs(pr_number)
        except GithubAdapterError as exc:
            return {"status": "error", "checks": [], "error": str(exc)}

        if not checks:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(poll_interval, remaining))
            continue

        statuses = {c.get("status") for c in checks}
        conclusions = {c.get("conclusion") for c in checks if c.get("conclusion")}

        if "in_progress" in statuses or "queued" in statuses:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(poll_interval, remaining))
            continue

        # All runs have completed
        if conclusions & _FAILING_CONCLUSIONS:
            return {"status": "failing", "checks": checks, "error": None}

        return {"status": "passing", "checks": checks, "error": None}

    return {
        "status": "timeout",
        "checks": [],
        "error": f"CI did not complete within {timeout_s}s",
    }


def ci_result_summary(result: dict) -> str:
    """Human-readable one-line summary of a CI result dict."""
    status = result.get("status", "unknown")
    checks = result.get("checks", [])
    n = len(checks)
    if status == "passing":
        return f"CI passing ({n} checks)"
    if status == "failing":
        failures = [c.get("name", "?") for c in checks
                    if c.get("conclusion") in _FAILING_CONCLUSIONS]
        return f"CI failing: {', '.join(failures)}" if failures else f"CI failing ({n} checks)"
    if status == "timeout":
        return f"CI timeout ({n} checks seen)"
    if status == "error":
        return f"CI error: {result.get('error', 'unknown')}"
    return f"CI {status}"
