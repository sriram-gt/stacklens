$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
npm.cmd run build --prefix apps/web
if ($LASTEXITCODE) { throw "Frontend build failed" }
