# ValueMapper Automation — Manual Pipeline Runner
# Runs today's eligible automation pipeline stages in dependency order.
# Reuses the existing controller, quotas, locks, and circuit breaker.
# Usage: Double-click the desktop shortcut or run directly in PowerShell.

$REPO_ROOT = "D:\Projects\Learning-proj\SimpleMapper"
$CONTROLLER = Join-Path $REPO_ROOT ".automation\controller.py"
$PYTHON = "C:\Users\jeevanandanj\AppData\Local\Python\pythoncore-3.14-64\python.exe"
$LOG_DIR = Join-Path $REPO_ROOT ".automation\runtime\logs"

Set-Location $REPO_ROOT

# Timestamped log file
$timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$logFile = Join-Path $LOG_DIR "manual_run_$timestamp.log"

if (-not (Test-Path $LOG_DIR)) {
    New-Item -ItemType Directory -Force $LOG_DIR | Out-Null
}

function Write-Log {
    param([string]$msg)
    $line = "[$(Get-Date -Format 'HH:mm:ss')] $msg"
    Write-Host $line
    Add-Content -Path $logFile -Value $line -Encoding utf8
}

function Run-Stage {
    param([string]$Stage, [string[]]$Args)
    Write-Log ""
    Write-Log ">>> Stage: $Stage"
    $allArgs = @($CONTROLLER, $Stage) + $Args + @("--trigger", "manual")
    $proc = Start-Process -FilePath $PYTHON -ArgumentList $allArgs `
        -WorkingDirectory $REPO_ROOT -NoNewWindow -PassThru -Wait `
        -RedirectStandardOutput "$env:TEMP\stage_stdout.txt" `
        -RedirectStandardError  "$env:TEMP\stage_stderr.txt"
    $stdout = Get-Content "$env:TEMP\stage_stdout.txt" -Raw -ErrorAction SilentlyContinue
    $stderr = Get-Content "$env:TEMP\stage_stderr.txt" -Raw -ErrorAction SilentlyContinue
    if ($stdout) { $stdout.TrimEnd() | Write-Log; $stdout.TrimEnd() | Add-Content -Path $logFile -Encoding utf8 }
    if ($stderr) { $stderr.TrimEnd() | Write-Log; $stderr.TrimEnd() | Add-Content -Path $logFile -Encoding utf8 }
    if ($proc.ExitCode -ne 0) {
        Write-Log "  [EXIT $($proc.ExitCode)] Stage exited non-zero — continuing with next stage."
    }
    return $proc.ExitCode
}

Write-Host ""
Write-Host "============================================================"
Write-Host "  ValueMapper Automation — Manual Pipeline Run"
Write-Host "  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
Write-Host "============================================================"
Write-Host "  Log: $logFile"
Write-Host ""
Write-Log "=== Manual pipeline started ==="

# Check and expire stale stop-today flag
$STOP_FLAG = Join-Path $REPO_ROOT ".automation\runtime\stop-today.flag"
$today = (Get-Date).ToUniversalTime().AddHours(5).AddMinutes(30).ToString("yyyy-MM-dd")
if (Test-Path $STOP_FLAG) {
    $flagData = Get-Content $STOP_FLAG -Raw | ConvertFrom-Json -ErrorAction SilentlyContinue
    if ($flagData -and $flagData.date_ist -ne $today) {
        Remove-Item $STOP_FLAG -Force
        Write-Log "Expired stale stop-today flag (was for $($flagData.date_ist))."
    } elseif ($flagData -and $flagData.date_ist -eq $today) {
        Write-Host ""
        Write-Host "STOP-TODAY flag is active for $today." -ForegroundColor Yellow
        Write-Host "Automation was stopped for today. Run anyway? (yes/no)" -ForegroundColor Yellow
        $resume = Read-Host
        if ($resume -ne "yes") {
            Write-Log "Aborted: stop-today flag active and user declined to resume."
            Write-Host "Aborted. Run 'Stop ValueMapper Today' to manage the flag." -ForegroundColor Red
            exit 0
        }
        Remove-Item $STOP_FLAG -Force
        Write-Log "Stop-today flag cleared by user confirmation."
    }
}

# Check emergency stop / controller state before proceeding
Write-Log "--- Pre-run controller status ---"
& $PYTHON $CONTROLLER status 2>&1 | Tee-Object -Append $logFile

Write-Host ""
Write-Host "--- Running pipeline stages ---"

# Stage 1: Bug detection (deterministic, no AI quota)
Run-Stage "scan-bugs" @()

# Stage 2: Feature suggestion (Haiku, gated by scheduled_live_enabled)
Run-Stage "suggest" @()

# Stage 3: Publish bugs + suggestions as GitHub issues
Run-Stage "publish-issues" @()

# Stage 4: Admit eligible published issues as approved tasks
Run-Stage "admit-tasks" @()

# Stage 5: Run approved implementation tasks (patch generation, up to quota)
Run-Stage "run-queue" @()

# Stage 6: Push scope-validated patches to candidate branches for CI
Run-Stage "push-candidates" @()

# Stage 7: AI code review on pending drafts (waits for CI results)
Run-Stage "review-queue" @()

# Stage 8: Publish review-approved drafts as GitHub PRs
Run-Stage "auto-publish-ready" @()

# Stage 9: Final daily execution report
Write-Log ""
Write-Log "--- Final execution report ---"
& $PYTHON $CONTROLLER report 2>&1 | Tee-Object -Append $logFile

Write-Log ""
Write-Log "=== Manual pipeline complete ==="
Write-Host ""
Write-Host "============================================================"
Write-Host "  Pipeline complete. Log saved to:"
Write-Host "  $logFile"
Write-Host "============================================================"
Write-Host ""
Write-Host "Press any key to close..."
$null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
