@echo off
rem Double-click to bring the demo back up. Runs restart.ps1 without changing the PowerShell
rem execution policy for the system; any arguments are passed through (e.g. restart.cmd -NoCloud).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0restart.ps1" %*
echo.
pause
