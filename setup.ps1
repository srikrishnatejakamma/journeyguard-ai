<#
.SYNOPSIS
  One-time setup for JourneyGuard AI on Windows.
.DESCRIPTION
  1. Installs Python 3.12, Node.js LTS and Git with winget if they are missing.
  2. Creates a Python virtual environment in backend\.venv and installs the backend packages.
  3. Installs the frontend packages and builds the React app.
  4. Runs the backend test suite (skip with -SkipTests).
  Everything runs locally. No cloud account is needed.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\setup.ps1
#>
param([switch]$SkipTests)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Test-Command($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }

function Install-WithWinget($id, $label) {
    if (-not (Test-Command winget)) {
        throw "winget is not available. Install '$label' manually, then run this script again."
    }
    Write-Host "Installing $label with winget..." -ForegroundColor Cyan
    winget install --id $id --exact --silent --accept-package-agreements --accept-source-agreements
    # Pick up the new PATH entries in this session
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

Write-Host "== 1/4 Checking tools ==" -ForegroundColor Green
if (-not (Test-Command python)) { Install-WithWinget "Python.Python.3.12" "Python 3.12" }
if (-not (Test-Command node))   { Install-WithWinget "OpenJS.NodeJS.LTS" "Node.js LTS" }
if (-not (Test-Command git))    { Install-WithWinget "Git.Git" "Git" }
python --version; node --version; npm --version

Write-Host "== 2/4 Backend: virtual environment and packages ==" -ForegroundColor Green
$venv = Join-Path $root "backend\.venv"
if (-not (Test-Path $venv)) { python -m venv $venv }
$py = Join-Path $venv "Scripts\python.exe"
& $py -m pip install --upgrade pip -q
& $py -m pip install -q -r (Join-Path $root "backend\requirements.txt") -r (Join-Path $root "backend\requirements-dev.txt")

Write-Host "== 3/4 Frontend: packages and build ==" -ForegroundColor Green
Push-Location (Join-Path $root "frontend")
try { npm ci --no-audit --no-fund; npm run build } finally { Pop-Location }

if (-not $SkipTests) {
    Write-Host "== 4/4 Running tests ==" -ForegroundColor Green
    Push-Location (Join-Path $root "backend")
    try { & $py -m pytest -q -p no:cacheprovider } finally { Pop-Location }
}

Write-Host "`nSetup complete. Start the app with:  .\start.ps1" -ForegroundColor Green
