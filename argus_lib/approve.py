"""
`argus` — Kyle's approval command. Run it in your own terminal (PowerShell), not through ARGUS.
Hermes is configured to block the AI from running it.

  argus outbox            list what's waiting
  argus approve <id>      send the email / publish the site
  argus reject <id>       throw it away
  argus doctor            check that email sending and publishing are set up
"""
import argparse
import os
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Dict

from argus_lib import outbox, sites
from argus_lib.paths import _utf8_stdout, argus_home


def load_secrets() -> Dict[str, str]:
    """Kyle-only settings in ARGUS_HOME/secrets.env. Deliberately NOT in Hermes's .env,
    so the AI's terminal never receives them."""
    f = argus_home() / "secrets.env"
    vals: Dict[str, str] = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def hermes_home() -> Path:
    if os.environ.get("HERMES_HOME"):
        return Path(os.environ["HERMES_HOME"])
    if platform.system() == "Windows" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "hermes"
    return Path.home() / ".hermes"


def google_api_script() -> Path:
    return hermes_home() / "skills" / "productivity" / "google-workspace" / "scripts" / "google_api.py"


def send_email(payload: Dict, runner=subprocess.run) -> str:
    script = google_api_script()
    if not script.exists():
        return f"Google Workspace skill not found at {script}. Run: hermes skills install official/productivity/google-workspace"
    if payload.get("reply_to"):
        cmd = [sys.executable, str(script), "gmail", "reply", payload["reply_to"], "--body", payload["body"]]
    else:
        cmd = [sys.executable, str(script), "gmail", "send", "--to", payload["to"],
               "--subject", payload.get("subject", ""), "--body", payload["body"]]
        if payload.get("html"):
            cmd.append("--html")
    env = {**os.environ, "HERMES_HOME": str(hermes_home())}
    r = runner(cmd, capture_output=True, text=True, env=env, timeout=120)
    if r.returncode != 0:
        return f"FAILED: {(r.stderr or r.stdout).strip()[:500]}"
    return "Sent."


def approve(item_id: str, runner=subprocess.run, http_client=None) -> str:
    item = outbox.get(item_id)
    if not item:
        return f"No outbox item '{item_id}'."
    if item["status"] != "pending":
        return f"'{item_id}' is already {item['status']}."
    if item["kind"] == "email":
        result = send_email(item["payload"], runner)
        ok = result == "Sent."
    else:
        result = sites.publish(item["payload"]["slug"], load_secrets().get("NETLIFY_AUTH_TOKEN", ""), http_client)
        ok = result.startswith("Published")
    if ok:
        item["status"] = "done"
        item["done_at"] = time.time()
    item["last_result"] = result
    outbox.save(item)
    return result if ok else result + "\nStill in the outbox; fix the problem and approve again."


def reject(item_id: str) -> str:
    item = outbox.get(item_id)
    if not item or item["status"] != "pending":
        return f"No pending item '{item_id}'."
    item["status"] = "rejected"
    outbox.save(item)
    return f"Rejected {item_id}."


def doctor() -> str:
    s = load_secrets()
    lines = [f"ARGUS data folder: {argus_home()}", f"Hermes folder:     {hermes_home()}"]
    lines.append(("OK " if google_api_script().exists() else "MISSING ") + f"Google skill: {google_api_script()}")
    lines.append(("OK " if (hermes_home() / "google_token.json").exists() else "MISSING ")
                 + "Google sign-in (ask ARGUS: 'set up Google Workspace')")
    lines.append(("OK " if s.get("NETLIFY_AUTH_TOKEN") else "MISSING ")
                 + f"NETLIFY_AUTH_TOKEN in {argus_home() / 'secrets.env'}")
    return "\n".join(lines)


def main(argv=None) -> int:
    _utf8_stdout()
    ap = argparse.ArgumentParser(prog="argus", description="Approve what ARGUS queued.")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("outbox")
    sp.add_parser("approve").add_argument("id")
    sp.add_parser("reject").add_argument("id")
    sp.add_parser("doctor")
    a = ap.parse_args(argv)
    if a.cmd == "outbox":
        items = outbox.list_items()
        print("\n\n".join(outbox.describe(i) for i in items) if items else "Nothing is waiting for approval.")
    elif a.cmd == "approve":
        item = outbox.get(a.id)
        if item and item["status"] == "pending":
            print(outbox.describe(item) + "\n")
            if sys.stdin.isatty() and input("Approve this? [y/N] ").strip().lower() != "y":
                print("Cancelled.")
                return 1
        print(approve(a.id))
    elif a.cmd == "reject":
        print(reject(a.id))
    else:
        print(doctor())
    return 0


if __name__ == "__main__":
    sys.exit(main())
