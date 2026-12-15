# JourneyGuard AI: start the app (Windows PowerShell). Runs fully locally, no cloud.
# Run .\setup.ps1 once first.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { Write-Host "Running first-time setup..."; & (Join-Path $root "setup.ps1") -SkipTests }
if (-not (Test-Path (Join-Path $root "frontend\dist\index.html"))) {
    Push-Location (Join-Path $root "frontend"); npm ci --no-audit --no-fund; npm run build; Pop-Location
}
Write-Host "Starting JourneyGuard AI at http://127.0.0.1:8000  (Ctrl+C to stop)" -ForegroundColor Green
Start-Process "http://127.0.0.1:8000"
Push-Location (Join-Path $root "backend")
try { & $py -m uvicorn app.main:app --port 8000 } finally { Pop-Location }
