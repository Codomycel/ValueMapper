# uninstall.ps1 — Remove automation scheduled tasks from Windows Task Scheduler.
#
# SAFETY: This script respects config.json dry_run. If dry_run=true no tasks
# are removed. The environment variable alone does not override config.
#
# Usage: .\uninstall.ps1 [-ConfigPath <path>]

param(
    [string]$ConfigPath = "$PSScriptRoot\config.json"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$cfg = Get-Content $ConfigPath | ConvertFrom-Json
if ($cfg.dry_run -eq $true) {
    Write-Warning "config.json dry_run=true — no tasks will be removed."
    exit 0
}

$taskNames = @(
    "Automation-ScanBugs",
    "Automation-RunQueue",
    "Automation-ReviewQueue",
    "Automation-AutoPublish",
    "Automation-Suggest",
    "Automation-Report"
)

foreach ($name in $taskNames) {
    Write-Host "Removing: $name"
    schtasks /delete /tn $name /f 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  Removed: $name"
    } else {
        Write-Host "  Not found (skipping): $name"
    }
}

Write-Host "Done."
