<#
Start the demo on this machine (Windows PowerShell), from any directory:
  .\scripts\start_demo.ps1

  1. docker compose: db and redis, then waits until both are healthy
  2. API (port 8000), Celery worker (solo pool, concurrency 1) and Streamlit UI (port 8501), each in its own window
  3. ngrok for port 8501 on the static domain in $env:NGROK_DOMAIN (not stored in the repository)

Secrets (GEMINI_API_KEY, GITHUB_TOKEN, ...) are read by the application from the git-ignored .env.
This script never prints them. DATABASE_URL and REDIS_URL are pointed at 127.0.0.1 for the child windows only; .env is not changed.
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

if (Test-Path -LiteralPath $script:StateFile) { throw "A demo seems to be running already (.demo\state.json exists). Run .\scripts\stop_demo.ps1 first." }
foreach ($p in 8000, 8501) { if (Test-PortOpen $p) { throw "Port $p is already in use. Stop whatever uses it first." } }

# --- 1. db and redis ---
$state = [ordered]@{ started = (Get-Date).ToString("s"); containers = @(); pids = [ordered]@{} }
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
function Start-Window([string]$Name, [string]$Command) {
    $inner = "`$Host.UI.RawUI.WindowTitle = 'Ship It demo: $Name'; Set-Location -LiteralPath '$($script:Root)'; $Command"
    $p = Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoExit", "-NoProfile", "-Command", $inner) -PassThru
    $state.pids[$Name] = $p.Id
    Save-State
}
try {
    Start-Window "api" "& '$python' -m uvicorn securespec.service.main:app --host 127.0.0.1 --port 8000"
    Start-Window "worker" "& '$python' -m celery -A securespec.service.worker worker --loglevel=INFO --concurrency=1 --pool=solo"
    Start-Window "ui" "& '$python' -m streamlit run securespec/ui/app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true"
    if (-not $NoTunnel) { Start-Window "ngrok" "ngrok http --domain=$domain 8501" }
} finally {
    Remove-Item Env:DATABASE_URL, Env:REDIS_URL -ErrorAction SilentlyContinue
}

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
