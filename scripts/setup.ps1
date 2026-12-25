$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$uv = if (Test-Path .tools\bin\uv.exe) { ".\.tools\bin\uv.exe" } else { "uv" }
& $uv sync --frozen --python 3.12
if ($LASTEXITCODE) { throw "Python setup failed" }
npm.cmd ci --prefix apps/web --no-fund
if ($LASTEXITCODE) { throw "Frontend setup failed" }
& .\scripts\build.ps1
