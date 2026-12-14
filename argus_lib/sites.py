"""
Website builder helpers. Each site is a folder: ARGUS_HOME/sites/<slug>/index.html (+ any assets).

Usage (run by the AI):
  python -m argus_lib.sites new <slug>        # create the folder, print its path
  python -m argus_lib.sites snapshot <slug>   # save a version BEFORE editing
  python -m argus_lib.sites check <slug>      # pre-publish quality checks
  python -m argus_lib.sites preview <slug>    # open it in Kyle's browser
  python -m argus_lib.sites versions <slug>
  python -m argus_lib.sites revert <slug> [version]
  python -m argus_lib.sites export <slug>     # zip for a client, prints the path
  python -m argus_lib.sites list

Publishing is not available here: queue it with `python -m argus_lib.outbox publish <slug>`.
"""
import argparse
import io
import json
import os
import re
import sys
import time
import webbrowser
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

import httpx

from argus_lib.paths import _utf8_stdout, argus_home, sub

NETLIFY_API = "https://api.netlify.com/api/v1"
PLACEHOLDERS = ["lorem ipsum", "example.com", "your business name", "(555)", "555-0", "placeholder", "todo:"]


def clean_slug(slug: str) -> str:
    s = re.sub(r"[^a-z0-9\-]+", "-", (slug or "").lower()).strip("-")[:64]
    if not s:
        raise ValueError("Site name must contain letters or numbers.")
    return s


def site_dir(slug: str) -> Path:
    return sub("sites") / clean_slug(slug)


def _history_dir(slug: str) -> Path:
    d = sub("site-history") / clean_slug(slug)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _deploy_file() -> Path:
    return argus_home() / "deployments.json"


def _zip_dir(folder: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(folder).as_posix())
    return buf.getvalue()


# ---------------------------------------------------------------- lifecycle
def new(slug: str) -> Path:
    d = site_dir(slug)
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_sites() -> List[Dict]:
    deps = _load_deployments()
    out = []
    for d in sorted(sub("sites").iterdir()):
        if d.is_dir():
            out.append({"slug": d.name, "has_index": (d / "index.html").exists(),
                        "versions": len(versions(d.name)), "public_url": deps.get(d.name, {}).get("url")})
    return out


def snapshot(slug: str) -> Optional[str]:
    d = site_dir(slug)
    if not d.exists() or not any(d.iterdir()):
        return None
    hist = _history_dir(slug)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{len(list(hist.glob('*.zip'))) + 1:03d}.zip"
    (hist / name).write_bytes(_zip_dir(d))
    return name


def versions(slug: str) -> List[str]:
    return sorted(p.name for p in _history_dir(slug).glob("*.zip"))


def revert(slug: str, version: str = "") -> str:
    vs = versions(slug)
    if not vs:
        return f"No saved versions of '{clean_slug(slug)}'."
    if version and version not in vs:
        return f"Version '{version}' not found. Available: {', '.join(vs[-10:])}"
    target = version or vs[-1]
    snapshot(slug)  # make the revert itself undoable
    d = site_dir(slug)
    for f in sorted(d.rglob("*"), reverse=True):
        f.unlink() if f.is_file() else f.rmdir()
    with zipfile.ZipFile(_history_dir(slug) / target) as z:
        for m in z.namelist():
            dest = (d / m).resolve()
            if d.resolve() not in dest.parents and dest != d.resolve():
                raise ValueError(f"Unsafe path in snapshot: {m}")
        z.extractall(d)
    return f"Reverted '{clean_slug(slug)}' to {target}. The previous state was saved first."


# ---------------------------------------------------------------- checks
def check(slug: str) -> Dict[str, List[str]]:
    index = site_dir(slug) / "index.html"
    if not index.exists():
        return {"errors": [f"{index} does not exist."], "warnings": []}
    html = index.read_text(encoding="utf-8", errors="ignore")
    low = html.lower()
    errors, warnings = [], []
    if "<html" not in low:
        errors.append("index.html is not a full HTML document.")
    if not re.search(r"<title>\s*[^<\s][^<]*</title>", html, re.I):
        errors.append("Missing or empty <title>.")
    if not re.search(r'name=["\']viewport["\']', html, re.I):
        warnings.append("No mobile viewport meta tag; it may look broken on phones.")
    if not re.search(r'<meta[^>]+name=["\']description["\']', html, re.I):
        warnings.append("No meta description (hurts Google search results).")
    for marker in PLACEHOLDERS:
        if marker in low:
            warnings.append(f"Contains placeholder text: '{marker}'.")
    no_alt = [i for i in re.findall(r"<img\b[^>]*>", html, re.I) if not re.search(r"\balt=", i, re.I)]
    if no_alt:
        warnings.append(f"{len(no_alt)} image(s) missing alt text.")
    if re.search(r'(src|href)=["\']http://', html, re.I):
        warnings.append("Loads something over http:// (browsers block it on https sites).")
    for ref in re.findall(r'(?:src|href)=["\']([^"\'#?]+)["\']', html, re.I):
        if not re.match(r"^(https?:|mailto:|tel:|data:|//)", ref) and not (site_dir(slug) / ref.lstrip("/")).exists():
            warnings.append(f"Broken local link: {ref}")
    total = sum(f.stat().st_size for f in site_dir(slug).rglob("*") if f.is_file())
    if total > 5_000_000:
        warnings.append(f"Site is {total / 1e6:.1f} MB; it may load slowly.")
    return {"errors": errors, "warnings": warnings}


def format_check(slug: str, r: Dict[str, List[str]]) -> str:
    lines = [f"Pre-publish check for '{clean_slug(slug)}':"]
    if not r["errors"] and not r["warnings"]:
        lines.append("  All checks passed.")
    lines += [f"  ERROR: {e}" for e in r["errors"]] + [f"  WARNING: {w}" for w in r["warnings"]]
    return "\n".join(lines)


def export(slug: str) -> Path:
    d = site_dir(slug)
    if not (d / "index.html").exists():
        raise FileNotFoundError(f"No index.html in {d}")
    out = sub("exports") / f"{clean_slug(slug)}-{time.strftime('%Y%m%d')}.zip"
    out.write_bytes(_zip_dir(d))
    return out


# ---------------------------------------------------------------- publish (approval only)
def _load_deployments() -> Dict:
    f = _deploy_file()
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def publish(slug: str, token: str, client: Optional[httpx.Client] = None) -> str:
    """Deploy to Netlify. Called only by `argus approve`, never by the AI."""
    slug = clean_slug(slug)
    if not token:
        return "NETLIFY_AUTH_TOKEN is not set in ARGUS's secrets file."
    r = check(slug)
    if r["errors"]:
        return format_check(slug, r) + "\nNot published."
    deps = _load_deployments()
    dep = deps.get(slug, {})
    headers = {"Authorization": f"Bearer {token}", "User-Agent": "ARGUS"}
    own = client is None
    client = client or httpx.Client(timeout=120)
    try:
        if not dep.get("site_id"):
            resp = client.post(f"{NETLIFY_API}/sites", headers=headers, json={})
            resp.raise_for_status()
            s = resp.json()
            dep = {"site_id": s["id"], "url": s.get("ssl_url") or s.get("url"), "admin_url": s.get("admin_url", "")}
        resp = client.post(f"{NETLIFY_API}/sites/{dep['site_id']}/deploys",
                           headers={**headers, "Content-Type": "application/zip"}, content=_zip_dir(site_dir(slug)))
        resp.raise_for_status()
    except httpx.HTTPStatusError as e:
        return f"Netlify rejected the publish ({e.response.status_code}): {e.response.text[:300]}"
    except httpx.HTTPError as e:
        return f"Couldn't reach Netlify: {e}"
    finally:
        if own:
            client.close()
    dep["last_deployed_at"] = time.time()
    deps[slug] = dep
    _deploy_file().write_text(json.dumps(deps, indent=2), encoding="utf-8")
    msg = f"Published '{slug}': {dep['url']}"
    if dep.get("admin_url"):
        msg += f"\nNetlify settings (custom domain etc.): {dep['admin_url']}"
    return msg


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    _utf8_stdout()
    ap = argparse.ArgumentParser(prog="sites")
    sp = ap.add_subparsers(dest="cmd", required=True)
    for c in ("new", "snapshot", "check", "preview", "versions", "export"):
        sp.add_parser(c).add_argument("slug")
    rv = sp.add_parser("revert")
    rv.add_argument("slug")
    rv.add_argument("version", nargs="?", default="")
    sp.add_parser("list")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "new":
            print(f"Write the site's files into: {new(a.slug)}\nThe main page must be index.html.")
        elif a.cmd == "snapshot":
            name = snapshot(a.slug)
            print(f"Saved version {name}." if name else "Nothing to save yet (site is empty).")
        elif a.cmd == "check":
            r = check(a.slug)
            print(format_check(a.slug, r))
            return 1 if r["errors"] else 0
        elif a.cmd == "preview":
            index = site_dir(a.slug) / "index.html"
            if not index.exists():
                print(f"No index.html in {site_dir(a.slug)}")
                return 1
            webbrowser.open(index.resolve().as_uri())
            print(f"Opened {index} in the browser.")
        elif a.cmd == "versions":
            vs = versions(a.slug)
            print("\n".join(vs) if vs else "No saved versions yet.")
        elif a.cmd == "revert":
            print(revert(a.slug, a.version))
        elif a.cmd == "export":
            print(f"Client zip: {export(a.slug)}")
        elif a.cmd == "list":
            rows = list_sites()
            print("\n".join(f"{r['slug']}: {'ok' if r['has_index'] else 'no index.html'}, "
                            f"{r['versions']} versions, public: {r['public_url'] or 'not published'}"
                            for r in rows) if rows else "No sites yet.")
    except (ValueError, FileNotFoundError) as e:
        print(f"Error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
