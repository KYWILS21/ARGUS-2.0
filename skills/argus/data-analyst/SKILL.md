---
name: argus-data-analyst
description: "Analyze CSV/Excel files (business revenue, basketball stats, anything tabular) with exact SQL answers and charts."
version: 1.0.0
author: Kyle Wilson
license: MIT
platforms: [linux, macos, windows]
required_environment_variables:
  - name: ARGUS_PYTHON
    prompt: Path to ARGUS's Python (set by ARGUS-2.0/setup/install.ps1)
    help: Run setup/install.ps1 from the ARGUS-2.0 repo.
  - name: ARGUS_HOME
    prompt: ARGUS data folder
    optional: true
metadata:
  hermes:
    tags: [ARGUS, Data, Analytics, CSV, Excel, Charts, SQL]
---

# ARGUS Data Analyst

Use this whenever Kyle gives you a spreadsheet or CSV, or asks a question
that a dataset he imported can answer. Typical uses: a local business's
sales export ("which service makes the most money?"), Temple basketball
box scores, the rec center's usage numbers.

## Workflow

1. **Import** (once per file):
   `"$ARGUS_PYTHON" -m argus_lib.data import "<path to file>" --name <short_name>`
   Column names are cleaned (`Total Revenue` → `total_revenue`), `$1,200.00`
   becomes a number, and date columns are parsed. The output includes a profile.
2. **Profile** before writing SQL if you haven't seen it this session:
   `"$ARGUS_PYTHON" -m argus_lib.data profile <name>`
3. **Answer with exact numbers** using DuckDB SQL. The dataset is always the
   table `data`:
   `"$ARGUS_PYTHON" -m argus_lib.data query <name> "SELECT service, SUM(revenue) AS revenue FROM data GROUP BY 1 ORDER BY 2 DESC"`
4. **Chart** when a trend or comparison is clearer as a picture:
   `"$ARGUS_PYTHON" -m argus_lib.data chart <name> "SELECT strftime(date, '%Y-%m') AS month, SUM(revenue) AS revenue FROM data GROUP BY 1 ORDER BY 1" --kind line --title "Monthly revenue"`
   It prints the PNG path. Mention the path (or attach the image if the platform supports it).
5. **Finish** with 2-4 plain-language takeaways and one suggested next question.

## Rules

- Never estimate or invent a number; every figure comes from a query result.
- One SELECT per query. File access, writes and settings changes are blocked
  inside the SQL engine, so don't try `read_csv`, `COPY`, etc.
- Results are capped at 200 rows; aggregate instead of listing raw rows.
- `"$ARGUS_PYTHON" -m argus_lib.data list` shows imported datasets.
