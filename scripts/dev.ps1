<#
Developer shortcuts for Windows PowerShell.
  .\scripts\dev.ps1 test      offline tests (no API key)
  .\scripts\dev.ps1 lint      ruff on securespec and tests
  .\scripts\dev.ps1 semgrep   Semgrep rule fixtures (needs $env:SEMGREP_BIN)
  .\scripts\dev.ps1 all       lint, semgrep, test
#>
param([Parameter(Position = 0)][ValidateSet("test", "lint", "semgrep", "all")][string]$Task = "test")

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

function Invoke-Step([string]$Name, [scriptblock]$Body) {
    Write-Host "== $Name" -ForegroundColor Cyan
    & $Body
    if ($LASTEXITCODE -ne 0) { throw "$Name failed (exit $LASTEXITCODE)" }
}

function Test-Suite { Invoke-Step "pytest" { $env:GEMINI_API_KEY = ""; python -m pytest -q -p no:cacheprovider } }
function Test-Lint  { Invoke-Step "ruff"   { ruff check securespec tests } }
function Test-Semgrep {
    if (-not $env:SEMGREP_BIN) { throw "Set SEMGREP_BIN to the semgrep executable first (Semgrep runs in its own venv)." }
    Invoke-Step "semgrep --test" { & $env:SEMGREP_BIN --test --metrics=off securespec/verify/rules }
}

switch ($Task) {
    "test"    { Test-Suite }
    "lint"    { Test-Lint }
    "semgrep" { Test-Semgrep }
    "all"     { Test-Lint; Test-Semgrep; Test-Suite }
}
