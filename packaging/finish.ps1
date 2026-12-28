# Run only after installer and application tests pass.
[CmdletBinding()]
param([switch]$KeepCache)
$ErrorActionPreference='Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    & .venv/Scripts/python.exe -X utf8 packaging/release.py
    if($LASTEXITCODE -ne 0){throw 'Release verification failed. Caches left in place.'}
    if(!$KeepCache){& ./packaging/clean_verified.ps1}
} finally {
    Pop-Location
}
