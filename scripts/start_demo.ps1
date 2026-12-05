<#
Start the demo on this machine (Windows PowerShell), from any directory:
  .\scripts\start_demo.ps1

  1. docker compose: db and redis, then waits until both are healthy
  2. API (port 8000), Celery worker (solo pool, concurrency 1) and Streamlit UI (port 8501), each in its own window
  3. ngrok for port 8501 on the static domain in $env:NGROK_DOMAIN (not stored in the repository)

Secrets (GEMINI_API_KEY, GITHUB_TOKEN, ...) are read by the application from the git-ignored .env.
SERVICE_API_KEY must be in .env. The API and the UI windows get it as a process environment variable (the UI reads it only from
its environment, not from .env); it is never on a command line, in .demo\state.json, or on screen (only its length is reported).
This script never prints secrets. If it fails before everything is up, it rolls back: windows it opened are closed, containers it
started are stopped, and .demo\state.json is removed. DATABASE_URL and REDIS_URL are pointed at 127.0.0.1 for the child windows only; .env is not changed.
Stop everything with .\scripts\stop_demo.ps1. This is a laptop demo: it runs only while this machine and these windows are up.

  -NoTunnel   do not start ngrok (local URLs only)
#>
param([switch]$NoTunnel)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "demo_common.ps1")
Set-Location -LiteralPath $script:Root

# --- preconditions (fail early, before starting anything) ---
if (-not (Test-Path -LiteralPath (Join-Path $script:Root ".env"))) {
    throw ".env not found. Copy .env.example to .env and fill it in (see README, Configuration)."
}
$db = Get-LoopbackUrl "DATABASE_URL"
$redis = Get-LoopbackUrl "REDIS_URL"
if (-not $db -or -not $redis) { throw "DATABASE_URL and REDIS_URL must be set in .env." }
$serviceKey = Get-DotEnvValue "SERVICE_API_KEY"
if (-not $serviceKey) { throw "SERVICE_API_KEY is missing or empty in .env. Set it there (the UI needs it to call the API), then run this script again. Nothing was started." }

$venvPython = Join-Path $script:Root ".venv\Scripts\python.exe"
$python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { "python" }
& $python -c "import celery, uvicorn, streamlit" 2>$null
if ($LASTEXITCODE -ne 0) { throw "celery, uvicorn or streamlit is not importable with '$python'. Create the virtual environment and install requirements.txt and requirements-ui.txt (README, Prerequisites)." }

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw "docker not found on PATH. Start Docker Desktop." }
& docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker is not running. Start Docker Desktop and try again." }

$domain = $env:NGROK_DOMAIN
if (-not $NoTunnel) {
    if (-not $domain) { throw "NGROK_DOMAIN is not set. Set it for this window, e.g.  `$env:NGROK_DOMAIN = 'your-name.ngrok-free.dev'  (or use -NoTunnel)." }
    if ($domain -notmatch '^[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}$') { throw "NGROK_DOMAIN must be a bare host name such as your-name.ngrok-free.dev (no https://, no path)." }
    if (-not (Get-Command ngrok -ErrorAction SilentlyContinue)) { throw "ngrok not found on PATH (use -NoTunnel for local URLs only)." }
}

$old = Read-DemoState
if ($old) {
    $alive = @($old.pids.PSObject.Properties | Where-Object { Get-Process -Id ([int]$_.Value) -ErrorAction SilentlyContinue })
    if ($alive.Count -gt 0) { throw "A demo started by this script is still running. Run .\scripts\stop_demo.ps1 first." }
    Remove-Item -LiteralPath $script:StateFile -Force   # stale: every recorded window is gone
}
foreach ($p in 8000, 8501) { if (Test-PortOpen $p) { throw "Port $p is already in use. Stop whatever uses it first." } }

# --- 1. db and redis ---
$state = [ordered]@{ started = (Get-Date).ToString("s"); containers = @(); pids = [ordered]@{} }
function Undo-Start {
    # Roll back a failed start: close the windows opened, stop the containers this run started, remove the state file.
    foreach ($k in @($state.pids.Keys)) { & taskkill /PID $state.pids[$k] /T /F *> $null }
    if (@($state.containers).Count -gt 0) { & docker compose stop @($state.containers) *> $null }
    Remove-Item Env:DATABASE_URL, Env:REDIS_URL, Env:SERVICE_API_KEY -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $script:StateFile -Force -ErrorAction SilentlyContinue
}
try {
foreach ($svc in "db", "redis") { if ((Get-ContainerHealth $svc) -ne "healthy") { $state.containers += $svc } }
Write-Host "Starting db and redis ..." -ForegroundColor Cyan
& docker compose up -d db redis
if ($LASTEXITCODE -ne 0) { throw "docker compose up failed." }
$deadline = (Get-Date).AddSeconds(120)
do {
    $h = @("db", "redis") | ForEach-Object { Get-ContainerHealth $_ }
    $ok = -not ($h | Where-Object { $_ -ne "healthy" })
    if (-not $ok) { Start-Sleep -Seconds 3 }
} until ($ok -or (Get-Date) -gt $deadline)
if (-not $ok) { throw "db/redis did not become healthy within 120 s (db: $($h[0]), redis: $($h[1])). Check: docker compose logs db redis" }
Write-Host "db and redis are healthy." -ForegroundColor Green

New-Item -ItemType Directory -Force -Path $script:StateDir | Out-Null
function Save-State { $state | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $script:StateFile -Encoding UTF8 }
Save-State

# --- 2. API, worker, UI (child windows inherit these two variables from this process only) ---
$env:DATABASE_URL = $db
$env:REDIS_URL = $redis
function Start-Window([string]$Name, [string]$Command, [switch]$WithServiceKey) {
    $inner = "`$Host.UI.RawUI.WindowTitle = 'Ship It demo: $Name'; Set-Location -LiteralPath '$($script:Root)'; $Command"
    # The key goes into this process's environment only for the Start-Process call, so only this child inherits it.
    if ($WithServiceKey) { $env:SERVICE_API_KEY = $serviceKey }
    try { $p = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-NoProfile", "-Command", $inner) -PassThru }
    finally { Remove-Item Env:SERVICE_API_KEY -ErrorAction SilentlyContinue }
    $state.pids[$Name] = $p.Id
    Save-State
}
try {
    Start-Window "api" "& '$python' -m uvicorn securespec.service.main:app --host 127.0.0.1 --port 8000" -WithServiceKey
    Start-Window "worker" "& '$python' -m celery -A securespec.service.worker worker --loglevel=INFO --concurrency=1 --pool=solo"
    Start-Window "ui" "& '$python' -m streamlit run securespec/ui/app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true" -WithServiceKey
    if (-not $NoTunnel) { Start-Window "ngrok" "ngrok http --domain=$domain 8501" }
} finally {
    Remove-Item Env:DATABASE_URL, Env:REDIS_URL -ErrorAction SilentlyContinue
}
} catch {
    Undo-Start
    Write-Host "Start failed; rolled back (windows closed, containers this run started stopped, state removed)." -ForegroundColor Red
    throw
}

Write-Host "SERVICE_API_KEY: found in .env ($($serviceKey.Length) characters), passed to the API and UI windows only." -ForegroundColor Cyan
# --- wait for the HTTP services ---
Write-Host "Waiting for the API and the UI (up to 120 s) ..." -ForegroundColor Cyan
$apiOk = Wait-Http "$($script:ApiUrl)/ready" 120
$uiOk = Wait-Http "$($script:UiUrl)/_stcore/health" 120
Write-Host ("API  /ready : " + $(if ($apiOk) { "ok" } else { "NOT ANSWERING (see the api window)" }))
Write-Host ("UI   health : " + $(if ($uiOk) { "ok" } else { "NOT ANSWERING (see the ui window)" }))
Write-Host "Worker      : look for 'celery@... ready.' in the worker window (the first task can take about two minutes to load models)."

Write-Host ""
Write-Host "Local URL  : $($script:UiUrl)" -ForegroundColor Green
if (-not $NoTunnel) { Write-Host "Public URL : https://$domain   (works only while this machine, these windows and ngrok are running)" -ForegroundColor Green }
Write-Host "Check      : .\scripts\check_demo.ps1"
Write-Host "Stop       : .\scripts\stop_demo.ps1"
if (-not ($apiOk -and $uiOk)) { exit 1 }
