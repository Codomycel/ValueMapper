@echo off
REM Emergency stop — writes sentinel file only. Does NOT touch controller.lock.
REM This file can halt the automation pipeline without Python.
REM After using this, run:
REM   python controller.py emergency-clear
REM   python controller.py resume
REM to restore normal operation (two explicit steps required).

set SENTINEL=.automation\runtime\EMERGENCY_STOP

if not exist ".automation\runtime" (
    mkdir ".automation\runtime"
)

echo EMERGENCY_STOP > "%SENTINEL%"
echo.
echo Emergency stop activated: %SENTINEL%
echo.
echo Automation commands (except status/report/preflight) are now blocked.
echo To restore operation:
echo   python .automation\controller.py emergency-clear
echo   python .automation\controller.py resume
