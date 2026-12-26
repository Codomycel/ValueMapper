# ValueMapper Automation — Status Dashboard
# Displays today's pipeline status, quotas, and scheduled execution info.
# Usage: Double-click the desktop shortcut or run directly in PowerShell.

$REPO_ROOT = "D:\Projects\Learning-proj\SimpleMapper"
$CONTROLLER = Join-Path $REPO_ROOT ".automation\controller.py"
$PYTHON = "C:\Users\jeevanandanj\AppData\Local\Python\pythoncore-3.14-64\python.exe"

Set-Location $REPO_ROOT

function Section {
    param([string]$title)
    Write-Host ""
    Write-Host "--- $title ---" -ForegroundColor Cyan
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  ValueMapper Automation Status" -ForegroundColor Cyan
Write-Host "  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

Section "Controller state, circuit breaker, and daily quotas"
& $PYTHON $CONTROLLER status

Section "Today's completed and pending stages (last 20 executions)"
& $PYTHON $CONTROLLER history --limit 20

Section "Detected bugs"
& $PYTHON $CONTROLLER bugs

Section "Feature suggestions"
& $PYTHON $CONTROLLER suggestions

Section "PR drafts (implementation, review, and publication status)"
& $PYTHON $CONTROLLER drafts

Section "Daily execution report (quota, tasks, PRs)"
& $PYTHON $CONTROLLER report --daily

Section "Next scheduled execution times"
& $PYTHON $CONTROLLER schedule-list

Section "Adaptive quota mode and subscription usage"
& $PYTHON $CONTROLLER adaptive-status

Section "Deferred tasks (quota-blocked, pending resume)"
& $PYTHON $CONTROLLER deferred-tasks

Section "Stop-today status"
$STOP_FLAG = Join-Path $REPO_ROOT ".automation\runtime\stop-today.flag"
$today = (Get-Date).ToUniversalTime().AddHours(5).AddMinutes(30).ToString("yyyy-MM-dd")
if (Test-Path $STOP_FLAG) {
    $flagData = Get-Content $STOP_FLAG -Raw | ConvertFrom-Json -ErrorAction SilentlyContinue
    if ($flagData -and $flagData.date_ist -eq $today) {
        Write-Host "  STOPPED for today ($today). Set at $($flagData.set_at)." -ForegroundColor Yellow
        Write-Host "  Expires automatically at midnight IST." -ForegroundColor Gray
    } else {
        Write-Host "  Stop flag is stale (date: $($flagData.date_ist)) — will be expired on next run." -ForegroundColor Gray
    }
} else {
    Write-Host "  Not stopped. Normal scheduling active." -ForegroundColor Green
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  Press any key to close..."  -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
