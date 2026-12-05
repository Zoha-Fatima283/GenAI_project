<#
Check that the demo answers, over HTTP, without calling Gemini or any other external service:
  API  GET /health   process is alive
  API  GET /ready    also needs the database
  UI   GET /_stcore/health and GET /   Streamlit is serving
  Public URL (only when NGROK_DOMAIN is set): the same UI health check through ngrok
Exit code 0 when every check passes, 1 otherwise.
#>
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "demo_common.ps1")

$failed = 0
function Show-Check([string]$Name, [string]$Url) {
    $ok = Test-Http $Url 8
    Write-Host ("{0,-22} {1,-6} {2}" -f $Name, $(if ($ok) { "OK" } else { "FAIL" }), $Url) -ForegroundColor $(if ($ok) { "Green" } else { "Red" })
    if (-not $ok) { $script:failed++ }
}

Show-Check "API health" "$($script:ApiUrl)/health"
Show-Check "API ready (database)" "$($script:ApiUrl)/ready"
Show-Check "UI health" "$($script:UiUrl)/_stcore/health"
Show-Check "UI page" "$($script:UiUrl)/"
if ($env:NGROK_DOMAIN) { Show-Check "Public UI health" "https://$($env:NGROK_DOMAIN)/_stcore/health" }
else { Write-Host "Public URL not checked (NGROK_DOMAIN not set)." }

Write-Host "The worker is not checked over HTTP: look for 'celery@... ready.' in its window."
if ($failed -gt 0) { Write-Host "$failed check(s) failed." -ForegroundColor Red; exit 1 }
Write-Host "All checks passed." -ForegroundColor Green
