# One command that reproduces the whole delivery on a clean checkout (Windows / PowerShell).
# Same five phases as deploy/verify.sh; only the frontend build has to finish before pytest runs.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$env:PYTHONIOENCODING = "utf-8"

# SKIP_INSTALL=1 reuses an environment that already has the dependencies (useful offline).
if ($env:SKIP_INSTALL -eq "1") {
    Write-Host "== [1/5] python deps =="
    Write-Host "skipped (SKIP_INSTALL=1)"
} else {
    Write-Host "== [1/5] python deps =="
    python -m pip install -r requirements.txt
    python -m playwright install chromium
}

Write-Host "== [2/5] frontend build (must precede pytest) =="
Push-Location frontend; npm ci; npm run typecheck; npm run build; Pop-Location

Write-Host "== [3/5] schema migration =="
python tools/migrate.py

Write-Host "== [4/5] deterministic seed data =="
$env:PYTHONPATH = "backend"; python -m app.cli seed

Write-Host "== [5/5] full suite =="
python -m pytest -v
