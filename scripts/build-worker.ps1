param([ValidateSet("auto", "podman", "docker")][string]$Runtime = "auto")
$ErrorActionPreference = "Stop"
$Project = (Resolve-Path (Join-Path $PSScriptRoot ".."))
Set-Location $Project
if ($Runtime -eq "auto") {
    if (Get-Command podman -ErrorAction SilentlyContinue) { $Runtime = "podman" }
    elseif (Get-Command docker -ErrorAction SilentlyContinue) { $Runtime = "docker" }
    else { throw "No supported container runtime is installed" }
}
& $Runtime build -f docker/tool-worker/Dockerfile -t aer-tool-worker:phase-02.1 .
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Write-Host "Built aer-tool-worker:phase-02.1 with $Runtime"

