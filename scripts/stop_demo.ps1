<#
Stop what .\scripts\start_demo.ps1 started: the API, worker, UI and ngrok windows (with their child processes),
and the db and redis containers if the start script had to start them. Containers are stopped, not removed: the data is kept.
It never runs "docker compose down" and never touches volumes.
#>
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "demo_common.ps1")
Set-Location -LiteralPath $script:Root

$state = Read-DemoState
if (-not $state) { Write-Host "No .demo\state.json: nothing recorded as started by start_demo.ps1."; exit 0 }

foreach ($prop in $state.pids.PSObject.Properties) {
    $procId = [int]$prop.Value
    if (Get-Process -Id $procId -ErrorAction SilentlyContinue) {
        & taskkill /PID $procId /T /F *> $null
        Write-Host "Stopped $($prop.Name) (window pid $procId)."
    } else {
        Write-Host "$($prop.Name) was already stopped."
    }
}

$containers = @($state.containers)
if ($containers.Count -gt 0 -and (Get-Command docker -ErrorAction SilentlyContinue)) {
    & docker compose stop @containers
    Write-Host "Stopped containers: $($containers -join ', ') (kept, with data)."
} else {
    Write-Host "db and redis were already running before the demo started; left running."
}

Remove-Item -LiteralPath $script:StateFile -Force
Write-Host "Demo stopped." -ForegroundColor Green
