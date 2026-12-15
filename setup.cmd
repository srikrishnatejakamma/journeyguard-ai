@echo off
REM Runs setup.ps1 even when PowerShell blocks downloaded scripts.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
pause
