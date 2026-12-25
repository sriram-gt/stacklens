param([switch]$Browser)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
& .\.venv\Scripts\ruff.exe check src tests scripts
if ($LASTEXITCODE) { throw "Ruff failed" }
& .\.venv\Scripts\mypy.exe src
if ($LASTEXITCODE) { throw "Backend type checking failed" }
& .\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE) { throw "Backend tests failed" }
npm.cmd run lint --prefix apps/web
if ($LASTEXITCODE) { throw "Frontend lint failed" }
npm.cmd test --prefix apps/web
if ($LASTEXITCODE) { throw "Frontend tests failed" }
& .\scripts\build.ps1
if ($Browser) {
    if (Test-Path .tools\browsers) { $env:PLAYWRIGHT_BROWSERS_PATH = (Resolve-Path .tools\browsers).Path }
    & .\.venv\Scripts\python.exe scripts/e2e.py
    if ($LASTEXITCODE) { throw "Browser tests failed" }
}
