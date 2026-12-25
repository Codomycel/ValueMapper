"""Windows Task Scheduler XML generator for the automation controller.

Design:
- Generates one XML per scheduled task; never calls schtasks while dry_run=True.
- Shared quotas, locks, approval gates and circuit breaker — all tasks invoke the
  same controller.py via absolute paths, so they share the single SQLite DB.
- Missed-run bursts prevented via StartWhenAvailable=false and MultipleInstancesPolicy=IgnoreNew.
- Deferred reviews and publication run in later tasks; they check the lock before proceeding.
- Installation scripts respect config dry_run, not just environment variables.
"""
import json
import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))

# ── IST schedule (UTC offset = -5h30m from IST) ──────────────────────────────
# IST 07:00 = UTC 01:30  |  IST 01:30 = UTC 20:00 (prev day)  |  IST 02:00 = UTC 20:30 (prev day)
# IST 02:15 = UTC 20:45  |  IST 02:30 = UTC 21:00              |  IST 07:05 = UTC 01:35

SCHEDULE_SPECS: list[dict] = [
    # ── Night batch (IST 01:30–03:00) ─────────────────────────────────────────
    {
        "name": "Automation-ScanBugs",
        "description": "Daily deterministic bug detection scan at IST 01:30",
        "args": ["scan-bugs", "--trigger", "scheduled"],
        "utc_time": "20:00:00",   # IST 01:30 = UTC 20:00 previous day
        "day_offset": -1,
    },
    {
        "name": "Automation-RunQueue",
        "description": "Generate patches for approved tasks at IST 02:00",
        "args": ["run-queue", "--trigger", "scheduled"],
        "utc_time": "20:30:00",   # IST 02:00 = UTC 20:30 previous day
        "day_offset": -1,
    },
    {
        "name": "Automation-PushCandidates",
        "description": "Apply and push scope-validated patches to GitHub for CI at IST 02:05",
        "args": ["push-candidates", "--trigger", "scheduled"],
        "utc_time": "20:35:00",   # IST 02:05 = UTC 20:35 previous day
        "day_offset": -1,
    },
    {
        "name": "Automation-ReviewQueue",
        "description": "High-risk AI code reviews after CI completes at IST 02:30",
        "args": ["review-queue", "--trigger", "scheduled"],
        "utc_time": "21:00:00",   # IST 02:30 = UTC 21:00 previous day (25 min CI window)
        "day_offset": -1,
    },
    {
        "name": "Automation-AutoPublish",
        "description": "Create GitHub PRs for reviewed drafts at IST 02:45",
        "args": ["auto-publish-ready", "--trigger", "scheduled"],
        "utc_time": "21:15:00",   # IST 02:45 = UTC 21:15 previous day
        "day_offset": -1,
    },
    {
        "name": "Automation-MergeReady",
        "description": "Merge PRs with human approval and passing CI at IST 03:00",
        "args": ["merge-ready", "--trigger", "scheduled"],
        "utc_time": "21:30:00",   # IST 03:00 = UTC 21:30 previous day
        "day_offset": -1,
    },
    # ── Morning batch (IST 07:00–07:45) ───────────────────────────────────────
    {
        "name": "Automation-Suggest",
        "description": "Daily Haiku feature suggestion session at IST 07:00",
        "args": ["suggest", "--trigger", "scheduled"],
        "utc_time": "01:30:00",   # IST 07:00 = UTC 01:30
        "day_offset": 0,
    },
    {
        "name": "Automation-Report",
        "description": "Daily execution summary at IST 07:05",
        "args": ["report", "--trigger", "scheduled"],
        "utc_time": "01:35:00",   # IST 07:05 = UTC 01:35
        "day_offset": 0,
    },
    {
        "name": "Automation-PublishIssues",
        "description": "Publish validated suggestions and bugs as GitHub issues at IST 07:30",
        "args": ["publish-issues", "--trigger", "scheduled"],
        "utc_time": "02:00:00",   # IST 07:30 = UTC 02:00
        "day_offset": 0,
    },
    {
        "name": "Automation-AdmitTasks",
        "description": "Admit eligible published issues as approved tasks at IST 07:45",
        "args": ["admit-tasks", "--trigger", "scheduled"],
        "utc_time": "02:15:00",   # IST 07:45 = UTC 02:15
        "day_offset": 0,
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
    StartWhenAvailable=false and MultipleInstancesPolicy=IgnoreNew prevent
    missed-run bursts and overlapping executions.
    """
    task_name = spec["name"]
    args_str = " ".join(spec["args"])
    utc_time = spec["utc_time"]
    # For tasks before midnight UTC (day_offset=-1) the schedule runs "daily"
    # starting at the specified UTC time — Windows Task Scheduler uses local time,
    # so the XML stores UTC via the Z suffix. The installation script must set
    # the trigger accordingly.
    start_boundary = f"2026-01-01T{utc_time}Z"
    log_file = os.path.join(log_dir, f"{task_name}.log").replace("\\", "/")

    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>{spec['description']}</Description>
  </RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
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
    <StartWhenAvailable>false</StartWhenAvailable>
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
