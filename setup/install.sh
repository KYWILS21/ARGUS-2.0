#!/usr/bin/env bash
# ARGUS 2.0 setup for macOS / Linux / WSL2. Run from the repo folder:  bash setup/install.sh
# Safe to re-run.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
ARGUS_HOME="${ARGUS_HOME:-$HOME/ARGUS}"
HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
step() { printf '\n==> %s\n' "$1"; }

step "Checking for Hermes Agent"
if ! command -v hermes >/dev/null; then
  echo "Install Hermes first, then re-run:"
  echo "  curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash && hermes setup"
  exit 1
fi

step "Creating ARGUS's Python environment (.venv)"
PY="$(command -v python3 || command -v python)"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || { echo "Need Python 3.10+"; exit 1; }
[ -d "$REPO/.venv" ] || "$PY" -m venv "$REPO/.venv"
"$REPO/.venv/bin/python" -m pip install --quiet --upgrade pip
"$REPO/.venv/bin/python" -m pip install --quiet -e "$REPO[dev]"

step "Setting up $ARGUS_HOME"
mkdir -p "$ARGUS_HOME/bin"
if [ ! -f "$ARGUS_HOME/secrets.env" ]; then
  printf '# Kyle-only settings. ARGUS never receives these.\nNETLIFY_AUTH_TOKEN=\n' > "$ARGUS_HOME/secrets.env"
  chmod 600 "$ARGUS_HOME/secrets.env"
fi
ln -sf "$REPO/.venv/bin/argus" "$ARGUS_HOME/bin/argus"
case ":$PATH:" in *":$ARGUS_HOME/bin:"*) ;; *) echo "Add to your shell profile:  export PATH=\"\$PATH:$ARGUS_HOME/bin\"";; esac

step "Configuring Hermes"
hermes config set ARGUS_PYTHON "$REPO/.venv/bin/python"
hermes config set ARGUS_HOME "$ARGUS_HOME"
hermes config set skills.external_dirs "['$REPO/skills']"
hermes config set approvals.deny "['*argus approve*', '*argus reject*', '*/bin/argus *', '*argus_lib.approve*', '*google_api.py*gmail*send*', '*google_api.py*gmail*reply*', '*gws*gmail*send*', '*secrets.env*']"

step "Installing SOUL.md"
[ -f "$HERMES_HOME/SOUL.md" ] && [ ! -f "$HERMES_HOME/SOUL.md.before-argus" ] && cp "$HERMES_HOME/SOUL.md" "$HERMES_HOME/SOUL.md.before-argus"
cp "$REPO/SOUL.md" "$HERMES_HOME/SOUL.md"

step "Installing official Canvas + Google Workspace skills"
hermes skills install official/productivity/canvas --yes
hermes skills install official/productivity/google-workspace --yes
read -r -p "Canvas URL [https://templeu.instructure.com] (s to skip): " CURL
if [ "$CURL" != "s" ]; then
  CURL="${CURL:-https://templeu.instructure.com}"
  read -r -s -p "Canvas access token: " CTOK; echo
  [ -n "$CTOK" ] && hermes config set CANVAS_BASE_URL "${CURL%/}" && hermes config set CANVAS_API_TOKEN "$CTOK"
fi

step "Checking setup"
"$REPO/.venv/bin/argus" doctor
echo; echo "Done. Run 'hermes', then say: set up Google Workspace"
