param([string] $Allow = (Join-Path $PSScriptRoot "..\examples"), [switch]$Dev)
$ErrorActionPreference = "Stop"
$approved = (Resolve-Path -LiteralPath $Allow).Path
Set-Location (Join-Path $PSScriptRoot "..")
if ($Dev) {
    & .\.venv\Scripts\stacklens.exe serve --allow $approved --dev
} else {
    & .\.venv\Scripts\stacklens.exe serve --allow $approved
}
exit $LASTEXITCODE
