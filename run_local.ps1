# SUTRA-Corp Local Launch Script (Windows PowerShell — Port 7860)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Backend = Join-Path $Root "backend"

Write-Output "Running SUTRA-Corp Integration Suite..."
python -u (Join-Path $Backend "tests\test_sutra_corp.py")

Write-Output "Starting SUTRA-Corp Full-Stack Cloud/Local Server on http://127.0.0.1:7860 ..."
Push-Location $Backend
$env:PYTHONPATH = $Backend
$env:SUTRA_HOST = "0.0.0.0"
$env:SUTRA_PORT = "7860"
python -u -m app.main
Pop-Location
