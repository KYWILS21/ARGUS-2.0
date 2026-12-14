# Lets the ARGUS website (https://kywils21.github.io/ARGUS-2.0/) talk to Hermes on this computer.
# Run once from the repo folder:  powershell -ExecutionPolicy Bypass -File setup\web-access.ps1
# Re-run with -NewKey to replace the access key (e.g. if it leaked).
param([switch]$NewKey)
$ErrorActionPreference = "Stop"
$Origin = "https://kywils21.github.io"
$Port = 8642
function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }

if (-not (Get-Command hermes -ErrorAction SilentlyContinue)) { throw "Run setup\install.ps1 first." }

# 1. Turn on Hermes's API server with a strong key, browser access only from your site
Step "Enabling the Hermes API server"
$EnvFile = Join-Path $(if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA "hermes" }) ".env"
$existing = if (Test-Path $EnvFile) { (Get-Content $EnvFile | Where-Object { $_ -match '^API_SERVER_KEY=' }) -replace '^API_SERVER_KEY=', '' } else { "" }
if ($existing -and -not $NewKey) {
    $Key = $existing.Trim('"', "'")
    Write-Host "Keeping your existing access key."
} else {
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $Key = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}
hermes config set API_SERVER_ENABLED true
hermes config set API_SERVER_KEY $Key
hermes config set API_SERVER_CORS_ORIGINS $Origin
hermes config set API_SERVER_PORT $Port

# 2. Public HTTPS address via Tailscale Funnel (free, fixed address)
Step "Setting up Tailscale Funnel"
$ts = Get-Command tailscale -ErrorAction SilentlyContinue
if (-not $ts) {
    Write-Host "Tailscale isn't installed. Install it from https://tailscale.com/download/windows," -ForegroundColor Yellow
    Write-Host "sign in, then re-run this script."
    exit 1
}
tailscale funnel --bg $Port
$status = tailscale funnel status 2>&1 | Out-String
$Url = ([regex]::Match($status, 'https://[a-z0-9\-\.]+\.ts\.net')).Value

# 3. Done
Step "Ready"
Write-Host @"
1. Keep ARGUS running in a PowerShell window:   hermes gateway
2. Open https://kywils21.github.io/ARGUS-2.0/ and click Connect:
     Server address:  $(if ($Url) { $Url } else { '(run: tailscale funnel status)' })
     Access key:      $Key
3. Treat the key like a password: it gives full control of ARGUS on this PC.
   If it ever leaks, run this script with -NewKey and restart 'hermes gateway'.
"@ -ForegroundColor Green
