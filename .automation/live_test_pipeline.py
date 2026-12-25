"""One-time live test pipeline runner for the ValueMapper automation controller.

Runs all pipeline stages in dependency order for the Automation-OneTimeLiveTest
scheduled task. Quota exhaustion is treated as a skip, not a failure.
Skipped stages are recorded separately in the summary.

Do NOT run this directly before 7 PM IST — it is invoked exclusively by the
Automation-OneTimeLiveTest Windows Task Scheduler entry.
"""
import datetime
import json
import os
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_HERE)
_CONTROLLER = os.path.join(_HERE, "controller.py")
_PYTHON = sys.executable

# CI wait after push-candidates before review-queue (seconds)
_CI_WAIT_SECONDS = 25 * 60  # 25 minutes


def _load_log_dir() -> str:
    cfg_path = os.path.join(_HERE, "config.json")
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    log_dir = cfg.get("log_dir", ".automation/runtime/logs")
    if not os.path.isabs(log_dir):
        log_dir = os.path.join(_REPO_ROOT, log_dir)
    return os.path.normpath(log_dir)


def _run_stage(name: str, args: list[str], log_path: str) -> dict:
    """Run one controller stage; return a result dict."""
    cmd = [_PYTHON, _CONTROLLER] + args + ["--trigger", "manual"]
    start = time.monotonic()
    with open(log_path, "a", encoding="utf-8") as lf:
        lf.write(f"\n{'='*60}\n[{datetime.datetime.now().isoformat()}] STAGE: {name}\n")
        lf.write(f"CMD: {' '.join(cmd)}\n{'='*60}\n")
        lf.flush()
        try:
            proc = subprocess.run(
                cmd,
                cwd=_REPO_ROOT,
                stdout=lf,
                stderr=subprocess.STDOUT,
                timeout=1800,  # 30 min per stage max
            )
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            lf.write("\n[TIMEOUT] Stage exceeded 30 minute limit.\n")
            rc = -1
        elapsed = time.monotonic() - start
        lf.write(f"\n[EXIT {rc}] elapsed {elapsed:.1f}s\n")
    return {"stage": name, "rc": rc, "elapsed": elapsed}


def _is_quota_exhausted(log_path: str, stage: str) -> bool:
    """Heuristic: check log tail for quota-exhaustion indicators."""
    try:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            tail = f.read()[-4000:]
        keywords = ("quota exhausted", "quotaexceeded", "daily limit", "max_daily")
        return any(kw in tail.lower() for kw in keywords)
    except OSError:
        return False


def main() -> int:
    log_dir = _load_log_dir()
    os.makedirs(log_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
    pipeline_log = os.path.join(log_dir, f"Automation-OneTimeLiveTest-{stamp}.log")

    stages = [
        ("scan-bugs",          ["scan-bugs"]),
        ("suggest",            ["suggest", "--pilot-suggest-once"]),
        ("publish-issues",     ["publish-issues"]),
        ("admit-tasks",        ["admit-tasks"]),
        ("run-queue",          ["run-queue"]),
        ("push-candidates",    ["push-candidates"]),
        # CI_WAIT inserted below between push-candidates and review-queue
        ("review-queue",       ["review-queue"]),
        ("auto-publish-ready", ["auto-publish-ready"]),
        ("report",             ["report"]),
    ]

    results = []
    skipped = []

    with open(pipeline_log, "a", encoding="utf-8") as lf:
        lf.write(f"Automation-OneTimeLiveTest pipeline started at {datetime.datetime.now().isoformat()}\n")
        lf.write(f"Python: {_PYTHON}\nController: {_CONTROLLER}\nRepo: {_REPO_ROOT}\n")

    for idx, (name, args) in enumerate(stages):
        # Insert CI wait between push-candidates and review-queue
        if name == "review-queue":
            with open(pipeline_log, "a", encoding="utf-8") as lf:
                lf.write(f"\n[CI WAIT] Waiting {_CI_WAIT_SECONDS}s for GitHub Actions CI...\n")
            time.sleep(_CI_WAIT_SECONDS)

        result = _run_stage(name, args, pipeline_log)
        results.append(result)

        if result["rc"] != 0:
            if _is_quota_exhausted(pipeline_log, name):
                skipped.append(name)
                with open(pipeline_log, "a", encoding="utf-8") as lf:
                    lf.write(f"[SKIP] {name}: quota exhausted — continuing pipeline.\n")
            else:
                with open(pipeline_log, "a", encoding="utf-8") as lf:
                    lf.write(f"[WARN] {name} exited {result['rc']} — continuing pipeline.\n")

    # Write summary
    with open(pipeline_log, "a", encoding="utf-8") as lf:
        lf.write(f"\n{'='*60}\nPIPELINE SUMMARY\n{'='*60}\n")
        for r in results:
            status = "SKIP" if r["stage"] in skipped else ("OK" if r["rc"] == 0 else "FAIL")
            lf.write(f"  [{status:4}] {r['stage']:24} rc={r['rc']} elapsed={r['elapsed']:.1f}s\n")
        lf.write(f"\nSkipped (quota exhausted): {', '.join(skipped) or 'none'}\n")
        lf.write(f"Log: {pipeline_log}\n")
        lf.write(f"Finished: {datetime.datetime.now().isoformat()}\n")

    # Exit 0 so Task Scheduler records success; individual stage failures are logged
    return 0


if __name__ == "__main__":
    sys.exit(main())
