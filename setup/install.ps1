# ARGUS 2.0 setup for Windows. Run from the repo folder in PowerShell:
#   powershell -ExecutionPolicy Bypass -File setup\install.ps1
# Safe to re-run: it updates things in place.

$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $PSScriptRoot
$ArgusHome = if ($env:ARGUS_HOME) { $env:ARGUS_HOME } else { Join-Path $env:USERPROFILE "ARGUS" }
$HermesHome = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA "hermes" }

function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Fwd($p) { return ($p -replace '\\', '/') }

# 1. Hermes must already be installed --------------------------------------------------
Step "Checking for Hermes Agent"
if (-not (Get-Command hermes -ErrorAction SilentlyContinue)) {
    Write-Host "Hermes isn't installed yet. Install it first, then re-run this script:" -ForegroundColor Yellow
    Write-Host "  iex (irm https://hermes-agent.nousresearch.com/install.ps1)"
    Write-Host "  hermes setup      # pick your AI model provider"
    exit 1
}
Write-Host "Found: $((Get-Command hermes).Source)"

# 2. Python environment for ARGUS's own tools ---------------------------------------------
Step "Creating ARGUS's Python environment (.venv)"
$pyCmd = $null; $pyArgs = @()
if ((Get-Command py -ErrorAction SilentlyContinue) -and ((& py -3 -c "import sys; print(sys.version_info >= (3, 10))" 2>$null) -eq "True")) {
    $pyCmd = "py"; $pyArgs = @("-3")
} elseif ((Get-Command python -ErrorAction SilentlyContinue) -and ((& python -c "import sys; print(sys.version_info >= (3, 10))" 2>$null) -eq "True")) {
    $pyCmd = "python"
}
if (-not $pyCmd) {
    Write-Host "Python 3.10+ not found. Install it from https://www.python.org/downloads/ (tick 'Add to PATH') and re-run." -ForegroundColor Yellow
    exit 1
}
$Venv = Join-Path $Repo ".venv"
if (-not (Test-Path $Venv)) { & $pyCmd @pyArgs -m venv $Venv }
$VenvPy = Join-Path $Venv "Scripts\python.exe"
& $VenvPy -m pip install --quiet --upgrade pip
& $VenvPy -m pip install --quiet -e "$Repo[dev]"
if ($LASTEXITCODE) { throw "pip install failed" }

# 3. ARGUS data folder + Kyle-only secrets file -------------------------------------------
Step "Setting up the ARGUS data folder: $ArgusHome"
New-Item -ItemType Directory -Force -Path $ArgusHome, (Join-Path $ArgusHome "bin") | Out-Null
$Secrets = Join-Path $ArgusHome "secrets.env"
if (-not (Test-Path $Secrets)) {
    @"
# Kyle-only settings. ARGUS's AI never receives these.
# Netlify token for publishing sites: Netlify > User settings > Applications > Personal access tokens
NETLIFY_AUTH_TOKEN=
"@ | Set-Content -Encoding UTF8 $Secrets
}

# 4. 'argus' approval command on PATH ------------------------------------------------------
Step "Installing the 'argus' approval command"
$Shim = Join-Path $ArgusHome "bin\argus.cmd"
"@`"$(Join-Path $Venv 'Scripts\argus.exe')`" %*" | Set-Content -Encoding ASCII $Shim
$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
$BinDir = Join-Path $ArgusHome "bin"
if (($UserPath -split ';') -notcontains $BinDir) {
    [Environment]::SetEnvironmentVariable("Path", "$UserPath;$BinDir", "User")
    Write-Host "Added $BinDir to your PATH (open a new terminal for it to take effect)."
}

# 5. Point Hermes at ARGUS -------------------------------------------------------------------
Step "Configuring Hermes"
hermes config set ARGUS_PYTHON (Fwd $VenvPy)
hermes config set ARGUS_HOME (Fwd $ArgusHome)
# YAML lists with single quotes: Windows PowerShell drops double quotes when calling .exe files.
hermes config set skills.external_dirs "['$(Fwd (Join-Path $Repo 'skills'))']"
# Commands the AI may never run, even if it is tricked. Kyle approves in his own terminal.
$Deny = @(
    "*argus approve*", "*argus reject*", "*argus.exe*", "*argus.cmd*", "*argus_lib.approve*",
    "*google_api.py*gmail*send*", "*google_api.py*gmail*reply*", "*gws*gmail*send*",
    "*secrets.env*"
) | ForEach-Object { "'$_'" }
hermes config set approvals.deny "[$($Deny -join ', ')]"

# 6. ARGUS personality -------------------------------------------------------------------------
Step "Installing ARGUS's personality (SOUL.md)"
$Soul = Join-Path $HermesHome "SOUL.md"
if ((Test-Path $Soul) -and -not (Test-Path "$Soul.before-argus")) { Copy-Item $Soul "$Soul.before-argus" }
Copy-Item (Join-Path $Repo "SOUL.md") $Soul -Force

# 7. Official Canvas + Google skills -----------------------------------------------------------
Step "Installing the official Canvas and Google Workspace skills"
hermes skills install official/productivity/canvas --yes
hermes skills install official/productivity/google-workspace --yes

$canvasUrl = Read-Host "Canvas URL [https://templeu.instructure.com] (Enter to accept, 's' to skip Canvas)"
if ($canvasUrl -ne "s") {
    if (-not $canvasUrl) { $canvasUrl = "https://templeu.instructure.com" }
    Write-Host "Create a token in Canvas: Account > Settings > Approved Integrations > + New Access Token"
    $tok = Read-Host "Paste your Canvas access token" -AsSecureString
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($tok))
    if ($plain) {
        hermes config set CANVAS_BASE_URL $canvasUrl.TrimEnd('/')
        hermes config set CANVAS_API_TOKEN $plain
    }
}

# 8. Check -----------------------------------------------------------------------------------------
Step "Checking setup"
& (Join-Path $Venv "Scripts\argus.exe") doctor
Write-Host @"

Done. Next:
  1. Open a NEW PowerShell window and run:  hermes
  2. Say: "set up Google Workspace" and follow the sign-in steps.
  3. Optional: put your Netlify token in $Secrets to enable publishing.
"@ -ForegroundColor Green
