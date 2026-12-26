# install.ps1 -- Register automation scheduled tasks with Windows Task Scheduler.
#
# SAFETY: This script respects config.json dry_run. If dry_run=true the tasks
# are NOT registered. The environment variable alone does not override config.
#
# Usage: .\install.ps1 [-SchedulesDir <path>] [-ConfigPath <path>]
#
# IMPORTANT: Do not run this script until live activation is confirmed.
# See .automation/README.md -- Live Activation Checklist.

param(
    [string]$SchedulesDir = "$PSScriptRoot\schedules",
    [string]$ConfigPath   = "$PSScriptRoot\config.json"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Read config dry_run (authoritative -- env var does not override)
$cfg = Get-Content $ConfigPath | ConvertFrom-Json
if ($cfg.dry_run -eq $true) {
    Write-Warning "config.json dry_run=true -- scheduled tasks will NOT be registered."
    Write-Host "To generate XML files only, run: python scheduler.py --write-xmls"
    exit 0
}

if (-not (Test-Path $SchedulesDir)) {
    Write-Error "Schedules directory not found: $SchedulesDir"
    Write-Host "Generate XMLs first: python controller.py schedule-install"
    exit 1
}

$tasks = Get-ChildItem -Path $SchedulesDir -Filter "*.xml"
if ($tasks.Count -eq 0) {
    Write-Error "No XML files found in $SchedulesDir"
    exit 1
}

foreach ($xmlFile in $tasks) {
    $taskName = [System.IO.Path]::GetFileNameWithoutExtension($xmlFile.Name)
    Write-Host "Registering: $taskName"
    schtasks /create /xml $xmlFile.FullName /tn $taskName /f
    if ($LASTEXITCODE -ne 0) {
        Write-Error "Failed to register $taskName (exit $LASTEXITCODE)"
        exit $LASTEXITCODE
    }
}

Write-Host ""
Write-Host "All tasks registered. Verify with: schtasks /query /fo LIST"
