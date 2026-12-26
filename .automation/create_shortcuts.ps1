# Creates two Windows Desktop shortcuts for the ValueMapper automation system.
# Run once: .automation\create_shortcuts.ps1
# No Administrator privileges required.

$REPO_ROOT = "D:\Projects\Learning-proj\SimpleMapper"
$AUTOMATION_DIR = Join-Path $REPO_ROOT ".automation"
$DESKTOP = [Environment]::GetFolderPath("Desktop")
$POWERSHELL = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"

$WshShell = New-Object -ComObject WScript.Shell

function New-Shortcut {
    param(
        [string]$Name,
        [string]$Script,
        [string]$Description,
        [string]$IconIndex
    )
    $lnkPath = Join-Path $DESKTOP "$Name.lnk"
    $lnk = $WshShell.CreateShortcut($lnkPath)
    $lnk.TargetPath = $POWERSHELL
    # -NoProfile: skip user profile for speed; -NonInteractive: no prompts
    # -ExecutionPolicy Bypass: allow running unsigned scripts without changing system policy
    $lnk.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$Script`""
    $lnk.WorkingDirectory = $REPO_ROOT
    $lnk.Description = $Description
    # Use PowerShell icon (index 0 = default PS icon)
    $lnk.IconLocation = "$POWERSHELL,$IconIndex"
    $lnk.Save()
    Write-Host "Created: $lnkPath"
}

# Shortcut 1: Run ValueMapper Automation
New-Shortcut `
    -Name "Run ValueMapper Automation" `
    -Script (Join-Path $AUTOMATION_DIR "run_manual.ps1") `
    -Description "Execute today's eligible ValueMapper automation pipeline (bug detection, suggestions, implementation, CI, PR creation)" `
    -IconIndex "0"

# Shortcut 2: Stop ValueMapper Today
New-Shortcut `
    -Name "Stop ValueMapper Today" `
    -Script (Join-Path $AUTOMATION_DIR "stop_today.ps1") `
    -Description "Stop new automation operations for today (IST). Preserves completed work. Expires at midnight IST." `
    -IconIndex "0"

# Shortcut 3: ValueMapper Automation Status
New-Shortcut `
    -Name "ValueMapper Automation Status" `
    -Script (Join-Path $AUTOMATION_DIR "status_check.ps1") `
    -Description "Display today's completed/pending stages, quotas, bugs, suggestions, PRs, and next scheduled run" `
    -IconIndex "0"

Write-Host ""
Write-Host "Three shortcuts created on the Desktop."
Write-Host "Desktop: $DESKTOP"
