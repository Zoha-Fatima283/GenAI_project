# Shared helpers for start_demo.ps1, stop_demo.ps1 and check_demo.ps1 (dot-sourced; not run on its own).
# Nothing here prints the contents of .env.

$script:Root = Split-Path $PSScriptRoot -Parent
$script:StateDir = Join-Path $script:Root ".demo"
$script:StateFile = Join-Path $script:StateDir "state.json"
$script:ApiUrl = "http://127.0.0.1:8000"
$script:UiUrl = "http://127.0.0.1:8501"

function Get-DotEnvValue([string]$Name) {
    # Value of NAME from .env, or $null when absent or empty. Accepts spaces around "=", optional single or double
    # quotes, and a trailing "  # comment" on unquoted values. The caller must never print the result.
    $file = Join-Path $script:Root ".env"
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    $pattern = '^\s*(?:export\s+)?' + [regex]::Escape($Name) + '\s*=\s*(.*)$'
    foreach ($line in (Get-Content -LiteralPath $file)) {
        if ($line -notmatch $pattern) { continue }
        $v = $Matches[1].Trim()
        if ($v -match '^"([^"]*)"' -or $v -match "^'([^']*)'") { $v = $Matches[1] }
        else { $v = ($v -replace '\s+#.*$', '').Trim() }
        if ($v) { return $v }
        return $null
    }
    return $null
}

function Get-LoopbackUrl([string]$Name) {
    # localhost can resolve to ::1 first on Windows and then the connection waits forever: use 127.0.0.1.
    $v = Get-DotEnvValue $Name
    if (-not $v) { return $null }
    return ($v -replace "@localhost:", "@127.0.0.1:") -replace "//localhost:", "//127.0.0.1:"
}

function Test-Http([string]$Url, [int]$TimeoutSec = 5) {
    # True when the URL answers HTTP 200. No request body, no authentication.
    try {
        $r = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $TimeoutSec
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

function Wait-Http([string]$Url, [int]$TimeoutSec) {
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-Http $Url 3) { return $true }
        Start-Sleep -Seconds 2
    }
    return $false
}

function Test-PortOpen([int]$Port) {
    $c = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $c.BeginConnect("127.0.0.1", $Port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(500) -and $c.Connected) { return $true }
        return $false
    } catch { return $false } finally { $c.Close() }
}

function Get-ContainerHealth([string]$Service) {
    $id = (& docker compose ps -q $Service 2>$null | Select-Object -First 1)
    if (-not $id) { return "missing" }
    $h = (& docker inspect --format "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}" $id 2>$null)
    if (-not $h) { return "missing" }
    return "$h".Trim()
}

function Read-DemoState {
    if (-not (Test-Path -LiteralPath $script:StateFile)) { return $null }
    return Get-Content -LiteralPath $script:StateFile -Raw | ConvertFrom-Json
}
