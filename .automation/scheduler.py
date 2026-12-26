"""Windows Task Scheduler XML generator for the automation controller.

Design:
- Generates one XML per scheduled task; never calls schtasks while dry_run=True.
- Shared quotas, locks, approval gates and circuit breaker — all tasks invoke the
  same controller.py via absolute paths, so they share the single SQLite DB.
- Missed-run catching enabled via StartWhenAvailable=true and MultipleInstancesPolicy=IgnoreNew
  (prevents duplicate overlapping runs while recovering from a missed trigger).
- LogonType=InteractiveToken runs tasks under the current authenticated user; no admin required.
- Stage dependencies are enforced by controller state checks in controller.py, not
  by time gaps alone — each stage exits cleanly when upstream results are absent.
- MergeReady task is defined but disabled; auto_merge_enabled=false in config.json.
- Installation scripts respect config dry_run, not just environment variables.
"""
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))

# ── IST schedule (UTC offset = -5h30m from IST) ──────────────────────────────
# All stages run in the morning window; no overnight batch.
# IST 07:00 = UTC 01:30  |  IST 07:05 = UTC 01:35  |  IST 07:20 = UTC 01:50
# IST 07:30 = UTC 02:00  |  IST 07:40 = UTC 02:10  |  IST 08:00 = UTC 02:30
# IST 08:30 = UTC 03:00  |  IST 09:00 = UTC 03:30  |  IST 09:15 = UTC 03:45

SCHEDULE_SPECS: list[dict] = [
    # ── Morning pipeline (IST 07:00–09:15) ───────────────────────────────────
    {
        "name": "Automation-ScanBugs",
        "description": "Daily deterministic bug detection scan at IST 07:00",
        "args": ["scan-bugs", "--trigger", "scheduled"],
        "utc_time": "01:30:00",   # IST 07:00 = UTC 01:30
        "day_offset": 0,
    },
    {
        "name": "Automation-Suggest",
        "description": "Daily Haiku feature suggestion session at IST 07:05",
        "args": ["suggest", "--trigger", "scheduled"],
        "utc_time": "01:35:00",   # IST 07:05 = UTC 01:35
        "day_offset": 0,
    },
    {
        "name": "Automation-PublishIssues",
        "description": "Publish validated suggestions and bugs as GitHub issues at IST 07:20",
        "args": ["publish-issues", "--trigger", "scheduled"],
        "utc_time": "01:50:00",   # IST 07:20 = UTC 01:50
        "day_offset": 0,
    },
    {
        "name": "Automation-AdmitTasks",
        "description": "Admit eligible published issues as approved tasks at IST 07:30",
        "args": ["admit-tasks", "--trigger", "scheduled"],
        "utc_time": "02:00:00",   # IST 07:30 = UTC 02:00
        "day_offset": 0,
    },
    {
        "name": "Automation-RunQueue",
        "description": "Generate patches for approved tasks at IST 07:40",
        "args": ["run-queue", "--trigger", "scheduled"],
        "utc_time": "02:10:00",   # IST 07:40 = UTC 02:10
        "day_offset": 0,
    },
    {
        "name": "Automation-PushCandidates",
        "description": "Apply and push scope-validated patches to GitHub for CI at IST 08:00",
        "args": ["push-candidates", "--trigger", "scheduled"],
        "utc_time": "02:30:00",   # IST 08:00 = UTC 02:30 (20 min patch-gen window)
        "day_offset": 0,
    },
    {
        "name": "Automation-ReviewQueue",
        "description": "High-risk AI code reviews after CI completes at IST 08:30",
        "args": ["review-queue", "--trigger", "scheduled"],
        "utc_time": "03:00:00",   # IST 08:30 = UTC 03:00 (30 min CI window)
        "day_offset": 0,
    },
    {
        "name": "Automation-AutoPublish",
        "description": "Create GitHub PRs for reviewed drafts at IST 09:00",
        "args": ["auto-publish-ready", "--trigger", "scheduled"],
        "utc_time": "03:30:00",   # IST 09:00 = UTC 03:30
        "day_offset": 0,
    },
    {
        "name": "Automation-Report",
        "description": "Daily execution summary at IST 09:15",
        "args": ["report", "--trigger", "scheduled"],
        "utc_time": "03:45:00",   # IST 09:15 = UTC 03:45
        "day_offset": 0,
    },
    # ── Disabled — auto_merge_enabled=false; run merge-ready manually ─────────
    {
        "name": "Automation-MergeReady",
        "description": "DISABLED — auto-merge is off; run merge-ready manually when ready",
        "args": ["merge-ready", "--trigger", "scheduled"],
        "utc_time": "21:30:00",   # kept as placeholder; trigger is disabled in XML
        "day_offset": -1,
        "enabled": False,
    },
]


def generate_task_xml(
    spec: dict,
    python_exe: str,
    controller_path: str,
    working_dir: str,
    log_dir: str,
) -> str:
    """Generate Windows Task Scheduler XML for one task spec.

    Uses absolute paths for python_exe and controller_path.
    - LogonType=InteractiveToken: tasks run under the current authenticated Windows
      user session. No admin required for registration.
    - StartWhenAvailable=true: catches up on missed triggers without stacking runs
      (MultipleInstancesPolicy=IgnoreNew still prevents overlapping executions).
    - Disabled specs set Enabled=false on both the trigger and the task.
    """
    task_name = spec["name"]
    args_str = " ".join(spec["args"])
    utc_time = spec["utc_time"]
    start_boundary = f"2026-01-01T{utc_time}Z"
    task_enabled = spec.get("enabled", True)
    enabled_str = "true" if task_enabled else "false"
    trigger_enabled_line = "" if task_enabled else "\n      <Enabled>false</Enabled>"
    start_when_available = "true" if task_enabled else "false"

    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>{spec['description']}</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>{trigger_enabled_line}
      <StartBoundary>{start_boundary}</StartBoundary>
      <ScheduleByDay>
        <DaysInterval>1</DaysInterval>
      </ScheduleByDay>
    </CalendarTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT1H</ExecutionTimeLimit>
    <Priority>7</Priority>
    <Enabled>{enabled_str}</Enabled>
    <StartWhenAvailable>{start_when_available}</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings>
      <StopOnIdleEnd>false</StopOnIdleEnd>
      <RestartOnIdle>false</RestartOnIdle>
    </IdleSettings>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{python_exe}</Command>
      <Arguments>{controller_path} {args_str}</Arguments>
      <WorkingDirectory>{working_dir}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>"""


def write_schedule_xmls(
    output_dir: str,
    python_exe: str,
    controller_path: str,
    working_dir: str,
    log_dir: str,
) -> list[str]:
    """Write one XML file per spec into output_dir. Returns list of written paths."""
    os.makedirs(output_dir, exist_ok=True)
    written = []
    for spec in SCHEDULE_SPECS:
        xml = generate_task_xml(spec, python_exe, controller_path, working_dir, log_dir)
        path = os.path.join(output_dir, f"{spec['name']}.xml")
        with open(path, "w", encoding="utf-16") as f:
            f.write(xml)
        written.append(path)
    return written


def install_all(output_dir: str, dry_run: bool = True) -> list[str]:
    """Register all tasks via schtasks. Blocked when dry_run=True (not just env var)."""
    if dry_run:
        return [f"[DRY RUN] would register {s['name']}" for s in SCHEDULE_SPECS]
    results = []
    for spec in SCHEDULE_SPECS:
        xml_path = os.path.join(output_dir, f"{spec['name']}.xml")
        result = subprocess.run(
            ["schtasks", "/create", "/xml", xml_path, "/tn", spec["name"], "/f"],
            capture_output=True, text=True,
        )
        if result.returncode == 0:
            results.append(f"registered: {spec['name']}")
        else:
            results.append(f"ERROR {spec['name']}: {result.stderr.strip()}")
    return results


def remove_all(dry_run: bool = True) -> list[str]:
    """Remove all tasks via schtasks. Blocked when dry_run=True."""
    if dry_run:
        return [f"[DRY RUN] would remove {s['name']}" for s in SCHEDULE_SPECS]
    results = []
    for spec in SCHEDULE_SPECS:
        result = subprocess.run(
            ["schtasks", "/delete", "/tn", spec["name"], "/f"],
            capture_output=True, text=True,
        )
        if result.returncode == 0:
            results.append(f"removed: {spec['name']}")
        else:
            results.append(f"ERROR {spec['name']}: {result.stderr.strip()}")
    return results


def list_registered(dry_run: bool = True) -> list[dict]:
    """Query schtasks for each registered task. Returns spec list in dry_run."""
    if dry_run:
        return [{"name": s["name"], "status": "not_registered (dry_run)"} for s in SCHEDULE_SPECS]
    results = []
    for spec in SCHEDULE_SPECS:
        r = subprocess.run(
            ["schtasks", "/query", "/tn", spec["name"], "/fo", "LIST"],
            capture_output=True, text=True,
        )
        results.append({
            "name": spec["name"],
            "registered": r.returncode == 0,
            "detail": r.stdout.strip() if r.returncode == 0 else r.stderr.strip(),
        })
    return results


def _resolve_paths(cfg: dict) -> tuple[str, str, str, str]:
    """Return (python_exe, controller_path, working_dir, log_dir) as absolute paths."""
    python_exe = os.path.abspath(sys.executable)
    controller_path = os.path.abspath(os.path.join(_HERE, "controller.py"))
    # working_dir is the repo root (parent of .automation)
    working_dir = os.path.abspath(os.path.dirname(_HERE))
    log_dir = os.path.abspath(cfg.get("log_dir", os.path.join(_HERE, "runtime", "logs")))
    return python_exe, controller_path, working_dir, log_dir
