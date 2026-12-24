param([switch]$SkipInstall)
$ErrorActionPreference = "Stop"
$Project = (Resolve-Path (Join-Path $PSScriptRoot ".."))
Set-Location $Project
if (-not (Test-Path "$Project\.venv\Scripts\python.exe")) {
    py -3.11 -m venv "$Project\.venv"
}
if (-not $SkipInstall) {
    & "$Project\.venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.lock
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
Write-Host "Environment ready: $Project\.venv"

