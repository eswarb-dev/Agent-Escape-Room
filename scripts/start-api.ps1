$ErrorActionPreference = "Stop"
$Project = (Resolve-Path (Join-Path $PSScriptRoot ".."))
Set-Location $Project
& "$Project\.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000

