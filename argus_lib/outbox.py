"""
The approval outbox.

ARGUS (the AI) can only *queue* risky actions here: sending an email or
publishing a website. Nothing happens until Kyle runs `argus approve <id>`
in his own terminal. Hermes is configured to block the AI from running that
command itself (see setup/install.ps1, `approvals.deny`).

Usage (run by the AI):
  python -m argus_lib.outbox email --to a@b.com --subject "Hi" --body "..." [--reply-to MESSAGE_ID]
  python -m argus_lib.outbox publish <site-slug>
  python -m argus_lib.outbox list
"""
import argparse
import json
import secrets
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from argus_lib.paths import _utf8_stdout, sub

KINDS = ("email", "publish")


def _dir() -> Path:
    return sub("outbox")


def _path(item_id: str) -> Path:
    if not item_id.replace("-", "").isalnum():
        raise ValueError(f"Bad outbox id: {item_id!r}")
    return _dir() / f"{item_id}.json"


def queue(kind: str, payload: Dict) -> Dict:
    if kind not in KINDS:
        raise ValueError(f"Unknown kind {kind!r}")
    item = {
        "id": f"{kind}-{time.strftime('%m%d')}-{secrets.token_hex(3)}",
        "kind": kind,
        "status": "pending",
        "created_at": time.time(),
        "payload": payload,
    }
    _path(item["id"]).write_text(json.dumps(item, indent=2), encoding="utf-8")
    return item


def get(item_id: str) -> Optional[Dict]:
    p = _path(item_id)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save(item: Dict) -> None:
    _path(item["id"]).write_text(json.dumps(item, indent=2), encoding="utf-8")


def list_items(status: Optional[str] = "pending") -> List[Dict]:
    items = [json.loads(p.read_text(encoding="utf-8")) for p in _dir().glob("*.json")]
    if status:
        items = [i for i in items if i["status"] == status]
    return sorted(items, key=lambda i: i["created_at"])


def describe(item: Dict) -> str:
    p = item["payload"]
    if item["kind"] == "email":
        head = f"Reply to message {p['reply_to']}" if p.get("reply_to") else f"To: {p['to']}"
        return f"[{item['id']}] EMAIL  {head}\n  Subject: {p.get('subject', '')}\n\n{p['body']}"
    return f"[{item['id']}] PUBLISH website '{p['slug']}' to the public internet (Netlify)"


def main(argv=None) -> int:
    _utf8_stdout()
    ap = argparse.ArgumentParser(prog="outbox", description="Queue actions for Kyle's approval.")
    sp = ap.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("email", help="Queue an email (it is NOT sent until Kyle approves)")
    e.add_argument("--to", default="")
    e.add_argument("--subject", default="")
    e.add_argument("--body", required=True)
    e.add_argument("--reply-to", default="", help="Gmail message ID to reply to (threads the reply)")
    e.add_argument("--html", action="store_true")
    pub = sp.add_parser("publish", help="Queue publishing a website to Netlify")
    pub.add_argument("slug")
    sp.add_parser("list", help="Show items waiting for approval")
    a = ap.parse_args(argv)

    if a.cmd == "list":
        items = list_items()
        print("\n\n".join(describe(i) for i in items) if items else "Nothing is waiting for approval.")
        return 0
    if a.cmd == "email":
        if not a.to and not a.reply_to:
            ap.error("give --to or --reply-to")
        item = queue("email", {"to": a.to, "subject": a.subject, "body": a.body,
                               "reply_to": a.reply_to, "html": a.html})
    else:
        from argus_lib import sites
        result = sites.check(a.slug)
        if result["errors"]:
            print(sites.format_check(a.slug, result))
            print("\nNot queued: fix the errors first.")
            return 1
        item = queue("publish", {"slug": sites.clean_slug(a.slug)})
        if result["warnings"]:
            print(sites.format_check(a.slug, result) + "\n")
    print(describe(item))
    print(f"\nQueued for approval. Kyle approves it by running:  argus approve {item['id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
