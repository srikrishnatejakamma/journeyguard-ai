@echo off
REM Runs start.ps1 even when PowerShell blocks downloaded scripts.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
