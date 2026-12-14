"""
Data analyst helpers. Import a CSV/Excel file, then answer questions with read-only DuckDB SQL.

Usage (run by the AI):
  python -m argus_lib.data import <file> [--name NAME]
  python -m argus_lib.data list
  python -m argus_lib.data profile <dataset>
  python -m argus_lib.data query <dataset> "SELECT ... FROM data ..."
  python -m argus_lib.data chart <dataset> "SELECT x, y FROM data ..." [--kind bar|barh|line|scatter] [--title T]
  python -m argus_lib.data delete <dataset>

Every dataset is the table `data`. SQL runs with file and network access switched off,
an 8-second limit and a 200-row cap.
"""
import argparse
import io
import json
import os
import re
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List

import duckdb
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402

from argus_lib.paths import _utf8_stdout, argus_home, sub

MAX_UPLOAD_BYTES = 100 * 1024 * 1024
MAX_RESULT_ROWS = 200
QUERY_TIMEOUT_S = 8.0
TABLE = "data"


def clean_name(name: str) -> str:
    base = os.path.splitext(os.path.basename(name or ""))[0]
    return re.sub(r"[^a-z0-9_]+", "_", base.lower()).strip("_")[:48] or f"dataset_{int(time.time())}"


def _registry_path() -> Path:
    return argus_home() / "datasets.json"


def _registry() -> Dict[str, Dict]:
    p = _registry_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save_registry(r: Dict) -> None:
    _registry_path().write_text(json.dumps(r, indent=2), encoding="utf-8")


def ingest(path: str, name: str = "") -> Dict[str, Any]:
    p = Path(path).expanduser()
    if not p.exists():
        raise FileNotFoundError(str(p))
    if p.stat().st_size > MAX_UPLOAD_BYTES:
        raise ValueError("File is over 100 MB.")
    ext = p.suffix.lower()
    if ext == ".csv":
        df = pd.read_csv(p)
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(p)
    else:
        raise ValueError("Use a .csv or .xlsx file.")
    df = _tidy(df)
    name = clean_name(name or p.name)
    store = sub("data") / f"{name}.pkl"
    df.to_pickle(store)
    reg = _registry()
    reg[name] = {"path": str(store), "rows": len(df), "columns": len(df.columns),
                 "source": str(p), "imported_at": time.time()}
    _save_registry(reg)
    return {"name": name, "rows": len(df), "columns": list(df.columns)}


def _tidy(df: pd.DataFrame) -> pd.DataFrame:
    cols, seen = [], {}
    for c in df.columns:
        c2 = re.sub(r"[^a-z0-9_]+", "_", str(c).strip().lower()).strip("_") or "col"
        seen[c2] = seen.get(c2, 0) + 1
        cols.append(c2 if seen[c2] == 1 else f"{c2}_{seen[c2]}")
    df.columns = cols
    for c in df.columns:
        if df[c].dtype == object or pd.api.types.is_string_dtype(df[c]):
            s = df[c].astype(str).str.strip()
            money = s.str.replace(r"[$,]", "", regex=True)
            num = pd.to_numeric(money, errors="coerce")
            if num.notna().mean() > 0.9 and df[c].notna().any():
                df[c] = num
                continue
            if re.search(r"date|time|day|month", c):
                dt = pd.to_datetime(df[c], errors="coerce")
                if dt.notna().mean() > 0.9:
                    df[c] = dt
    return df


def list_datasets() -> List[Dict]:
    return [{"name": k, **v} for k, v in sorted(_registry().items(), key=lambda kv: -kv[1]["imported_at"])]


def _load(name: str) -> pd.DataFrame:
    entry = _registry().get(clean_name(name))
    if not entry or not Path(entry["path"]).exists():
        raise KeyError(f"No dataset named '{clean_name(name)}'. Import it first.")
    return pd.read_pickle(entry["path"])


def delete(name: str) -> bool:
    reg = _registry()
    entry = reg.pop(clean_name(name), None)
    if entry:
        Path(entry["path"]).unlink(missing_ok=True)
        _save_registry(reg)
    return bool(entry)


def profile(name: str) -> str:
    df = _load(name)
    out = [f"### Dataset `{clean_name(name)}`: {len(df):,} rows × {len(df.columns)} columns",
           f"Query it as table `{TABLE}`.", "", "| column | type | missing | summary |", "|---|---|---|---|"]
    for c in df.columns:
        s = df[c]
        miss = f"{s.isna().mean():.0%}"
        if pd.api.types.is_numeric_dtype(s):
            summ = f"min {s.min():,.2f} · mean {s.mean():,.2f} · max {s.max():,.2f}" if s.notna().any() else "empty"
            t = "number"
        elif pd.api.types.is_datetime64_any_dtype(s):
            summ = f"{s.min():%Y-%m-%d} → {s.max():%Y-%m-%d}" if s.notna().any() else "empty"
            t = "date"
        else:
            top = s.astype(str).value_counts().head(3)
            summ = f"{s.nunique():,} distinct; top: " + ", ".join(f"{k} ({v})" for k, v in top.items())
            t = "text"
        out.append(f"| `{c}` | {t} | {miss} | {summ[:120]} |")
    return "\n".join(out)



def _check_sql(sql: str) -> str:
    sql = (sql or "").strip().rstrip(";").strip()
    if not sql:
        raise ValueError("Empty query.")
    if ";" in sql:
        raise ValueError("Only one statement is allowed.")
    if not re.match(r"^(select|with)\b", sql, re.I):
        raise ValueError("Only SELECT queries are allowed.")
    return sql

def query_df(name: str, sql: str) -> pd.DataFrame:
    sql = _check_sql(sql)
    df = _load(name)
    con = duckdb.connect(":memory:")
    try:
        con.register(TABLE, df)
        con.execute("SET enable_external_access = false")
        con.execute("SET lock_configuration = true")
        timer = threading.Timer(QUERY_TIMEOUT_S, con.interrupt)
        timer.start()
        try:
            return con.execute(f"SELECT * FROM ({sql}) AS q LIMIT {MAX_RESULT_ROWS + 1}").df()
        finally:
            timer.cancel()
    finally:
        con.close()

def query(name: str, sql: str) -> str:
    try:
        res = query_df(name, sql)
    except Exception as e:
        return f"Query failed: {e}"
    note = ""
    if len(res) > MAX_RESULT_ROWS:
        res = res.head(MAX_RESULT_ROWS)
        note = f"\n\n(Showing the first {MAX_RESULT_ROWS} rows.)"
    if res.empty:
        return "The query returned no rows."
    return _md_table(res.head(50)) + (
        f"\n\n({len(res)} rows; first 50 shown.)" if len(res) > 50 else "") + note

def _md_table(df: pd.DataFrame) -> str:
    def fmt(v):
        if isinstance(v, float):
            return f"{v:,.2f}"
        if isinstance(v, pd.Timestamp):
            return f"{v:%Y-%m-%d}"
        return str(v).replace("|", "/")
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    rows = ["| " + " | ".join(fmt(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join([head, sep] + rows)

def chart(name: str, sql: str, kind: str = "bar", x: str = "", y: str = "", title: str = "") -> str:
    try:
        res = query_df(name, sql).head(MAX_RESULT_ROWS)
    except Exception as e:
        return f"Query failed: {e}"
    if res.empty or len(res.columns) < 2:
        return "A chart needs a query that returns at least two columns."
    x = x if x in res.columns else res.columns[0]
    ys = [y] if y in res.columns else [c for c in res.columns if c != x and pd.api.types.is_numeric_dtype(res[c])][:4]
    if not ys:
        return "No numeric column to plot."
    kind = kind if kind in ("bar", "line", "scatter", "barh") else "bar"
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=120)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    if kind == "scatter":
        ax.scatter(res[x], res[ys[0]], s=18, alpha=0.8)
        ax.set_ylabel(ys[0])
    elif kind == "line":
        for c in ys:
            ax.plot(res[x], res[c], marker="o", markersize=3, label=c)
    else:
        res.plot(x=x, y=ys, kind=kind, ax=ax, legend=len(ys) > 1, width=0.75)
    if len(ys) > 1 and kind == "line":
        ax.legend(frameon=False)
    ax.set_xlabel(x)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_title(title or f"{', '.join(ys)} by {x}", loc="left", fontsize=11)
    fig.autofmt_xdate()
    fig.tight_layout()
    out_path = sub("charts") / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}.png"
    fig.savefig(out_path)
    plt.close(fig)
    return f"Chart saved: {out_path}"


def main(argv=None) -> int:
    _utf8_stdout()
    ap = argparse.ArgumentParser(prog="data")
    sp = ap.add_subparsers(dest="cmd", required=True)
    im = sp.add_parser("import")
    im.add_argument("file")
    im.add_argument("--name", default="")
    sp.add_parser("list")
    sp.add_parser("profile").add_argument("dataset")
    q = sp.add_parser("query")
    q.add_argument("dataset")
    q.add_argument("sql")
    c = sp.add_parser("chart")
    c.add_argument("dataset")
    c.add_argument("sql")
    c.add_argument("--kind", default="bar", choices=["bar", "barh", "line", "scatter"])
    c.add_argument("--x", default="")
    c.add_argument("--y", default="")
    c.add_argument("--title", default="")
    sp.add_parser("delete").add_argument("dataset")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "import":
            info = ingest(a.file, a.name)
            print(f"Imported '{info['name']}' ({info['rows']:,} rows).\n")
            print(profile(info["name"]))
        elif a.cmd == "list":
            ds = list_datasets()
            print("\n".join(f"{d['name']}: {d['rows']:,} rows x {d['columns']} cols (from {d['source']})"
                            for d in ds) if ds else "No datasets imported yet.")
        elif a.cmd == "profile":
            print(profile(a.dataset))
        elif a.cmd == "query":
            out = query(a.dataset, a.sql)
            print(out)
            return 1 if out.startswith("Query failed") else 0
        elif a.cmd == "chart":
            out = chart(a.dataset, a.sql, a.kind, a.x, a.y, a.title)
            print(out)
            return 0 if out.startswith("Chart saved") else 1
        elif a.cmd == "delete":
            print("Deleted." if delete(a.dataset) else "No such dataset.")
    except (KeyError, ValueError, FileNotFoundError) as e:
        print(f"Error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
