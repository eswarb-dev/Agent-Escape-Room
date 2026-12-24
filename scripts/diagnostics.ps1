$ErrorActionPreference = "Continue"
$Project = (Resolve-Path (Join-Path $PSScriptRoot ".."))
Set-Location $Project
Write-Host "Project: $Project"
Write-Host "Python:"
& "$Project\.venv\Scripts\python.exe" --version
Write-Host "Container runtimes:"
foreach ($name in @("podman", "docker")) {
    $command = Get-Command $name -ErrorAction SilentlyContinue
    if ($command) { & $command.Source version --format "{{.Client.Version}}" } else { Write-Host "${name}: unavailable" }
}
Write-Host "Ollama:"
try { (Invoke-RestMethod "http://127.0.0.1:11434/api/tags" -TimeoutSec 5).models | Select-Object name, digest } catch { Write-Host "unavailable" }

