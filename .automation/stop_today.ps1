# ValueMapper Automation — Stop Today
# Stops new automation operations for the current IST date.
# - Prevents new AI calls and GitHub writes for today.
# - Preserves completed work, pending tasks, and quota history.
# - Never force-deletes controller locks.
# - Automatically expires at midnight IST; resumes normal scheduling tomorrow.
# - Emergency stop (emergency-stop.bat) is NOT cleared by this script.
# Usage: Double-click the desktop shortcut or run directly in PowerShell.

$REPO_ROOT = "D:\Projects\Learning-proj\SimpleMapper"
$CONTROLLER = Join-Path $REPO_ROOT ".automation\controller.py"
$PYTHON = "C:\Users\jeevanandanj\AppData\Local\Python\pythoncore-3.14-64\python.exe"
$STOP_FLAG = Join-Path $REPO_ROOT ".automation\runtime\stop-today.flag"

Set-Location $REPO_ROOT

Write-Host ""
Write-Host "============================================================" -ForegroundColor Yellow
Write-Host "  ValueMapper Automation — Stop Today" -ForegroundColor Yellow
Write-Host "  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor Yellow
Write-Host ""

# Show current status
Write-Host "Current controller status:" -ForegroundColor Cyan
& $PYTHON $CONTROLLER status
Write-Host ""

# Confirm
Write-Host "This will stop NEW automation operations for today (current IST date)." -ForegroundColor Yellow
Write-Host "Completed work, pending tasks, and quota history will be preserved." -ForegroundColor Yellow
Write-Host "The stop flag expires automatically at midnight IST." -ForegroundColor Yellow
Write-Host "Emergency stop (emergency-stop.bat) is NOT affected." -ForegroundColor Yellow
Write-Host ""
$confirm = Read-Host "Stop automation for today? (yes/no)"

if ($confirm -ne "yes") {
    Write-Host ""
    Write-Host "Cancelled. No changes made." -ForegroundColor Green
    Write-Host ""
    Write-Host "Press any key to close..."
    $null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
    exit 0
}

# Write stop-today flag
$today = (Get-Date).ToUniversalTime().AddHours(5).AddMinutes(30).ToString("yyyy-MM-dd")
$flagContent = @{
    date_ist = $today
    reason = "manual"
    set_at = (Get-Date -Format "o")
} | ConvertTo-Json

$flagDir = Split-Path $STOP_FLAG -Parent
if (-not (Test-Path $flagDir)) {
    New-Item -ItemType Directory -Force $flagDir | Out-Null
}

$flagContent | Set-Content -Path $STOP_FLAG -Encoding utf8
Write-Host ""
Write-Host "Stop-today flag written for $today." -ForegroundColor Yellow
Write-Host "Path: $STOP_FLAG" -ForegroundColor Gray
Write-Host ""
Write-Host "Scheduled tasks for today will be blocked." -ForegroundColor Yellow
Write-Host "To resume early, run the 'Run ValueMapper Automation' shortcut and confirm." -ForegroundColor Cyan
Write-Host "Normal scheduling resumes automatically tomorrow." -ForegroundColor Green
Write-Host ""
Write-Host "============================================================" -ForegroundColor Yellow
Write-Host "  Automation stopped for today." -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor Yellow
Write-Host ""
Write-Host "Press any key to close..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
