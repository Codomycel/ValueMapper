"""Bug detection scan orchestrator — deterministic only, no AI invocation."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from core import circuit_breaker as cb_mod
from core import state as state_mod
from core.build_runner import SubprocessBuildAdapter
from core.bug_store import get_all_bug_fingerprints, save_bug
from core.runtime_paths import REPO_ROOT
from core.staleness import known_issue_stale_reason
from core.diagnostic_parser import (
    fingerprint_finding,
    parse_build_output,
    parse_github_bug_reports,
    parse_known_issues,
    parse_test_output,
)
from core.github_adapter import GhCliAdapter
from core.lock import ControllerLock
from core.logger import StructuredLogger


def run_bug_scan(
    conn,
    cfg: dict,
    build_adapter=None,
    github_adapter=None,
    dry_run: bool | None = None,
) -> dict:
    """
    Run a deterministic bug detection scan.

    Steps:
    1. Check circuit breaker and pause state.
    2. Build — if build fails, record build errors; skip test step.
    3. Test (only if build succeeds).
    4. Parse known-issues.md.
    5. Load GitHub bug reports via github_adapter.
    6. Dedup against existing bug fingerprints.
    7. If dry_run: return without DB writes.
    8. Persist new bugs (status=pending_approval).

    Returns dict with 'status', 'new_bugs', 'skipped_duplicates'.
    """
    det_cfg = cfg.get("bug_detector", {})
    if dry_run is None:
        dry_run = cfg.get("dry_run", True)

    if build_adapter is None:
        build_adapter = SubprocessBuildAdapter()
    if github_adapter is None:
        github_adapter = GhCliAdapter()

    log = StructuredLogger(cfg["log_dir"])

    # 1. Guards
    try:
        cb_mod.check_open(conn)
    except cb_mod.CircuitBreakerOpen as e:
        log.log("bug_scan_blocked", reason="circuit_breaker_open")
        return {"status": "blocked", "error": str(e)}

    if state_mod.is_paused(conn):
        log.log("bug_scan_blocked", reason="paused")
        return {"status": "blocked", "error": "Controller is paused"}

    with ControllerLock(cfg["lock_path"]):
        all_findings = []

        # 2. Build — use the solution directory, not cwd, so the scheduler can run from any directory
        solution_dir = os.path.join(REPO_ROOT, "ValueMapper")
        build_res = build_adapter.build(solution_dir, "Release")
        all_findings.extend(parse_build_output(build_res.stdout + "\n" + build_res.stderr))

        # 3. Test (only if build succeeded)
        if build_res.succeeded:
            test_res = build_adapter.test(solution_dir, "Release")
            all_findings.extend(parse_test_output(test_res.stdout + "\n" + test_res.stderr))
        else:
            log.log("bug_scan_skipped_tests", reason="build_failed")

        # 4. Known-issues.md
        ki_path = det_cfg.get("known_issues_path", ".claude/knowledge/known-issues.md")
        try:
            with open(ki_path, encoding="utf-8") as f:
                ki_text = f.read()
            # Entries whose cited evidence is already gone never become bugs.
            for finding in parse_known_issues(ki_text):
                reason = known_issue_stale_reason(finding.title, REPO_ROOT, ki_path)
                if reason:
                    log.log("bug_scan_stale_known_issue", title=finding.title, reason=reason)
                else:
                    all_findings.append(finding)
        except FileNotFoundError:
            log.log("bug_scan_warning", reason="known_issues_not_found", path=ki_path)

        # 5. GitHub bug reports
        fs_cfg = cfg.get("feature_suggester", {})
        label = fs_cfg.get("issue_label", "ai-suggested")
        try:
            issues = github_adapter.list_issues(label="bug")
            all_findings.extend(parse_github_bug_reports(issues))
        except Exception as e:
            log.log("bug_scan_github_failed", error=str(type(e).__name__))

        # Filter by enabled flags
        if not det_cfg.get("include_nullable_warnings", True):
            all_findings = [f for f in all_findings if f.classification != "code_quality"]
        if not det_cfg.get("include_vulnerability_warnings", True):
            all_findings = [f for f in all_findings if f.source != "vulnerability"]

        # Cap
        max_bugs = det_cfg.get("max_bugs_per_scan", 20)
        all_findings = all_findings[:max_bugs]

        # 6. Dedup
        existing_fps = get_all_bug_fingerprints(conn)
        new_findings = []
        skipped = 0
        for f in all_findings:
            fp = fingerprint_finding(f.source, f.title, f.description)
            if fp in existing_fps:
                skipped += 1
            else:
                new_findings.append(f)
                existing_fps.add(fp)

        log.log("bug_scan_complete", new=len(new_findings), skipped=skipped,
                dry_run=dry_run)

        if dry_run:
            return {
                "status": "dry_run",
                "new_bugs": len(new_findings),
                "skipped_duplicates": skipped,
                "findings": [
                    {"title": f.title, "source": f.source, "classification": f.classification}
                    for f in new_findings
                ],
            }

        # 8. Persist
        saved_ids = []
        for f in new_findings:
            bug_id = save_bug(conn, f)
            if bug_id:
                saved_ids.append(bug_id)

        return {
            "status": "succeeded",
            "new_bugs": len(saved_ids),
            "skipped_duplicates": skipped,
            "bug_ids": saved_ids,
        }
