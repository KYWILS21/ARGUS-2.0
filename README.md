# ARGUS 2.0

Kyle's personal assistant, built on [Hermes Agent](https://github.com/NousResearch/hermes-agent) and running on his own computer.

Hermes provides the core: chat, long-term memory, skills that improve with use, scheduling, voice, and messaging apps. This repo adds what makes it ARGUS:

| Piece | What it does | Where |
|---|---|---|
| Canvas | Courses and assignments | Official Hermes skill (`official/productivity/canvas`) |
| Google | Gmail, Calendar, Drive, Docs, Sheets | Official Hermes skill (`official/productivity/google-workspace`) |
| Website builder | Build, check, preview, version and hand off client sites | `skills/argus/website-builder` |
| Data analyst | Import CSV/Excel, exact SQL answers, charts | `skills/argus/data-analyst` |
| Outbox | Emails and site publishes wait for Kyle's approval | `skills/argus/outbox` + `argus` command |
| Personality | How ARGUS talks and its hard rules | `SOUL.md` |

Your data (sites, datasets, charts, outbox, secrets) lives in `%USERPROFILE%\ARGUS`, outside this repo, so nothing private gets committed.

## Setup (Windows)

1. **Install Hermes** in PowerShell, then pick your AI provider:
   ```powershell
   iex (irm https://hermes-agent.nousresearch.com/install.ps1)
   hermes setup
   ```
2. **Install Python 3.10+** if you don't have it ([python.org](https://www.python.org/downloads/), tick "Add to PATH").
3. **Clone this repo and run setup:**
   ```powershell
   git clone https://github.com/KYWILS21/ARGUS-2.0.git $HOME\ARGUS-2.0
   cd $HOME\ARGUS-2.0
   powershell -ExecutionPolicy Bypass -File setup\install.ps1
   ```
   It asks for your Canvas token (Canvas → Account → Settings → Approved Integrations → New Access Token).
4. **Open a new PowerShell window**, run `hermes`, and say **"set up Google Workspace"**. ARGUS walks you through the Google sign-in.
5. **Optional, for publishing sites:** put a Netlify token in `%USERPROFILE%\ARGUS\secrets.env`.

macOS/Linux/WSL: same steps with `bash setup/install.sh`.

## Use ARGUS from the website (any device)

The site at **https://kywils21.github.io/ARGUS-2.0/** (this repo's `docs/` folder on GitHub Pages) is only the interface. ARGUS itself still runs on your computer; the site talks to it through Hermes's API server, which [Tailscale Funnel](https://tailscale.com/download/windows) (free) gives a fixed `https://….ts.net` address.

1. Install Tailscale and sign in.
2. Run `powershell -ExecutionPolicy Bypass -File setup\web-access.ps1`. It turns on the API server with a random access key, allows browser requests only from `kywils21.github.io`, and starts the Funnel.
3. Keep `hermes gateway` running.
4. Open the site, click **Connect**, and paste the address and key the script printed.

The key gives full control of ARGUS (including its terminal) to whoever has it. Don't share it; replace it with `web-access.ps1 -NewKey` if it leaks. The site works only while your computer is on and `hermes gateway` is running.

## Daily use

Talk to ARGUS in `hermes` (or the Hermes desktop app). Examples:

- "What's due this week on Canvas?"
- "Summarize my unread email and draft replies to anything urgent."
- "Build a website for Joe's Plumbing in Northeast Philly."
- "Import C:\Users\me\Downloads\jobs.csv and tell me which service makes the most money."

### Approving emails and publishes

ARGUS can't send email or publish a site on its own. It queues them and tells you the ID. In PowerShell:

```powershell
argus outbox             # what's waiting
argus approve <id>       # shows it, asks y/N, then sends/publishes
argus reject <id>
argus doctor             # check Google + Netlify setup
```

Hermes is configured (`approvals.deny`) to block ARGUS from running these commands or Gmail's send/reply itself.

## Adding tools later

- **MCP server:** add it under `mcp_servers` in Hermes's `config.yaml` (`%LOCALAPPDATA%\hermes\config.yaml`), then run `/reload-mcp` in chat.
- **New skill:** create `skills/argus/<name>/SKILL.md` in this repo. Hermes picks it up on the next session.
- Only add third-party skills or servers you've read; they run with ARGUS's access.

## Updating

```powershell
cd $HOME\ARGUS-2.0; git pull       # ARGUS's skills and code
hermes update                      # Hermes itself
```

## Development

```powershell
.venv\Scripts\python -m pytest -q
```

## Limits worth knowing

- ARGUS runs only while your computer is on and Hermes is running.
- The approval blocks stop ARGUS from running the send/publish commands. A deliberately malicious skill could still find other ways, so only install skills you trust.
