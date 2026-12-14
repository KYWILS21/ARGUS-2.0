"""Where ARGUS keeps its working data (outside the git repo, so nothing private gets committed)."""
import os
from pathlib import Path


def argus_home() -> Path:
    home = Path(os.environ.get("ARGUS_HOME") or (Path.home() / "ARGUS")).expanduser()
    home.mkdir(parents=True, exist_ok=True)
    return home


def sub(name: str) -> Path:
    p = argus_home() / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def _utf8_stdout() -> None:
    """Windows consoles default to cp1252; make sure symbols and names never crash a print."""
    import sys
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
