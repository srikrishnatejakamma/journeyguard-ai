# JourneyGuard AI: one-command start (Windows PowerShell). Runs fully locally, no cloud.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "Installing Python packages (first run only)..."
python -m pip install -q -r "$root\backend\requirements.txt"
if (-not (Test-Path "$root\frontend\dist\index.html")) {
    Write-Host "Building the React frontend (first run only)..."
    Push-Location "$root\frontend"; npm install --no-audit --no-fund; npm run build; Pop-Location
}
Write-Host "Starting JourneyGuard AI at http://127.0.0.1:8000  (Ctrl+C to stop)"
Start-Process "http://127.0.0.1:8000"
Push-Location "$root\backend"; python -m uvicorn app.main:app --port 8000; Pop-Location
